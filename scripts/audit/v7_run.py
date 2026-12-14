"""Retain commands, exit codes and duration with an isolated synthetic environment.

Public dependency audit traffic is allowed. This runner never injects private
environment files or credentials. Application tests should use verify.py and
the existing loopback-only/frozen-source harnesses instead.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/launch'))
from safe_runtime import clean_environment
from owned_process import run_owned


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    parser.add_argument('--cwd', default='.')
    parser.add_argument('--timeout', type=int, default=300)
    parser.add_argument('--cached-tools', action='store_true', help='Reuse existing isolated audit-tool packages')
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.label.replace('-', '').isalnum():
        parser.error('Invalid evidence label')
    directory = (ROOT / args.cwd).resolve()
    if not directory.is_relative_to(ROOT):
        parser.error('Working directory must remain in repository')
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command:
        parser.error('Command required')
    out = ROOT / 'docs/audit/v7-20261209'
    out.mkdir(parents=True, exist_ok=True)
    destination = out / (args.label + '.json')
    if destination.exists():
        parser.error('Retain earlier evidence; use a fresh label')
    resolved = shutil.which(command[0])
    if resolved:
        command[0] = resolved
    record = {'command': command, 'cwd': str(directory), 'status': 'RUNNING',
              'started_at_utc': datetime.now(timezone.utc).isoformat(),
              'scope': 'Synthetic allowlisted environment; explicit empty ENV_FILE; no inherited application credentials'}
    destination.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='wefylabs-v7-check-') as temporary:
        empty = Path(temporary) / 'empty.env'
        empty.write_text('', encoding='utf-8')
        env = clean_environment() | {'ENV_FILE': str(empty)}
        if args.cached_tools:
            cached = ROOT / 'scratch/local-audit-tooling-20261207'
            if not cached.is_dir():
                parser.error('Cached audit tools unavailable')
            env['PYTHONPATH'] = str(cached)
        with (out / (args.label + '.log')).open('w', encoding='utf-8') as log:
            result = run_owned(command, cwd=directory, env=env, stdout=log, timeout_seconds=args.timeout)
    record.update(result, finished_at_utc=datetime.now(timezone.utc).isoformat(),
                  duration_seconds=round(time.monotonic() - started, 3))
    record['status'] = ('PASS' if result['exit_code'] == 0 and result['owned_process_cleanup_verified']
                        else 'BLOCKED' if result['parent_timed_out'] else 'FAIL')
    destination.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: record[key] for key in ('status', 'exit_code', 'duration_seconds', 'owned_process_cleanup_verified')}))
    return 0 if record['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
