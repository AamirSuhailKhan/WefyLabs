"""Run synthetic V6 tests without inherited secrets or nonloopback network."""
import argparse
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
from safe_runtime import clean_environment, install_guard
from evidence_source import source_identity

OUT = ROOT/'docs/launch/evidence'


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pattern', default='test_v6_security.py')
    parser.add_argument('--label', required=True)
    parser.add_argument('--child', action='store_true')
    parser.add_argument('--postgres', action='store_true')
    args = parser.parse_args()
    untracked = subprocess.check_output(['git','ls-files','--others','--exclude-standard','apps/api/app'],
        cwd=ROOT,text=True).splitlines()
    missing_source = [name for name in untracked if name.endswith('.py')]
    if missing_source:
        parser.error('Stage new application source before recording test identity: '+', '.join(missing_source))
    OUT.mkdir(parents=True, exist_ok=True)
    if args.child:
        install_guard()
        identity = source_identity()
        sys.path.insert(0, str(ROOT/'apps/api'))
        suite = unittest.defaultTestLoader.discover(str(ROOT/'tests/audit'), pattern=args.pattern)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        (OUT/(args.label+'.json')).write_text(json.dumps(dict(identity, tests_run=result.testsRun, failures=len(result.failures),
            errors=len(result.errors), skipped=len(result.skipped), successful=result.wasSuccessful(),
            database_backend='postgresql' if __import__('os').environ.get('V6_LOCAL_POSTGRES_ALLOWED')=='1' else 'sqlite',
            scope='Real local synthetic rows/HTTP where named; no production or provider calls'), indent=2), encoding='utf-8')
        raise SystemExit(0 if result.wasSuccessful() else 1)
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-tests-') as temp:
        empty = Path(temp)/'empty.env'
        empty.write_text('', encoding='utf-8')
        env = dict(clean_environment(), ENV_FILE=str(empty))
        if args.postgres:
            from local_services import start
            start()
            runtime=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
            env.update(DATABASE_URL=runtime['database_url'],REDIS_URL=runtime['redis_url'],V6_LOCAL_POSTGRES_ALLOWED='1')
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--child', '--pattern', args.pattern, '--label', args.label],
                                cwd=temp, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600, check=False)
        log = result.stdout+result.stderr
        (OUT/(args.label+'.log')).write_text(log, encoding='utf-8')
        print('\n'.join(result.stderr.splitlines()[-28:]))
        raise SystemExit(result.returncode)


if __name__ == '__main__':
    main()
