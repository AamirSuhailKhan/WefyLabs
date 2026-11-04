"""Freeze safe repository source into a local-only verification image."""
from pathlib import Path, PurePosixPath
import hashlib
import argparse
import io
import json
import re
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "scratch"
parser = argparse.ArgumentParser()
parser.add_argument("--phase", default="authority")
parser.add_argument("--stamp", default="20261101")
args = parser.parse_args()
if not re.fullmatch(r"[a-z][a-z0-9-]{0,50}", args.phase):
    parser.error("phase must be a simple artifact label")
PHASE = args.phase
if not re.fullmatch(r"[0-9]{8}", args.stamp):
    parser.error("stamp must use YYYYMMDD")
TAG = f"wefylabs-master-api:test-{PHASE}-{args.stamp}"
BASE = f"wefylabs-master-api:candidate-{PHASE}-{args.stamp}"
base_id = subprocess.check_output(["docker", "image", "inspect", BASE, "--format", "{{.Id}}"], text=True).strip()
names = set(subprocess.check_output(
    ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT
).decode("utf-8").split("\0"))
excluded_dirs = {"scratch", "backups", ".git", ".venv", "node_modules", ".next", "__pycache__", ".pytest_cache"}
excluded_suffixes = {".db", ".sqlite", ".sqlite3", ".dump", ".log", ".pem", ".key", ".pfx", ".p12", ".pyc"}
manifest = {}
context = OUT / f"master-{PHASE}-test-context.tar"
dockerfile = f"""FROM {BASE}
USER root
COPY snapshot/apps/api/requirements-test.txt /tmp/requirements-test.txt
RUN pip install --no-cache-dir -r /tmp/requirements-test.txt
COPY --chown=appuser:appgroup snapshot /workspace
RUN python -m compileall -q /workspace/apps/api
WORKDIR /workspace/apps/api
USER appuser
"""
with tarfile.open(context, "w") as archive:
    entry = tarfile.TarInfo("Dockerfile")
    encoded = dockerfile.encode()
    entry.size = len(encoded)
    entry.mode = 0o644
    archive.addfile(entry, io.BytesIO(encoded))
    for name in sorted(names):
        relative = PurePosixPath(name)
        if not name or any(part in excluded_dirs for part in relative.parts):
            continue
        path = ROOT / name
        if not path.is_file() or path.is_symlink() or path.suffix.lower() in excluded_suffixes:
            continue
        if path.name.startswith(".env") and not path.name.endswith((".example", ".template", ".sample")):
            continue
        data = path.read_bytes()
        manifest[name] = hashlib.sha256(data).hexdigest()
        entry = tarfile.TarInfo("snapshot/" + name)
        entry.size = len(data)
        entry.mode = 0o755 if path.suffix == ".sh" else 0o644
        archive.addfile(entry, io.BytesIO(data))
evidence = {"base": BASE, "base_id": base_id, "tag": TAG, "files": manifest,
            "source_sha256": hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()}
(OUT / f"master-{PHASE}-snapshot-manifest.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
with context.open("rb") as source, (OUT / f"master-{PHASE}-snapshot-build.log").open("w", encoding="utf-8") as log:
    result = subprocess.run(["docker", "build", "--progress=plain", "-t", TAG, "-"], stdin=source,
                            stdout=log, stderr=subprocess.STDOUT, cwd=ROOT)
(OUT / f"master-{PHASE}-snapshot-build-exit.txt").write_text(str(result.returncode), encoding="utf-8")
assert subprocess.check_output(["docker", "image", "inspect", BASE, "--format", "{{.Id}}"], text=True).strip() == base_id
print(json.dumps({"files": len(manifest), "source_sha256": evidence["source_sha256"], "exit_code": result.returncode}))
raise SystemExit(result.returncode)
