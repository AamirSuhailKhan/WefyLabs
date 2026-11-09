"""Pytest from a disposable source copy with no .env/private files or external sockets."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from safe_runtime import clean_environment
from evidence_source import source_identity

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
    parser.add_argument('--workers',type=int,choices=[1,2,3,4],default=4)
    parser.add_argument('paths', nargs='*')
    args = parser.parse_args()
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
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-pytest-') as temp:
        sandbox = Path(temp)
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
        (guard/'sitecustomize.py').write_text('import sys\nsys.path.insert(0, '+repr(str(ROOT/'scripts/launch'))+')\nfrom safe_runtime import install_guard\ninstall_guard()\n',encoding='utf-8')
        empty = sandbox/'empty.env'; empty.write_text('',encoding='utf-8')
        env = dict(clean_environment(), ENV_FILE=str(empty), TEST_DATABASE_URL='sqlite+aiosqlite:///:memory:',
                   TEST_DB_URL='sqlite+aiosqlite:///:memory:', DATABASE_SYNC_URL='sqlite:///:memory:',
                   PYTHONPATH=os.pathsep.join([str(guard),str(source/'apps/api')]))
        # Locked python-docx was installed for the previous audit; reuse it locally if present.
        local_docx = ROOT/'scripts/audit/.v5-test-deps'
        if local_docx.exists():
            env['PYTHONPATH'] += os.pathsep+str(local_docx)
        command = [sys.executable,'-m','pytest','-q','--continue-on-collection-errors','--tb=short',
                   '--junitxml',str(OUT/(args.label+'.xml')),'--timeout','45','-n',str(args.workers),'--dist','loadfile']+args.paths
        metadata = {**source_identity(source), 'command':command,'base_sha':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                    'scope':'Disposable current tracked/staged source copy; synthetic test env; Python external network denied',
                    'local_docx_dependency_reused':local_docx.exists(),'providers':'NOT LIVE VERIFIED','python':sys.version}
        started = time.monotonic()
        with (OUT/(args.label+'.log')).open('w',encoding='utf-8') as log:
            result = subprocess.run(command,cwd=source/'apps/api',env=env,stdout=log,stderr=subprocess.STDOUT,timeout=2400,check=False)
        metadata.update(exit_code=result.returncode,duration_seconds=round(time.monotonic()-started,2))
        (OUT/(args.label+'-invocation.json')).write_text(json.dumps(metadata,indent=2),encoding='utf-8')
        print(json.dumps(metadata,indent=2))
        print('\n'.join((OUT/(args.label+'.log')).read_text(encoding='utf-8').splitlines()[-15:]))
        raise SystemExit(result.returncode)


if __name__ == '__main__':
    main()
