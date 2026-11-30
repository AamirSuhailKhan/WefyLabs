"""Run synthetic V6 tests with durable evidence and bounded owned child cleanup."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
from safe_runtime import clean_environment, install_guard
from evidence_source import source_identity
from owned_process import processes_using, run_owned

OUT = ROOT/'docs/launch/evidence'


def write_json(path, data):
    pending = path.with_name(path.name+'.tmp')
    pending.write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8')
    pending.replace(path)


def cleanup_workdir(folder, run_id, observed_cleanup_verified):
    if not observed_cleanup_verified:
        return 'RETAINED_UNVERIFIED_CHILD_CLEANUP', []
    target = Path(folder).resolve()
    references = processes_using(target)
    if references:
        return 'RETAINED_PROCESS_REFERENCES', references
    try:
        expected = {'workspace': str(ROOT.resolve()), 'run_id': run_id}
        if (target.parent != Path(tempfile.gettempdir()).resolve()
                or not target.name.startswith('wefylabs-v6-tests-')
                or json.loads((target/'owner.json').read_text(encoding='utf-8')) != expected):
            return 'RETAINED_OWNERSHIP_MISMATCH', []
        shutil.rmtree(target)
        return ('REMOVED' if not target.exists() else 'RETAINED_REMOVAL_UNVERIFIED'), []
    except (OSError, ValueError) as error:
        return 'RETAINED_CLEANUP_ERROR_'+type(error).__name__, []


def run_child(args):
    install_guard()
    identity = source_identity()
    # Persist identity before imports/discovery, including a test-driver crash.
    write_json(OUT/(args.label+'-child-source.json'), identity)
    sys.path.insert(0, str(ROOT/'apps/api'))
    suite = unittest.defaultTestLoader.discover(str(ROOT/'tests/audit'), pattern=args.pattern)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    write_json(OUT/(args.label+'.json'), dict(identity, tests_run=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped),
        successful=False, child_successful=result.wasSuccessful(),
        execution_status='AWAITING_PARENT_VERIFICATION',
        database_backend='postgresql' if os.environ.get('V6_LOCAL_POSTGRES_ALLOWED') == '1' else 'sqlite',
        scope='Current source at child start; real local synthetic rows/HTTP where named and pure helpers; no production/provider calls'))
    return 0 if result.wasSuccessful() else 1


def run_parent(args):
    OUT.mkdir(parents=True, exist_ok=True)
    result_path = OUT/(args.label+'.json')
    invocation = OUT/(args.label+'-invocation.json')
    log_path = OUT/(args.label+'.log')
    run_id = uuid.uuid4().hex
    folder = Path(tempfile.mkdtemp(prefix='wefylabs-v6-tests-')).resolve()
    write_json(folder/'owner.json', {'workspace': str(ROOT.resolve()), 'run_id': run_id})
    before = source_identity()
    state = {'execution_status': 'PREPARING', 'source_before': before, 'run_id': run_id,
        'requested_pattern': args.pattern, 'database_requested': 'postgresql' if args.postgres else 'sqlite',
        'parent_deadline_seconds': args.max_seconds, 'temporary_workdir': str(folder),
        'log_file': log_path.name, 'child_result_file': result_path.name,
        'scope': 'Current working source; identity recorded before child discovery. Pure helpers and real synthetic cases only; no inherited keys or external sockets.'}
    write_json(invocation, state)
    process = None
    failure_type = None
    attempted_child = False
    cleanup_verified = True
    try:
        with log_path.open('w', encoding='utf-8', buffering=1) as log:
            try:
                empty = folder/'empty.env'
                empty.write_text('', encoding='utf-8')
                env = dict(clean_environment(), ENV_FILE=str(empty), PYTHONUNBUFFERED='1')
                if args.postgres:
                    from local_services import start
                    start()
                    runtime = json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
                    env.update(DATABASE_URL=runtime['database_url'], REDIS_URL=runtime['redis_url'],
                        V6_LOCAL_POSTGRES_ALLOWED='1')
                command = [sys.executable, str(Path(__file__).resolve()), '--child',
                    '--pattern', args.pattern, '--label', args.label]
                state['execution_status'] = 'RUNNING'
                write_json(invocation, state)
                attempted_child = True
                cleanup_verified = False
                process = run_owned(command, cwd=folder, env=env, stdout=log,
                    timeout_seconds=args.max_seconds)
                cleanup_verified = process['owned_process_cleanup_verified']
            except (Exception, KeyboardInterrupt) as error:
                # Do not copy runtime/config exception values into public metadata.
                failure_type = type(error).__name__
                log.write('[verification launcher] '+failure_type+'\n')
    finally:
        workdir_cleanup, references = cleanup_workdir(folder, run_id, cleanup_verified)

    child = None
    child_successful = None
    if result_path.exists():
        try:
            value = json.loads(result_path.read_text(encoding='utf-8'))
            reported_success = value.get('child_successful', value.get('successful')) if isinstance(value, dict) else None
            counts_valid = isinstance(value, dict) and all(type(value.get(key)) is int and value[key] >= 0
                for key in ['tests_run', 'failures', 'errors', 'skipped'])
            consistent = counts_valid and (not reported_success or (value['failures'] == 0 and value['errors'] == 0))
            if counts_valid and consistent and isinstance(reported_success, bool):
                child = value
                child_successful = reported_success
            else:
                failure_type = failure_type or 'InvalidChildResult'
        except (OSError, ValueError):
            failure_type = failure_type or 'InvalidChildResult'
    after = source_identity()
    changed = before['source_sha256'] != after['source_sha256']
    if failure_type:
        status = 'INCOMPLETE_STARTUP_FAILED' if not attempted_child else 'INCOMPLETE_DRIVER_ERROR'
    elif process is None:
        status = 'INCOMPLETE_NO_PROCESS_RESULT'
    elif process['parent_timed_out']:
        status = 'INCOMPLETE_TIMEOUT'
    elif process['interrupted']:
        status = 'INCOMPLETE_INTERRUPTED'
    elif not cleanup_verified or workdir_cleanup != 'REMOVED':
        status = 'INCOMPLETE_CLEANUP_UNVERIFIED'
    elif changed:
        status = 'INCOMPLETE_SOURCE_CHANGED'
    elif child is None:
        status = 'INCOMPLETE_NO_CHILD_RESULT'
    elif child['tests_run'] == 0:
        status = 'INCOMPLETE_EMPTY_SELECTION'
    elif process['exit_code'] != 0 and child_successful:
        status = 'INCOMPLETE_CHILD_EXIT'
    else:
        status = 'COMPLETED' if process['exit_code'] == 0 and child_successful else 'COMPLETED_WITH_FAILURES'

    if failure_type == 'KeyboardInterrupt' or (process and process['interrupted']):
        launcher_exit_code = 130
    elif process and process['parent_timed_out']:
        launcher_exit_code = 124
    else:
        launcher_exit_code = 0 if status == 'COMPLETED' else 1
    state.update(process or {})
    state.update(execution_status=status, source_after=after, source_changed_during_attempt=changed,
        exception_type=failure_type, child_result_received=child is not None,
        launcher_exit_code=launcher_exit_code, child_exit_code=process['exit_code'] if process else None,
        owned_process_cleanup_verified=cleanup_verified, workdir_cleanup=workdir_cleanup,
        workdir_reference_pids=references, finished_at_utc=datetime.now(timezone.utc).isoformat())
    write_json(invocation, state)
    final = dict(child) if child is not None else dict(before, tests_run=None, failures=None,
        errors=None, skipped=None, scope='Incomplete verification attempt; no final child test result or test totals inferred')
    final.update(child_successful=child_successful,
        successful=status == 'COMPLETED', execution_status=status,
        parent_metadata_file=invocation.name, child_result_received=child is not None,
        launcher_exit_code=launcher_exit_code)
    write_json(result_path, final)
    print(json.dumps({'execution_status': status, 'tests_run': final.get('tests_run'),
        'successful': final['successful'], 'metadata': invocation.name}))
    return launcher_exit_code


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pattern', default='test_v6_security.py')
    parser.add_argument('--label', required=True)
    parser.add_argument('--child', action='store_true')
    parser.add_argument('--postgres', action='store_true')
    parser.add_argument('--max-seconds', type=int, default=600)
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum():
        parser.error('Use an alphanumeric evidence label with optional hyphens/underscores')
    if not 1 <= args.max_seconds <= 7200:
        parser.error('Parent deadline must be1..7200seconds')
    untracked = subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard', 'apps/api/app'],
        cwd=ROOT, text=True).splitlines()
    missing_source = [name for name in untracked if name.endswith('.py')]
    if missing_source:
        parser.error('Stage new application source before recording test identity: '+', '.join(missing_source))
    OUT.mkdir(parents=True, exist_ok=True)
    if args.child:
        return run_child(args)
    if any((OUT/(args.label+suffix)).exists() for suffix in ['.json', '.log', '-invocation.json', '-child-source.json']):
        parser.error('Choose a fresh label; prior evidence is retained')
    return run_parent(args)


if __name__ == '__main__':
    raise SystemExit(main())
