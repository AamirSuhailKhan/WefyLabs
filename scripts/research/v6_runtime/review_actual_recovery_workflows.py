"""Independently review actual synthetic browser journey artifacts and ownership cleanup."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts/launch'))
from safe_runtime import clean_environment


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--label',required=True);parser.add_argument('--retained-audit-label');args=parser.parse_args()
    if not args.label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    base=ROOT/'docs/launch/evidence';output=base/(args.label+'-review.json')
    if output.exists():parser.error('Retain reviews; use the existing artifact')
    metadata_name=args.label+'-invocation.json';result_name=args.label+'.json'
    metadata=json.loads((base/metadata_name).read_text(encoding='utf-8'))
    result=json.loads((base/result_name).read_text(encoding='utf-8'))
    runtime=metadata['runtime_observations'];fixture=metadata['synthetic_fixture']
    retained=None
    if args.retained_audit_label:
        if not args.retained_audit_label.replace('-','').replace('_','').isalnum():parser.error('Invalid audit label')
        retained=json.loads((base/(args.retained_audit_label+'.json')).read_text(encoding='utf-8'))
    audit=retained['read_only_workflow_audit'] if retained else metadata['read_only_workflow_audit']
    expected_parent_failure=bool(retained and metadata['execution_status']=='FAILED' and metadata['successful'] is False
        and metadata.get('failure_stage')=='Read-only workflow audit failed; no raw logs printed'
        and retained['successful'] is True and retained['execution_status']=='COMPLETED'
        and retained['journey_label']==args.label and retained['runtime_cleanup']['successful'])
    checks={'completed_browser_and_sql':result['successful'] and ((metadata['successful'] and metadata['execution_status']=='COMPLETED') or expected_parent_failure),
        'actual_case_count':result['check_count']==len(result['checks'])==42 and len(set(result['checks']))==42,
        'no_api_reply_mocks':result['api_mocking_used'] is False,
        'real_auth_required_cases':all(name in result['checks'] for name in ['actual_password_login_accepted',
            'real_login_hint_not_selected','agent_response_is_current_scoped_record','owner_response_is_current_scoped_record',
            'real_multi_membership_requires_namespace','real_foreign_workspace_denied','real_foreign_contact_denied',
            'actual_csv_commit_balances_without_consent','actual_identical_import_replay_no_new_ids',
            'actual_changed_import_replay_conflicts','actual_import_exactly_one_contact_added',
            'actual_import_reversal_stays_unavailable','actual_agent_import_control_disabled',
            'actual_preview_booking_explicit_503','actual_agent_evidence_not_independent',
            'actual_correction_retains_original','actual_seeded_visits_not_real_attendance',
            'actual_logout_accepted','actual_server_rejects_revoked_bearer']),
        'browser_requests_and_runtime':result['external_browser_page_requests']==0 and result['page_error_count']==0,
        'real_runtime_configuration':all(runtime['configuration_checks'].values()) and runtime['api_has_no_published_port']
            and runtime['loopback_relay_binding'] and runtime['default_image_command']==['/app/entrypoint.sh'],
        'real_readiness':runtime['readiness']['database']=='ok' and runtime['readiness']['cache']=='ok',
        'paired_synthetic_identities':fixture['paired_broker_user_identities']==2 and len(fixture['org_ids'])==3
            and len(fixture['lead_ids'])==3 and len(set(fixture['org_ids']))==3,
        'scoped_fixture_journal_matches':all(fixture[key]==metadata['allocated_fixture_ids'][key]
            for key in ['org_ids','actor_ids','lead_ids','past_visit_ids']),
        'synthetic_workflow_record_correspondence':len(fixture['past_visit_ids'])==1
            and result['workflow_records']['meeting_id']==fixture['past_visit_ids'][0]
            and result['workflow_records']['visit_basis']=='SEEDED_PAST_SIMULATED_VISIT_NOT_BOOKING_EXECUTION'
            and len(result['workflow_records']['imported_ids'])==1
            and len(set(result['workflow_records']['evidence_ids']))==2
            and result['workflow_records']['reversal_assessment']['reversal_status']=='UNAVAILABLE',
        'read_only_workflow_audit':audit['successful']
            and len(audit['checks'])==11 and all(audit['checks'].values())
            and hashlib.sha256(Path(__file__).with_name('preview_workflow_audit.py').read_bytes()).hexdigest()==audit['checker_sha256'],
        'fixture_retention_declared':fixture['synthetic_records_retained'] is True,
        'owned_build_and_browser_cleanup':all(metadata[key]['owned_process_cleanup_verified']
            and metadata[key]['exit_code']==0 and not metadata[key]['parent_timed_out'] for key in ['frontend_build','browser_process']),
        'owned_source_absent':metadata['source_cleanup']=='REMOVED' and not metadata['source_reference_pids_after_checks']
            and not Path(metadata['temporary_workdir']).exists(),
        'owned_runtime_cleanup':metadata['runtime_cleanup']['successful'] and all(metadata['runtime_cleanup'].get(key) is True
            for key in ['api_container_removed','relay_container_removed','owned_network_removed','private_temp_removed','existing_services_preserved']),
        'current_frontend_bytes':(retained['current_frontend_bytes_match'] if retained else metadata['frontend_current_bytes_match']) and all((ROOT/name).is_file()
            and hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest for name,digest in metadata['frontend_file_hashes'].items()),
        'current_driver':hashlib.sha256(Path(__file__).with_name('check_actual_recovery_workflows.mjs').read_bytes()).hexdigest()==metadata['driver_sha256'],
        'current_runtime':hashlib.sha256(Path(__file__).with_name('preview_api_runtime.py').read_bytes()).hexdigest()==metadata['runtime_checker_sha256'],
        'current_fixture':hashlib.sha256(Path(__file__).with_name('preview_journey_fixture.py').read_bytes()).hexdigest()==metadata['fixture_checker_sha256'],
        'current_orchestrator':hashlib.sha256(Path(__file__).with_name('run_actual_recovery_workflows.py').read_bytes()).hexdigest()==metadata['checker_sha256']}
    for kind,command in [('containers',['docker','ps','-aq','--filter','label=wefylabs.v6.run='+runtime['run_id']]),
                         ('networks',['docker','network','ls','--filter','label=wefylabs.v6.run='+runtime['run_id'],'--format','{{.ID}}'])]:
        checks['current_'+kind+'_absent']=not subprocess.check_output(command,env=clean_environment(),text=True,timeout=30).strip()
    if retained:
        checks['retained_checker_current']=hashlib.sha256(Path(__file__).with_name('check_retained_workflow.py').read_bytes()).hexdigest()==retained['checker_sha256']
        checks['retained_original_artifacts_match']=all(hashlib.sha256((base/name).read_bytes()).hexdigest()==digest
            for name,digest in retained['original_artifact_sha256'].items())
        for kind,command in [('containers',['docker','ps','-aq','--filter','label=wefylabs.v6.run='+retained['runtime_observations']['run_id']]),
                             ('networks',['docker','network','ls','--filter','label=wefylabs.v6.run='+retained['runtime_observations']['run_id'],'--format','{{.ID}}'])]:
            checks['retained_'+kind+'_absent']=not subprocess.check_output(command,env=clean_environment(),text=True,timeout=30).strip()
    hashes={name:hashlib.sha256((base/name).read_bytes()).hexdigest()
            for name in [metadata_name,result_name,*result['screenshots'],*([args.retained_audit_label+'.json'] if retained else [])]}
    review={'original_parent_status':metadata['execution_status'],'separate_retained_sql_audit':args.retained_audit_label,'successful':all(checks.values()),'checks':checks,'image_id':metadata['image_id'],
        'frontend_source':metadata['frontend_source'],'frontend_files':len(metadata['frontend_file_hashes']),
        'build_observed_births':metadata['frontend_build']['observed_process_count'],
        'browser_observed_births':metadata['browser_process']['observed_process_count'],
        'artifact_sha256':hashes,'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'scope':'Current byte/artifact/configuration/cleanup review of actual local synthetic import/evidence/API/browser journey. Preview booking remains explicitly unavailable; the past visit is seeded, not booked by API. '
            'Composite browser and separate retained SQL proof when named; original parent failure retained, not a single-run success. Synthetic fixture rows retained; no full graph erasure, clean committed frontend, worker/provider, '
            'schema semantic, operator/business or release acceptance.'}
    output.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'successful':review['successful'],'failed_checks':[name for name,ok in checks.items() if not ok],'evidence':output.name}))
    return 0 if review['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
