"""Non-secret source identity for evidence from a dirty working tree."""
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def source_identity(source_root=ROOT):
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().rstrip('\0').split('\0')
    manifest=source_root/'.v6-source-files.json'
    if manifest.exists():
        names += json.loads(manifest.read_text(encoding='utf-8'))
    names += [str(p.relative_to(source_root)).replace('\\', '/') for p in (source_root/'tests/audit').glob('*v6*.py')]
    names += [str(p.relative_to(source_root)).replace('\\', '/') for p in (source_root/'scripts/launch').glob('*.py')]
    digest = hashlib.sha256()
    for name in sorted(set(names)):
        path = source_root/name
        # Only application/test/tool source, never env files, secrets or generated evidence.
        if path.is_file() and (name.startswith('apps/') or name.startswith(('tests/audit/', 'scripts/launch/'))) and path.suffix in {'.py', '.ts', '.tsx', '.cts', '.css', '.html', '.json', '.mjs', '.cjs', '.yml', '.yaml'}:
            digest.update(name.encode()+b'\0'+hashlib.sha256(path.read_bytes()).digest())
    return {'commit_sha':subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
            'source_sha256':digest.hexdigest(), 'run_at_utc':datetime.now(timezone.utc).isoformat()}
