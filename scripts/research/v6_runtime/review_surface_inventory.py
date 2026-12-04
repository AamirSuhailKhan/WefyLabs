"""Independently check frozen preview inventory bytes, bindings and cleanup."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/launch'))
from evidence_source import source_identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    parser.add_argument('--expected-bindings', required=True, type=int)
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum() or args.expected_bindings < 1:
        parser.error('Valid evidence label and positive binding count required')
    evidence = ROOT / 'docs/launch/evidence'
    output = evidence / (args.label + '-review.json')
    if output.exists():
        parser.error('Prior review is retained; use a fresh inventory label')
    data = json.loads((evidence / (args.label + '.json')).read_text(encoding='utf-8'))
    manifest_path = evidence / (args.label + '-source-manifest.json')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    mismatched = [name for name, digest in manifest.items()
                  if not (ROOT / name).is_file() or hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest]
    routes = data['routes']
    included = [row for row in routes if row['preview_included']]
    binding = lambda row: (row['method'], row['path'], row['endpoint'])
    operations = [binding(row) for row in data['preview_operations']]
    checks = {
        'completed': data['successful'] and data['execution_status'] == 'COMPLETED',
        'source_unchanged': data['source_before']['source_sha256'] == data['source_after']['source_sha256'],
        'current_source_matches': data['source_after']['source_sha256'] == source_identity()['source_sha256'],
        'current_manifest_matches': not mismatched,
        'manifest_count': len(manifest) == data['manifest_files'] > 0,
        'manifest_digest': hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest() == data['manifest_sha256'],
        'current_harness': hashlib.sha256(Path(__file__).with_name('classify_launch_surface.py').read_bytes()).hexdigest() == data['harness_sha256'],
        'active_preview': data['application_profile'] == 'recovery_preview',
        'exact_bindings': len(operations) == len(set(operations)) == len(included) == data['preview_included_method_count'] == args.expected_bindings
                          and set(operations) == {binding(row) for row in included},
        'no_included_representative_shadow': not any(row['representative_shadowed'] for row in included),
        'all_release_acceptance_open': all(row['shipping_accepted'] is False and row['acceptance_evidence'] is None for row in routes)
                                       and all(row['shipping_accepted'] is False for row in data['non_http_route_contexts']),
        'http_count': len(routes) == data['route_method_count'] > 0
                      and len({(row['method'], row['path']) for row in routes}) == data['distinct_method_paths'],
        'owned_cleanup': data['process']['exit_code'] == 0 and data['process']['owned_process_cleanup_verified']
                         and data['temporary_source_cleanup'] == 'REMOVED' and not data['source_cleanup_processes'],
    }
    review = {'checks': checks, 'successful_review': all(checks.values()), 'manifest_files': len(manifest),
              'mismatched_paths': mismatched, 'source_sha256': data['source_after']['source_sha256'],
              'scope': 'Current bytes/count/profile-binding/cleanup consistency only; no handler, worker or shipping acceptance.',
              'limits': ['The selected profile is installed during isolated app import; no server, lifespan or handler runs.',
                         'Imported-module side effects are not universally traced; representative shadows are not exhaustive.']}
    output.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'review': output.name, 'successful_review': review['successful_review'],
                      'bindings': len(operations), 'manifest_files': len(manifest)}))
    return 0 if review['successful_review'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
