"""Compare immutable default-decision probes and verify owned runtime removal."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from preview_api_runtime import ROOT, clean_environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['label','baseline-label','build-label']: parser.add_argument('--'+name, required=True)
    args = parser.parse_args()
    for value in [args.label,args.baseline_label,args.build_label]:
        if not value.replace('-','').replace('_','').isalnum(): parser.error('Invalid label')
    base = ROOT/'docs/launch/evidence'; output = base/(args.label+'-review.json')
    if output.exists(): parser.error('Retain previous reviews')
    names = [args.label+'.json',args.baseline_label+'.json',args.build_label+'.json']
    current, baseline, build = [json.loads((base/name).read_text(encoding='utf-8')) for name in names]
    old, new = baseline['probe'], current['probe']
    checks = {'baseline_implicit_grant_reproduced': baseline['successful'] is False and old['stored_omitted_decision']=='OPTED_IN'
            and old['effective_permission'] is True and old['effective_status']=='GRANTED',
        'new_implicit_decision_denied': current['successful'] and new['successful'] and new['stored_omitted_decision']=='PENDING'
            and new['effective_permission'] is False and new['effective_status']=='UNKNOWN',
        'same_selected_retained_fixture': current['fixture_journey']==baseline['fixture_journey'],
        'same_probe_code': current['checker_sha256']==baseline['checker_sha256']
            and current['probe_code_sha256']==baseline['probe_code_sha256']
            and hashlib.sha256(Path(__file__).with_name('check_consent_default.py').read_bytes()).hexdigest()==current['checker_sha256'],
        'new_committed_image': build['successful'] and build['committed_blob_bytes_verified']
            and current['image_id']==build['image_id'] and current['source_commit']==build['source_commit']
            and current['image_id']!=baseline['image_id'],
        'both_transactions_rollback_without_retained_rows': all(row['no_commit_performed'] is True
            and row['selected_rows_before']==row['selected_rows_after_rollback']==0 for row in [old,new]),
        'actual_runtime_config_and_readiness': all(all(row['runtime_observations']['configuration_checks'].values())
            and row['runtime_observations']['readiness']['database']==row['runtime_observations']['readiness']['cache']=='ok'
            for row in [baseline,current]),
        'both_owned_runtime_cleanups': all(row['runtime_cleanup']['successful'] and all(row['runtime_cleanup'].get(key) is True
            for key in ['api_container_removed','relay_container_removed','owned_network_removed','private_temp_removed','existing_services_preserved'])
            for row in [baseline,current])}
    for index, row in enumerate([baseline,current]):
        run_id=row['runtime_observations']['run_id']
        for kind, command in [('container',['docker','ps','-aq','--filter','label=wefylabs.v6.run='+run_id]),
                ('network',['docker','network','ls','--filter','label=wefylabs.v6.run='+run_id,'--format','{{.ID}}'])]:
            checks[str(index)+'_'+kind+'_absent']=not subprocess.check_output(command,env=clean_environment(),text=True,timeout=30).strip()
    result={'successful':all(checks.values()),'checks':checks,
        'artifact_sha256':{name:hashlib.sha256((base/name).read_bytes()).hexdigest() for name in names},
        'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'scope':'Selected actual old/new image ORM/PG/guard default probe and rollback/cleanup review; no historical-row consent validation, legal rights or release certificate.'}
    output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'successful':result['successful'],'failed_checks':[name for name,ok in checks.items() if not ok]}))
    return 0 if result['successful'] else 1


if __name__=='__main__': raise SystemExit(main())
