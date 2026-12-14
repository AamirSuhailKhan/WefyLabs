"""Non-secret source identity for evidence from a dirty working tree."""
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SOURCE_PREFIXES = ('apps/', 'tests/audit/', 'scripts/launch/', 'scripts/neon/',
                   'scripts/research/v6_runtime/')
SOURCE_SUFFIXES = {'.py', '.ts', '.tsx', '.cts', '.css', '.html', '.json', '.mjs', '.cjs', '.yml', '.yaml'}


def source_file_names(*paths):
    """Discover ignored-file-safe working source without changing Git's index."""
    raw = subprocess.check_output(['git', 'ls-files', '--cached', '--others',
        '--exclude-standard', '-z', '--', *paths], cwd=ROOT)
    return sorted(set(name for name in raw.decode().split('\0') if name))


def _allowed_source_name(name):
    path = Path(name)
    return (not path.is_absolute() and '..' not in path.parts
            and name.startswith(SOURCE_PREFIXES) and path.suffix in SOURCE_SUFFIXES
            and not any(part == '.env' or part.startswith('.env.') or part.endswith('.local.json')
                        for part in path.parts))


def source_identity(source_root=ROOT):
    names = source_file_names('apps', 'tests/audit', 'scripts/launch', 'scripts/neon',
                              'scripts/research/v6_runtime')
    manifest=source_root/'.v6-source-files.json'
    if manifest.exists():
        names += json.loads(manifest.read_text(encoding='utf-8'))
    names += [str(p.relative_to(source_root)).replace('\\', '/') for p in (source_root/'tests/audit').glob('*v6*.py')]
    names += [str(p.relative_to(source_root)).replace('\\', '/') for p in (source_root/'scripts/launch').glob('*.py')]
    digest = hashlib.sha256()
    for name in sorted(set(names)):
        path = source_root/name
        # Only application/test/tool source, never env files, secrets or generated evidence.
        if (_allowed_source_name(name) and path.is_file() and not path.is_symlink()
                and path.resolve().is_relative_to(source_root.resolve())):
            digest.update(name.encode()+b'\0'+hashlib.sha256(path.read_bytes()).digest())
    return {'commit_sha':subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
            'source_sha256':digest.hexdigest(), 'run_at_utc':datetime.now(timezone.utc).isoformat()}
