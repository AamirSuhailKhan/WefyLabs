"""Review committed frontend export independently using raw Git batch blobs."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[3]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum():
        parser.error('Invalid label')
    base = ROOT / 'docs/launch/evidence'
    output = base / (args.label+'-review.json')
    if output.exists():
        parser.error('Retain existing review')
    metadata_path = base / (args.label+'.json')
    metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
    raw = (base/metadata['source_manifest']).read_bytes()
    manifest = json.loads(raw)
    commit = metadata['source_commit']
    tree = subprocess.check_output(['git', 'ls-tree', '-rz', commit, '--', 'apps/web'], cwd=ROOT)
    blobs = {}
    for item in tree.rstrip(b'\0').split(b'\0'):
        info, name = item.split(b'\t', 1)
        mode, kind, oid = info.split()
        assert mode in {b'100644', b'100755'} and kind == b'blob'
        path = name.decode()
        if path not in metadata['excluded_paths']:
            blobs[path.removeprefix('apps/web/')] = oid
    names = sorted(blobs)
    batch = io.BytesIO(subprocess.check_output(['git', 'cat-file', '--batch'], cwd=ROOT,
        input=b'\n'.join(blobs[name] for name in names)+b'\n'))
    mismatches = []
    for name in names:
        oid, kind, length = batch.readline().split()
        assert oid == blobs[name] and kind == b'blob'
        contents = batch.read(int(length))
        assert batch.read(1) == b'\n'
        if hashlib.sha256(contents).hexdigest() != manifest.get(name):
            mismatches.append(name)
    pins = metadata['direct_dependency_pins']
    checks = {'completed': metadata['successful'] and metadata['execution_status'] == 'COMPLETED',
        'all_exported_blobs_match': not mismatches and set(names) == set(manifest) and len(names) == metadata['committed_files'],
        'manifest_digest': hashlib.sha256(raw).hexdigest() == metadata['source_manifest_sha256'],
        'four_successful_owned_checks': [row['name'] for row in metadata['checks']] == ['install', 'build', 'typecheck', 'test']
            and all(row['exit_code'] == 0 and row['owned_process_cleanup_verified'] and not row['parent_timed_out'] for row in metadata['checks']),
        'direct_lock_pins_match': len(pins) == 22 and all(row['matches'] and row['expected'] == row['actual'] for row in pins.values()),
        'source_bytes_unchanged': metadata['source_changes_after_checks'] == [],
        'no_source_references_and_owned_temp_absent': not metadata['workdir_reference_pids']
            and metadata['workdir_cleanup'] == 'REMOVED' and not Path(metadata['temporary_workdir']).exists(),
        'public_registry_only_lockfile': metadata['public_registry_only_lockfile_verified'],
        'current_checker': hashlib.sha256(Path(__file__).with_name('check_committed_web.py').read_bytes()).hexdigest() == metadata['checker_sha256']}
    result = {'successful': all(checks.values()), 'source_commit': commit, 'checks': checks,
        'committed_files': len(names), 'mismatched_paths': mismatches,
        'metadata_sha256': hashlib.sha256(metadata_path.read_bytes()).hexdigest(),
        'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'scope': 'Independent raw Git blob/metadata/source/pin/normal cleanup review; Windows build only, no browser/API/Linux image/provider or release acceptance.'}
    output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'successful': result['successful'], 'failed_checks': [name for name, ok in checks.items() if not ok],
                      'committed_files': len(names)}))
    return 0 if result['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
