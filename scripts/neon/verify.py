"""Run repository checks with synthetic settings, loopback-only sockets and durable evidence."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/launch'))
from safe_runtime import clean_environment, install_guard
from owned_process import run_owned


def manifest():
    paths = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others',
        '--exclude-standard', 'apps/api/app', 'apps/api/alembic', 'apps/api/scripts',
        'apps/api/tests', 'tests/audit', 'scripts/neon'], cwd=ROOT).decode().split('\0')
    return {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
            for name in sorted(set(paths)) if name and (ROOT/name).is_file()
            and Path(name).suffix in {'.py', '.ini', '.sh'}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    parser.add_argument('--postgres', action='store_true')
    parser.add_argument('--max-seconds', type=int, default=1800)
    parser.add_argument('--child', action='store_true')
    parser.add_argument('paths', nargs='*')
    args = parser.parse_args()
    if args.child:
        install_guard()
        sys.path.insert(0, str(ROOT/'apps/api'))
        import pytest
        paths = []
        for value in args.paths:
            name, *selectors = value.split('::')
            paths.append(str(ROOT/name) + ''.join('::'+item for item in selectors))
        return pytest.main(['-q', '--tb=short', '--timeout=60',
            '--junitxml='+str(ROOT/'docs/neon/evidence'/(args.label+'.xml')),
            *(paths or [str(ROOT/'apps/api/tests')])])
    if not args.label.replace('-', '').isalnum() or not 1 <= args.max_seconds <= 7200:
        parser.error('Invalid label or deadline')
    out = ROOT/'docs/neon/evidence'
    out.mkdir(parents=True, exist_ok=True)
    if list(out.glob(args.label+'.*')):
        parser.error('Use a new evidence label')
    record = {'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'source_before': manifest(), 'python': sys.version,
        'scope': 'Actual worktree including untracked Python; isolated synthetic env; loopback sockets only',
        'paths': args.paths, 'postgres': args.postgres, 'status': 'RUNNING'}
    destination = out/(args.label+'.json')
    destination.write_text(json.dumps(record, indent=2), encoding='utf-8')
    with tempfile.TemporaryDirectory(prefix='wefylabs-neon-check-') as folder:
        empty = Path(folder)/'empty.env'
        empty.write_text('', encoding='utf-8')
        env = clean_environment() | {'ENV_FILE': str(empty), 'PYTHONUNBUFFERED': '1'}
        guard = Path(folder)/'guard'
        guard.mkdir()
        (guard/'sitecustomize.py').write_text('import sys\nsys.path.insert(0, '+repr(str(ROOT/'scripts/launch'))+')\nfrom safe_runtime import install_guard\ninstall_guard()\n', encoding='utf-8')
        env['PYTHONPATH'] = str(guard)
        cached = ROOT/'scripts/audit/.v5-test-deps'
        if (cached/'docx').exists():
            env['PYTHONPATH'] += os.pathsep+str(cached)
            record['cached_docx_dependency'] = str(cached.relative_to(ROOT))
        if args.postgres:
            from local_services import start
            start()
            runtime = json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
            env.update(DATABASE_URL=runtime['database_url'], REDIS_URL=runtime['redis_url'],
                       V6_LOCAL_POSTGRES_ALLOWED='1')
        with (out/(args.label+'.log')).open('w', encoding='utf-8') as log:
            result = run_owned([sys.executable, str(Path(__file__).resolve()), '--child',
                '--label', args.label, *args.paths], cwd=folder, env=env, stdout=log,
                timeout_seconds=args.max_seconds)
    record.update(result, finished_at_utc=datetime.now(timezone.utc).isoformat())
    record['source_unchanged'] = record['source_before'] == manifest()
    record['status'] = 'PASS' if (result['exit_code'] == 0 and record['source_unchanged']
        and result['owned_process_cleanup_verified']) else 'FAIL'
    destination.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps({k: record[k] for k in ['status', 'exit_code', 'source_unchanged',
        'owned_process_cleanup_verified']}))
    return 0 if record['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
