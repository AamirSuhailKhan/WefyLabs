"""Run a named immutable snapshot, report failures early and inspect afterward."""
import argparse
import os
from pathlib import Path
import re
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('--phase', required=True)
parser.add_argument('--workers', type=int, choices=[0, 1, 2], default=2)
arguments = parser.parse_args()
phase = arguments.phase
if not re.fullmatch(r'[a-z][a-z0-9-]{0,50}', phase):
    parser.error('phase must be a simple artifact label')
output = Path('/verification')
environment = {**os.environ, 'PYTHONPATH': '/workspace/apps/api:/verification'}
before = subprocess.run([
    'python', '/verification/master_api_integrity_package_inspection.py',
    f'/verification/master-api-{phase}-before-full-inspection.json',
], cwd='/app', env={**os.environ, 'PYTHONPATH': '/app'}, check=False)
(output / f'master-api-{phase}-before-full-inspection-exit.txt').write_text(str(before.returncode))
if before.returncode:
    raise SystemExit(before.returncode)
result = subprocess.run([
    'python', '-m', 'pytest', '-q', '-n', str(arguments.workers), '--tb=short', '--timeout=90',
    '-p', 'master_pytest_failure_reporter', '-o', f'cache_dir=/tmp/pytest-cache-{phase}-full',
    f'--junitxml=/verification/master-backend-{phase}-full.xml',
], cwd='/workspace/apps/api', env=environment, check=False)
(output / f'master-backend-{phase}-full-pytest-exit.txt').write_text(str(result.returncode))
inspection = subprocess.run([
    'python', '/verification/master_api_integrity_package_inspection.py',
    f'/verification/master-api-{phase}-after-full-inspection.json',
], cwd='/app', env={**os.environ, 'PYTHONPATH': '/app'}, check=False)
(output / f'master-api-{phase}-after-full-inspection-exit.txt').write_text(str(inspection.returncode))
raise SystemExit(result.returncode or inspection.returncode)
