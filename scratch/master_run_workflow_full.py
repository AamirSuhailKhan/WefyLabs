"""Run the immutable canonical suite and recheck its packaged source afterward."""
import os
from pathlib import Path
import subprocess

output = Path("/verification")
result = subprocess.run([
    "python", "-m", "pytest", "-q", "-n", "2", "--tb=short", "--timeout=90",
    "-o", "cache_dir=/tmp/pytest-cache-workflow-full",
    "--junitxml=/verification/master-backend-workflow-full.xml",
], cwd="/workspace/apps/api", check=False)
(output / "master-backend-workflow-full-pytest-exit.txt").write_text(str(result.returncode))
inspection_environment = {**os.environ, "PYTHONPATH": "/app"}
inspection = subprocess.run([
    "python", "/verification/master_api_integrity_package_inspection.py",
    "/verification/master-api-workflow-after-full-inspection.json",
], cwd="/app", env=inspection_environment, check=False)
(output / "master-api-workflow-after-full-inspection-exit.txt").write_text(str(inspection.returncode))
raise SystemExit(result.returncode or inspection.returncode)
