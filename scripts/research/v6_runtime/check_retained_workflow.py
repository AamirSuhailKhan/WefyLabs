"""Read selected retained synthetic workflow records in a new owned API runtime."""
import argparse
import hashlib
import json
from pathlib import Path

from preview_api_runtime import ROOT, OwnedPreviewApi
from preview_workflow_audit import audit_workflow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['label', 'journey-label', 'build-label']:
        parser.add_argument('--'+name, required=True)
    args = parser.parse_args()
    for label in [args.label, args.journey_label, args.build_label]:
        if not label.replace('-', '').replace('_', '').isalnum():
            parser.error('Invalid label')
    base = ROOT / 'docs/launch/evidence'
    output = base / (args.label+'.json')
    if output.exists():
        parser.error('Retain previous artifacts; use a fresh label')
    names = [args.journey_label+'-invocation.json', args.journey_label+'.json']
    metadata, browser = [json.loads((base/name).read_text(encoding='utf-8')) for name in names]
    assert browser['successful'] is True and browser['check_count'] == 42
    assert metadata['runtime_cleanup']['successful'] and metadata['source_cleanup'] == 'REMOVED'
    fixture = metadata['synthetic_fixture']
    assert all(fixture[key] == metadata['allocated_fixture_ids'][key]
               for key in ['org_ids', 'actor_ids', 'lead_ids', 'past_visit_ids'])
    original_run = metadata['runtime_observations']['run_id']
    assert len(original_run) == 32 and all(value in '0123456789abcdef' for value in original_run)
    build = json.loads((base/(args.build_label+'.json')).read_text(encoding='utf-8'))
    assert build['successful'] and build['image_id'] == metadata['image_id']
    runtime = OwnedPreviewApi(build['image_id'])
    result = {'successful': False, 'execution_status': 'PREPARING', 'journey_label': args.journey_label,
              'runtime_observations': runtime.observed, 'fixture_run_id': original_run,
              'original_artifact_sha256': {name: hashlib.sha256((base/name).read_bytes()).hexdigest() for name in names},
              'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'scope': 'Separate read-only selected SQL observation of the same retained synthetic browser fixture. '
                       'Original parent failure remains unchanged; no single-run success, erasure or release certificate.'}
    def save():
        output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    save()
    try:
        runtime.start()
        result['read_only_workflow_audit'] = audit_workflow(runtime, fixture, browser['workflow_records'], fixture_run_id=original_run)
        result['current_frontend_bytes_match'] = all((ROOT/name).is_file()
            and hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest
            for name, digest in metadata['frontend_file_hashes'].items())
        result['successful'] = result['read_only_workflow_audit']['successful'] and result['current_frontend_bytes_match']
    except Exception as error:
        result['error_type'] = type(error).__name__
        if isinstance(error, RuntimeError):
            result['failure_stage'] = str(error)
    finally:
        result['runtime_cleanup'] = runtime.stop()
        result['successful'] = result['successful'] and result['runtime_cleanup']['successful']
        result['execution_status'] = 'COMPLETED' if result['successful'] else 'FAILED'
        save()
    print(json.dumps({'successful': result['successful'], 'audit': result.get('read_only_workflow_audit'),
                      'failure_stage': result.get('failure_stage'), 'cleanup': result['runtime_cleanup']}))
    return 0 if result['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
