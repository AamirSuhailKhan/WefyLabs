"""Independently review owned image evidence and current committed API byte identity."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts/launch'))
from safe_runtime import clean_environment
from local_services import LABEL
from build_shipping_image import PATHS


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-label',required=True);parser.add_argument('--probe-label',required=True)
    parser.add_argument('--label',required=True)
    parser.add_argument('--runtime-label')
    args=parser.parse_args()
    for label in [args.label,args.build_label,args.probe_label]+([args.runtime_label] if args.runtime_label else []):
        if not label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    base=ROOT/'docs/launch/evidence';output=base/(args.label+'.json')
    if output.exists():parser.error('Use fresh review label')
    build=json.loads((base/(args.build_label+'.json')).read_text(encoding='utf-8'))
    probe=json.loads((base/(args.probe_label+'.json')).read_text(encoding='utf-8'))
    raw=(base/build['source_manifest']).read_bytes();manifest=json.loads(raw)
    current=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    archive=subprocess.check_output(['git','-c','core.autocrlf=false','-c','core.eol=lf',
        'archive','--format=tar',current,'--',*PATHS],cwd=ROOT)
    hashes={}
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        for member in source.getmembers():
            if member.isdir():continue
            if not member.isfile() or not member.name.startswith('apps/api/'):
                raise ValueError('Unexpected archive member')
            hashes[member.name.removeprefix('apps/api/')]=hashlib.sha256(source.extractfile(member).read()).hexdigest()
    image=json.loads(subprocess.check_output(['docker','image','inspect',build['image_id']],
        text=True,encoding='utf-8',env=clean_environment(),timeout=30))[0]
    dirty=subprocess.run(['git','diff','--quiet','HEAD','--',*PATHS],cwd=ROOT).returncode
    checks={'build_succeeded':build['successful'] and build['build_exit_code']==0,
        'blob_identity_verified':build.get('committed_blob_bytes_verified') is True
            and build['verified_committed_blobs']==len(manifest),
        'manifest_digest_matches':hashlib.sha256(raw).hexdigest()==build['source_manifest_sha256']==probe['source_manifest_sha256'],
        'current_committed_api_matches':hashes==manifest,'api_paths_no_tracked_worktree_changes':dirty==0,
        'isolated_probe_passed':probe['successful'] and probe['exit_code']==0,
        'image_identity_matches':image['Id']==build['image_id']==probe['image_id'],
        'image_owner_matches':image['Config']['Labels'].get('wefylabs.v6.workspace')==LABEL
            and image['Config']['Labels'].get('wefylabs.v6.run')==build['run_id'],
        'image_nonroot':image['Config']['User']=='appuser' and probe['observed']['uid']!=0,
        'exact_packaged_files_match':probe['packaged_source_files']==1142
            and not probe['packaged_source_mismatches']
            and probe['observed_packaged_manifest_sha256']==probe['expected_packaged_manifest_sha256'],
        'production_pins_match':probe['locked_distributions']==99 and not probe['pin_mismatches']
            and probe['observed']['pip_check_exit']==0,
        'owned_cleanup_verified':build['context_cleanup']=='REMOVED' and probe['owned_container_removed']}
    checks['build_checker_current']=hashlib.sha256(Path(__file__).with_name('build_shipping_image.py').read_bytes()).hexdigest()==build['checker_sha256']
    checks['probe_checker_current']=hashlib.sha256(Path(__file__).with_name('check_shipping_image.py').read_bytes()).hexdigest()==probe['checker_sha256']
    if args.runtime_label:
        runtime=json.loads((base/(args.runtime_label+'.json')).read_text(encoding='utf-8'))
        observations=runtime['runtime_observations']
        rows=runtime['checks']
        expected={'live':200,'ready':200,'docs_unavailable':503,'registration_unavailable':503,
            'queue_trailing_alias_unavailable':503,'queue_wrong_method_unavailable':503,
            'legacy_execute_unavailable':503,'workspace_auth_required':401,'queue_auth_required':401}
        checks.update(runtime_succeeded=runtime['successful'] and runtime['execution_status']=='COMPLETED',
            runtime_same_image=runtime['image_id']==build['image_id'] and runtime['source_commit']==build['source_commit'],
            runtime_http_cases=len(rows)==len(expected) and {row['case']:row['status'] for row in rows}==expected
                and all(row['successful'] and 'no-store' in (row['cache_control'] or '')
                    and (row['status']!=503 or row['api_denial_code']=='FEATURE_OUTSIDE_ACTIVE_SURFACE') for row in rows),
            runtime_readiness=observations['readiness']['database']=='ok' and observations['readiness']['cache']=='ok',
            runtime_configuration=all(observations['configuration_checks'].values())
                and observations['api_has_no_published_port'] and observations['loopback_relay_binding'],
            runtime_cleanup=runtime['cleanup']['successful'] and all(runtime['cleanup'].get(key) is True for key in
                ['api_container_removed','relay_container_removed','owned_network_removed','private_temp_removed','existing_services_preserved']),
            runtime_current_checkers=hashlib.sha256(Path(__file__).with_name('check_preview_api_runtime.py').read_bytes()).hexdigest()==runtime['checker_sha256']
                and hashlib.sha256(Path(__file__).with_name('preview_api_runtime.py').read_bytes()).hexdigest()==runtime['runtime_checker_sha256'],
            runtime_containers_absent=not subprocess.check_output(['docker','ps','-aq','--filter',
                'label=wefylabs.v6.run='+observations['run_id']],env=clean_environment(),text=True,timeout=30).strip(),
            runtime_network_absent=not subprocess.check_output(['docker','network','ls','--filter',
                'label=wefylabs.v6.run='+observations['run_id'],'--format','{{.ID}}'],env=clean_environment(),text=True,timeout=30).strip())
    result={'successful':all(checks.values()),'checks':checks,'reviewed_commit':current,
        'source_commit':build['source_commit'],'image_id':build['image_id'],'committed_files':len(manifest),
        'packaged_files':probe['packaged_source_files'],'production_pins':probe['locked_distributions'],
        'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'artifact_sha256':{name:hashlib.sha256((base/name).read_bytes()).hexdigest() for name in
            [args.build_label+'.json',args.probe_label+'.json',build['source_manifest'],build['build_log']]},
        'scope':'Independent local artifact/hash/current committed API and image identity review. '
            '99production lock pins;108prior cached test pins include test dependencies. '
            'No entrypoint/server/HTTP/DB/browser/worker-task/provider or release acceptance.'}
    if args.runtime_label:
        result['runtime_label']=args.runtime_label
        result['artifact_sha256'][args.runtime_label+'.json']=hashlib.sha256((base/(args.runtime_label+'.json')).read_bytes()).hexdigest()
        result['scope']='Independent local image/current committed API/source/hash review plus actual image default-entrypoint, nine HTTP/readiness/denial cases and owned runtime cleanup. No provisioned login/browser/worker-task/provider, schema semantic or release acceptance.'
    output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'successful':result['successful'],'failed_checks':[k for k,v in checks.items() if not v],'evidence':output.name}))
    return 0 if result['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
