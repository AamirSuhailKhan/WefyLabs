"""Run the immutable input candidate and recheck the same packaged source."""
import os
from pathlib import Path
import subprocess

output = Path('/verification')
result = subprocess.run([
    'python', '-m', 'pytest', '-q', '-n', '2', '--tb=short', '--timeout=90',
    '-o', 'cache_dir=/tmp/pytest-cache-input-full',
    '--junitxml=/verification/master-backend-input-full.xml',
], cwd='/workspace/apps/api', check=False)
(output / 'master-backend-input-full-pytest-exit.txt').write_text(str(result.returncode))
inspection = subprocess.run([
    'python', '/verification/master_api_integrity_package_inspection.py',
    '/verification/master-api-input-after-full-inspection.json',
], cwd='/app', env={**os.environ, 'PYTHONPATH': '/app'}, check=False)
(output / 'master-api-input-after-full-inspection-exit.txt').write_text(str(inspection.returncode))
raise SystemExit(result.returncode or inspection.returncode)
