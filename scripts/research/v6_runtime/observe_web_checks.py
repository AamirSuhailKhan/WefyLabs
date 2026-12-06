"""Observe normal frontend check completion without claiming deadline recovery.

Only the launched process and its observed descendants are sampled. Source
roots are associated through descendant cwd, not global temporary-file scans.
No process is killed or file removed by this observer.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/launch'))
from safe_runtime import clean_environment  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    parser.add_argument('--checks',nargs='+',choices=['typecheck','test','lint','build'],
                        default=['typecheck','test','build'])
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum():
        parser.error('Invalid label')
    output = ROOT / 'docs/launch/evidence' / (args.label + '-observation.json')
    if output.exists():
        parser.error('Retain prior evidence; use a fresh label')
    process = subprocess.Popen([sys.executable, str(ROOT / 'scripts/launch/run_web_checks.py'),
        '--label', args.label, *args.checks], cwd=ROOT, env=clean_environment())
    births = {}
    roots = {}
    temporary = Path(tempfile.gettempdir()).resolve()
    while process.poll() is None:
        try:
            parent = psutil.Process(process.pid)
            observed = [parent, *parent.children(recursive=True)]
        except psutil.Error:
            observed = []
        for child in observed:
            try:
                births[(child.pid, child.create_time())] = child.name()
                cwd = Path(child.cwd()).resolve()
                for candidate in [cwd, *cwd.parents]:
                    if candidate.parent == temporary and candidate.name.startswith('wefylabs-v6-web-'):
                        manifest = candidate / 'source/.v6-source-files.json'
                        if str(candidate) not in roots and manifest.is_file():
                            names = json.loads(manifest.read_text(encoding='utf-8'))
                            mismatches = []
                            missing = []
                            checked = 0
                            for name in names:
                                path = Path(name)
                                if path.is_absolute() or '..' in path.parts or path.name.startswith('.env') or path.suffix == '.tsbuildinfo':
                                    continue
                                frozen = candidate / 'source' / path
                                current = ROOT / path
                                if frozen.is_file() and current.is_file():
                                    checked += 1
                                    if hashlib.sha256(frozen.read_bytes()).digest() != hashlib.sha256(current.read_bytes()).digest():
                                        mismatches.append(name)
                                else:
                                    missing.append(name)
                            roots[str(candidate)] = {'association': 'Observed launched descendant cwd',
                                'compared_files': checked, 'mismatched_paths': mismatches,
                                'missing_paths': missing,
                                'captured_at_unix': time.time()}
            except (psutil.Error, OSError, ValueError):
                continue
        time.sleep(1)
    remaining = []
    for (pid, birth), name in births.items():
        try:
            if psutil.Process(pid).create_time() == birth:
                remaining.append({'pid': pid, 'birth': birth, 'name': name})
        except psutil.NoSuchProcess:
            pass
        except psutil.Error:
            remaining.append({'pid': pid, 'birth': birth, 'state': 'UNKNOWN'})
    for path, record in roots.items():
        record['absent_after_parent_exit'] = not Path(path).exists()
    result = {'parent_exit_code': process.returncode, 'requested_checks':args.checks,
        'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'observed_births': [
        {'pid': pid, 'birth': birth, 'name': name} for (pid, birth), name in births.items()],
        'surviving_observed_births': remaining, 'source_roots': roots,
        'observed_cleanup_verified': bool(births and roots) and not remaining and all(
            row['absent_after_parent_exit'] for row in roots.values()),
        'limits': 'Normal completion and sampled descendants only; not all future descendants, hard-parent recovery or deadline proof.'}
    output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'observation': output.name, 'observed_cleanup_verified': result['observed_cleanup_verified']}))
    return process.returncode


if __name__ == '__main__':
    raise SystemExit(main())
