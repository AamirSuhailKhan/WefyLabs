"""Independently review a completed focused pinned run; never overwrite evidence."""
import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/launch'))
from evidence_source import source_identity  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum():
        parser.error('Invalid label')
    base = ROOT / 'docs/launch/evidence'
    output = base / (args.label + '-review.json')
    if output.exists():
        parser.error('Prior reviews are retained; use their named evidence')
    data = json.loads((base / (args.label + '.json')).read_text(encoding='utf-8'))
    manifest = json.loads((base / (args.label + '-source-manifest.json')).read_text(encoding='utf-8'))
    mismatches = []
    for name, digest in manifest.items():
        path = Path(name)
        if path.is_absolute() or '..' in path.parts or not (ROOT / path).resolve().is_relative_to(ROOT):
            mismatches.append(name)
            continue
        current = ROOT / path
        if not current.is_file() or hashlib.sha256(current.read_bytes()).hexdigest() != digest:
            mismatches.append(name)
    xml_path = base / (args.label + '.xml')
    xml = ET.parse(xml_path).getroot()
    counts = {key: sum(int(suite.get(key, '0')) for suite in xml.iter('testsuite'))
        for key in ['tests', 'failures', 'errors', 'skipped']}
    physical = len(list(xml.iter('testcase')))
    result = data['result']
    pytest = result['pytest']
    subtests = pytest['terminal_outcome_counts'].get('subtests passed', 0)
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    review = {
        'reviewed_at_utc': datetime.now(timezone.utc).isoformat(), 'label': args.label,
        'source_sha256': data['source_before']['source_sha256'],
        'source_unchanged': data['source_before']['source_sha256'] == data['source_after']['source_sha256'],
        'current_source_matches': source_identity()['source_sha256'] == data['source_before']['source_sha256'],
        'manifest_files': len(manifest), 'current_manifest_files_match': bool(manifest) and not mismatches,
        'manifest_digest_matches': digest == data['allowlisted_source_manifest_sha256'],
        'manifest_count_matches': len(manifest) == data['allowlisted_source_file_count'],
        'mismatched_paths': mismatches, 'selected_methods': pytest['selected_collected_tests'],
        'terminal_subtests_passed': subtests,
        'independent_xml_counts': {'suite_reported_tests': counts['tests'],
            'physical_testcase_elements': physical, **{key: counts[key] for key in ['failures', 'errors', 'skipped']}},
        'metadata_physical_count_matches_xml': pytest['xml_testcase_elements'] == physical,
        'reported_outcomes_match': pytest['xml_suite_reported_tests'] == counts['tests'] == physical + subtests,
        'selected_method_count_matches_xml': pytest['selected_collected_tests'] == physical > 0,
        'locked_distributions': result['locked_distributions'], 'pin_mismatches': result['pin_mismatches'],
        'owned_container_removed': data['owned_container_removed'],
        'temporary_source_cleanup': data['temporary_source_cleanup'],
        'xml_sha256': hashlib.sha256(xml_path.read_bytes()).hexdigest(),
        'limits': ['Focused cached dependency environment only; no full backend/shipping image/worker/provider acceptance.',
            'Suite attributes can include passing subtests; physical XML elements are counted separately.'],
    }
    checks = ['source_unchanged', 'current_source_matches', 'current_manifest_files_match',
        'manifest_digest_matches', 'manifest_count_matches', 'metadata_physical_count_matches_xml',
        'reported_outcomes_match', 'selected_method_count_matches_xml', 'owned_container_removed']
    if 'source_storage' in data:
        review['source_storage']=data['source_storage']
        review['source_storage_checks']={
            'harness_unchanged':data.get('harness_unchanged') is True,
            'current_harness_matches':hashlib.sha256(Path(__file__).with_name('run_container_checks.py').read_bytes()).hexdigest()==data['harness_sha256'],
            'child_harness_verified':result.get('frozen_harness_verified') is True,
            'child_frozen_file_count':result.get('frozen_source_files_verified')==len(manifest),
            'child_frozen_bytes_match':result.get('frozen_source_mismatches')==[],
            'fill_helper_removed':data.get('source_fill_helper_removed') is True,
            'source_volume_removed':data.get('owned_source_volume_removed') is True}
        review['source_storage_verified']=all(review['source_storage_checks'].values())
        checks.append('source_storage_verified')
    review['successful_review'] = all(review[key] for key in checks) and (
        data['successful'] and result['successful'] and result['python'].startswith('3.11.')
        and result['locked_distributions'] > 0 and not result['pin_mismatches']
        and data['temporary_source_cleanup'] == 'REMOVED'
        and counts['failures'] == counts['errors'] == counts['skipped'] == 0)
    output.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'review': output.name, 'successful_review': review['successful_review'],
        'selected_methods': physical, 'terminal_subtests': subtests, 'manifest_files': len(manifest)}))
    return 0 if review['successful_review'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
