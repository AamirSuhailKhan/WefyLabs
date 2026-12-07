"""Review fresh committed Next patch workflow against raw Git blobs and lock."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'scripts/launch'))
from safe_runtime import clean_environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True); parser.add_argument('--build-label', required=True)
    args = parser.parse_args()
    for label in [args.label, args.build_label]:
        if not label.replace('-', '').replace('_', '').isalnum(): parser.error('Invalid label')
    base = ROOT/'docs/launch/evidence'; output = base/(args.label+'-review.json')
    if output.exists(): parser.error('Retain previous review')
    names = [args.label+'-invocation.json', args.label+'.json', args.build_label+'.json']
    metadata, browser, build = [json.loads((base/name).read_text(encoding='utf-8')) for name in names]
    runtime = metadata['runtime_observations']; fixture = metadata['synthetic_fixture']
    commit = metadata['frontend_git_commit']
    tree = subprocess.check_output(['git', 'ls-tree', '-rz', commit, '--', 'apps/web'], cwd=ROOT)
    blobs = {}
    for item in tree.rstrip(b'\0').split(b'\0'):
        info, name = item.split(b'\t', 1); mode, kind, oid = info.split()
        assert mode in {b'100644', b'100755'} and kind == b'blob'
        if name.decode() not in metadata['frontend_excluded_paths']: blobs[name.decode()] = oid
    ordered = sorted(blobs)
    batch = io.BytesIO(subprocess.check_output(['git', 'cat-file', '--batch'], cwd=ROOT,
        input=b'\n'.join(blobs[name] for name in ordered)+b'\n'))
    mismatches = []
    for name in ordered:
        oid, kind, size = batch.readline().split(); assert oid == blobs[name] and kind == b'blob'
        raw = batch.read(int(size)); assert batch.read(1) == b'\n'
        if hashlib.sha256(raw).hexdigest() != metadata['frontend_file_hashes'].get(name): mismatches.append(name)
    lock = json.loads(subprocess.check_output(['git', 'show', commit+':apps/web/package-lock.json'], cwd=ROOT))
    pins = metadata['fresh_direct_dependency_pins']; audit = metadata['read_only_workflow_audit']
    checks = {'completed_parent': metadata['successful'] and metadata['execution_status'] == 'COMPLETED' and browser['successful'],
        'committed_source_mode': metadata['frontend_source_mode'] == 'COMMITTED_GIT_BLOBS_FRESH_LOCKED_DEPENDENCIES',
        'all_committed_blobs_match': metadata['committed_blob_bytes_verified'] and not mismatches
            and set(ordered) == set(metadata['frontend_file_hashes']) and len(ordered) == 273,
        'only_declared_generated_or_dotenv_omissions': all(Path(name).name.startswith('.env') or Path(name).suffix == '.tsbuildinfo'
            for name in metadata['frontend_excluded_paths']),
        'frozen_source_unchanged': metadata['frontend_snapshot_bytes_unchanged'],
        'fresh_next_patch_and_direct_lock_pins': len(pins) == 22 and pins['next']['actual'] == pins['eslint-config-next']['actual'] == '15.5.29'
            and all(row['matches'] and row['actual'] == row['expected'] == lock['packages']['node_modules/'+name]['version'] for name, row in pins.items()),
        'actual_case_count': browser['check_count'] == len(browser['checks']) == len(set(browser['checks'])) == 42,
        'no_api_reply_mocks': browser['api_mocking_used'] is False,
        'browser_runtime_and_external_requests': browser['page_error_count'] == browser['external_browser_page_requests'] == 0,
        'read_only_postconditions': audit['successful'] and len(audit['checks']) == 11 and all(audit['checks'].values()),
        'same_verified_local_candidate': build['successful'] and build['committed_blob_bytes_verified'] and build['image_id'] == metadata['image_id'],
        'actual_runtime_configuration': all(runtime['configuration_checks'].values()) and runtime['api_has_no_published_port']
            and runtime['loopback_relay_binding'] and runtime['default_image_command'] == ['/app/entrypoint.sh'],
        'actual_readiness': runtime['readiness']['database'] == runtime['readiness']['cache'] == 'ok',
        'paired_retained_fixture': fixture['paired_broker_user_identities'] == 2 and fixture['synthetic_records_retained']
            and all(fixture[key] == metadata['allocated_fixture_ids'][key] for key in ['org_ids','actor_ids','lead_ids','past_visit_ids']),
        'seeded_visit_not_booking': browser['workflow_records']['visit_basis'] == 'SEEDED_PAST_SIMULATED_VISIT_NOT_BOOKING_EXECUTION'
            and browser['workflow_records']['meeting_id'] == fixture['past_visit_ids'][0],
        'owned_install_build_browser_cleanup': all(metadata[key]['exit_code'] == 0 and metadata[key]['owned_process_cleanup_verified']
            and not metadata[key]['parent_timed_out'] for key in ['fresh_dependency_install','frontend_build','browser_process']),
        'owned_source_absent': metadata['source_cleanup'] == 'REMOVED' and not metadata['source_reference_pids_after_checks']
            and not Path(metadata['temporary_workdir']).exists(),
        'owned_runtime_cleanup': metadata['runtime_cleanup']['successful'] and all(metadata['runtime_cleanup'].get(key) is True
            for key in ['api_container_removed','relay_container_removed','owned_network_removed','private_temp_removed','existing_services_preserved'])}
    for key, file in [('checker_sha256','run_committed_recovery_workflows.py'),('driver_sha256','check_committed_recovery_workflows.mjs'),
            ('fixture_checker_sha256','preview_journey_fixture.py'),('runtime_checker_sha256','preview_api_runtime.py')]:
        checks['current_'+file] = hashlib.sha256(Path(__file__).with_name(file).read_bytes()).hexdigest() == metadata[key]
    checks['current_sql_auditor'] = hashlib.sha256(Path(__file__).with_name('preview_workflow_audit.py').read_bytes()).hexdigest() == audit['checker_sha256']
    for kind, command in [('containers',['docker','ps','-aq','--filter','label=wefylabs.v6.run='+runtime['run_id']]),
                          ('networks',['docker','network','ls','--filter','label=wefylabs.v6.run='+runtime['run_id'],'--format','{{.ID}}'])]:
        checks['current_'+kind+'_absent'] = not subprocess.check_output(command, env=clean_environment(), text=True, timeout=30).strip()
    result = {'successful': all(checks.values()), 'checks': checks, 'frontend_git_commit': commit,
        'committed_files': len(ordered), 'mismatched_paths': mismatches,
        'artifact_sha256': {name: hashlib.sha256((base/name).read_bytes()).hexdigest() for name in [*names,*browser['screenshots']]},
        'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'scope': 'Fresh committed Windows Next15.5.29 frontend/real API/DB/browser selected workflow and cleanup. '
                 'Seeded simulated past visit is not booking; synthetic records retained. No Linux shipping/worker/provider/operator/business or release certificate.'}
    output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'successful': result['successful'], 'failed_checks': [name for name, ok in checks.items() if not ok]}))
    return 0 if result['successful'] else 1


if __name__ == '__main__': raise SystemExit(main())
