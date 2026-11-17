"""Pytest from a disposable source copy with no .env/private files or external sockets."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import UTC,datetime
from pathlib import Path

from safe_runtime import clean_environment
from evidence_source import source_identity
from owned_process import run_owned,processes_using

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'docs/launch/evidence'


def excluded(name):
    path = Path(name)
    lower = path.name.lower()
    return (lower.startswith('.env') and not any(x in lower for x in ('example','sample','template'))) or path.suffix.lower() in {'.pem','.key','.p12','.pfx','.db','.sqlite','.sqlite3'}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    parser.add_argument('--workers',type=int,choices=[0,1,2,3,4],default=1,
        help='0 runs without xdist; default1 reduces local memory pressure.')
    parser.add_argument('--max-seconds',type=int,default=2400)
    parser.add_argument('paths', nargs='*')
    args = parser.parse_args()
    if not 1<=args.max_seconds<=7200:parser.error('Parent deadline must be1..7200seconds.')
    untracked = subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard',
        'apps/api/app'], cwd=ROOT, text=True).splitlines()
    omitted_source = [p for p in untracked if p.endswith('.py')]
    if omitted_source:
        parser.error('Stage new application source before creating a test snapshot: '+', '.join(omitted_source))
    missing = [p for p in args.paths if not (ROOT/'apps/api'/p.split('::')[0]).exists()]
    if missing:
        parser.error('Test paths do not exist: '+', '.join(missing))
    if not args.label.replace('-', '').replace('_','').isalnum():
        raise ValueError('Invalid evidence label')
    OUT.mkdir(parents=True, exist_ok=True)
    if any((OUT/(args.label+suffix)).exists() for suffix in ['-invocation.json','.xml','.log']):
        parser.error('Use a fresh evidence label; prior results are retained.')
    sandbox=Path(tempfile.mkdtemp(prefix='wefylabs-v6-pytest-')).resolve()
    marker={'workspace':str(ROOT.resolve()),'run_id':uuid.uuid4().hex}
    (sandbox/'owner.json').write_text(json.dumps(marker),encoding='utf-8')
    metadata=None;exit_code=1
    destination=OUT/(args.label+'-invocation.json')
    try:
        source = sandbox/'source'
        paths = subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().rstrip('\0').split('\0')
        for name in paths:
            original = ROOT/name
            if excluded(name) or not original.is_file():
                continue
            target = source/name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original,target)
        guard = sandbox/'guard'
        guard.mkdir()
        shutil.copyfile(Path(__file__).with_name('pytest_progress.py'),guard/'v6_progress.py')
        (guard/'sitecustomize.py').write_text('import sys\nsys.path.insert(0, '+repr(str(ROOT/'scripts/launch'))+')\nfrom safe_runtime import install_guard\ninstall_guard()\n',encoding='utf-8')
        empty = sandbox/'empty.env'; empty.write_text('',encoding='utf-8')
        env = dict(clean_environment(), ENV_FILE=str(empty), TEST_DATABASE_URL='sqlite+aiosqlite:///:memory:',
                   TEST_DB_URL='sqlite+aiosqlite:///:memory:', DATABASE_SYNC_URL='sqlite:///:memory:',
                   PYTHONPATH=os.pathsep.join([str(guard),str(source/'apps/api')]),PYTEST_PLUGINS='v6_progress',
                   V6_PYTEST_PROGRESS=str(OUT/(args.label+'-'+marker['run_id']+'-progress')))
        # Locked python-docx was installed for the previous audit; reuse it locally if present.
        local_docx = ROOT/'scripts/audit/.v5-test-deps'
        if local_docx.exists():
            env['PYTHONPATH'] += os.pathsep+str(local_docx)
        command = [sys.executable,'-m','pytest','-q','--continue-on-collection-errors','--tb=short',
                   '--junitxml',str(OUT/(args.label+'.xml')),'--timeout','45']
        if args.workers:command+=['-n',str(args.workers),'--dist','loadfile']
        command+=args.paths
        metadata = {**source_identity(source), 'command':command,'base_sha':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                    'scope':'Disposable current tracked/staged source copy; synthetic test env; Python external network denied',
                    'local_docx_dependency_reused':local_docx.exists(),'providers':'NOT LIVE VERIFIED','python':sys.version,
                    'execution_status':'RUNNING','started_at_utc':datetime.now(UTC).isoformat(),
                    'parent_deadline_seconds':args.max_seconds,'per_test_deadline_seconds':45}
        # Preserve the exact digest and command before an interrupt or child crash.
        destination.write_text(json.dumps(metadata,indent=2),encoding='utf-8')
        with (OUT/(args.label+'.log')).open('w',encoding='utf-8') as log:
            result=run_owned(command,cwd=source/'apps/api',env=env,stdout=log,timeout_seconds=args.max_seconds)
        metadata.update(result,finished_at_utc=datetime.now(UTC).isoformat())
        log_text=(OUT/(args.label+'.log')).read_text(encoding='utf-8',errors='replace')
        incomplete=(result['parent_timed_out'] or result['interrupted'] or not result['owned_process_cleanup_verified']
            or 'node down:' in log_text or 'INTERNALERROR' in log_text or result['exit_code'] in (None,3)
            or not (OUT/(args.label+'.xml')).exists())
        metadata['execution_status']='INCOMPLETE' if incomplete else 'COMPLETED' if result['exit_code']==0 else 'COMPLETED_WITH_FAILURES'
        metadata['worker_crash_observed']='node down:' in log_text
        metadata['last_worker_checkpoints']={}
        for progress in OUT.glob(args.label+'-'+marker['run_id']+'-progress-*.log'):
            events=progress.read_text(encoding='utf-8').splitlines()
            if events:
                try:metadata['last_worker_checkpoints'][progress.stem]=json.loads(events[-1])
                except json.JSONDecodeError:metadata['last_worker_checkpoints'][progress.stem]={'status':'UNPARSEABLE'}
        exit_code=124 if result['parent_timed_out'] else 130 if result['interrupted'] else result['exit_code'] or (1 if incomplete else 0)
        destination.write_text(json.dumps(metadata,indent=2),encoding='utf-8')
        print('\n'.join((OUT/(args.label+'.log')).read_text(encoding='utf-8').splitlines()[-15:]))
    except BaseException as error:
        exit_code=130 if isinstance(error,KeyboardInterrupt) else 1
        if metadata is not None:
            metadata.update(execution_status='INCOMPLETE',launcher_error_type=type(error).__name__,
                finished_at_utc=datetime.now(UTC).isoformat())
    finally:
        # Never delete an unchecked computed target or a source still in use.
        valid=(sandbox.parent==Path(tempfile.gettempdir()).resolve() and sandbox.name.startswith('wefylabs-v6-pytest-')
            and json.loads((sandbox/'owner.json').read_text(encoding='utf-8'))==marker)
        if not valid:raise RuntimeError('Temporary source ownership changed; cleanup refused.')
        users=processes_using(sandbox)
        cleanup='RETAINED_IN_USE' if users else 'REMOVED'
        if not users:
            try:shutil.rmtree(sandbox)
            except OSError:cleanup='RETAINED_CLEANUP_ERROR'
        if metadata is not None:
            metadata.update(source_cleanup=cleanup,source_cleanup_processes=users)
            destination.write_text(json.dumps(metadata,indent=2),encoding='utf-8')
            print(json.dumps(metadata,indent=2))
    raise SystemExit(exit_code)


if __name__ == '__main__':
    main()
