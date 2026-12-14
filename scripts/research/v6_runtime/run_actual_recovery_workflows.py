"""Build then run actual local Recovery auth/API/browser with retained synthetic fixtures."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import uuid

from preview_api_runtime import OwnedPreviewApi,ROOT
from preview_journey_fixture import seed_journey_fixture
from preview_workflow_audit import audit_workflow
sys.path.insert(0,str(ROOT/'scripts/launch'))
from evidence_source import source_identity
from owned_process import processes_using,run_owned
from run_web_checks import snapshot_web,install_locked_web,verify_standalone
from safe_runtime import clean_environment


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label',required=True);parser.add_argument('--build-label',required=True)
    parser.add_argument('--browser-channel',choices=['chrome','msedge'],default='chrome')
    parser.add_argument('--extended',action='store_true');parser.add_argument('--headed',action='store_true');args=parser.parse_args()
    for label in [args.label,args.build_label]:
        if not label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    base=ROOT/'docs/launch/evidence';destination=base/(args.label+'-invocation.json')
    if list(base.glob(args.label+'*')):parser.error('Use fresh label; retain previous artifacts')
    build=json.loads((base/(args.build_label+'.json')).read_text(encoding='utf-8'))
    if not build['successful'] or not (build.get('committed_blob_bytes_verified') or
        (build.get('working_copy_bytes_verified') and build.get('working_source_unchanged_during_build'))):
        parser.error('Successful source-verified candidate required')
    folder=Path(tempfile.mkdtemp(prefix='wefylabs-v6-actual-journey-')).resolve();run_id=uuid.uuid4().hex
    marker={'workspace':str(ROOT.resolve()),'run_id':run_id};(folder/'owner.json').write_text(json.dumps(marker),encoding='utf-8')
    api_socket=socket.socket();api_socket.bind(('127.0.0.1',0));api_port=api_socket.getsockname()[1]
    web_socket=socket.socket();web_socket.bind(('127.0.0.1',0));web_port=web_socket.getsockname()[1]
    # NextURL normalizes loopback IPs to localhost in middleware redirects.
    # Use one canonical browser/storage origin; keep the actual listener on IP loopback.
    origin='http://localhost:'+str(web_port)
    runtime=OwnedPreviewApi(build['image_id'],frontend_origin=origin,relay_port=api_port)
    record={'execution_status':'PREPARING','successful':False,'run_id':run_id,'temporary_workdir':str(folder),'image_id':build['image_id'],
            'source_commit':build['source_commit'],'runtime_observations':runtime.observed,
            'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'fixture_checker_sha256':hashlib.sha256(Path(__file__).with_name('preview_journey_fixture.py').read_bytes()).hexdigest(),
            'runtime_checker_sha256':hashlib.sha256(Path(__file__).with_name('preview_api_runtime.py').read_bytes()).hexdigest(),
            'scope':'Actual local synthetic import/visit/API/DB/production browser journey. Frontend build precedes API/browser to limit resource overlap. '
                    'No API reply mocks, schema writes requested, data reset, worker/provider/account/deploy action. Imports and visit evidence are retained synthetic application writes. '
                    'Scoped synthetic fixture rows retained and labelled; not erasure/import reversal or release acceptance.'}
    def save():destination.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    save();outcomes=[]
    try:
        source=folder/'source';web,_,_=snapshot_web(source,link_modules=False)
        with (base/(args.label+'-install.log')).open('w',encoding='utf-8') as log:
            install_locked_web(web,log)
        record['frontend_source']=source_identity(source)
        names=json.loads((source/'.v6-source-files.json').read_text(encoding='utf-8'))
        hashes={name:hashlib.sha256((source/name).read_bytes()).hexdigest() for name in names
                if (source/name).is_file() and not Path(name).name.startswith('.env') and Path(name).suffix!='.tsbuildinfo'}
        record['frontend_file_hashes']=hashes
        driver=Path(__file__).with_name('check_actual_recovery_workflows.mjs')
        record['driver_sha256']=hashlib.sha256(driver.read_bytes()).hexdigest()
        env=clean_environment()|{'NEXT_PUBLIC_API_URL':origin+'/api/v1','BACKEND_INTERNAL_URL':'http://127.0.0.1:'+str(api_port)+'/api/v1',
            'APPLICATION_PROFILE':'recovery_preview','NEXT_PUBLIC_APPLICATION_PROFILE':'recovery_preview'}
        record['execution_status']='BUILDING_FRONTEND';save()
        with (base/(args.label+'-build.log')).open('w',encoding='utf-8') as log:
            built=run_owned([shutil.which('node'),str(web/'node_modules/next/dist/bin/next'),'build'],
                            cwd=web,env=env,stdout=log,timeout_seconds=240)
        record['frontend_build']=built;outcomes.append(built)
        if built['exit_code']!=0 or not built['owned_process_cleanup_verified']:
            raise RuntimeError('Actual journey frontend build failed or cleanup unverified')
        verify_standalone(web,(base/(args.label+'-build.log')).read_text(encoding='utf-8'))
        api_socket.close();record['execution_status']='STARTING_ACTUAL_API';save()
        runtime.start();record['runtime_observations']=runtime.observed;save()
        def allocated(data):record['allocated_fixture_ids']=data;record['execution_status']='PROVISIONING_SYNTHETIC_FIXTURE';save()
        private,public=seed_journey_fixture(runtime,on_allocated=allocated,past_visit=True,export_allowance=3 if args.extended else 0)
        record['synthetic_fixture']=public;record['execution_status']='RUNNING_ACTUAL_BROWSER';save()
        web_socket.close()
        with (base/(args.label+'-browser.log')).open('w',encoding='utf-8') as log:
            observed=run_owned([shutil.which('node'),str(driver),'--web',str(web),'--port',str(web_port),
                '--web-origin',origin,
                '--fixture',str(private),'--profile',str(folder/'browser-profile'),'--output',str(base),'--label',args.label,
                '--browser-channel',args.browser_channel,'--extended','1' if args.extended else '',
                '--headed','1' if args.headed else ''],
                cwd=ROOT,env=env,stdout=log,timeout_seconds=300)
        record['browser_process']=observed;outcomes.append(observed)
        result=json.loads((base/(args.label+'.json')).read_text(encoding='utf-8'))
        if result.get('successful') is True:
            record['read_only_workflow_audit']=audit_workflow(runtime,public,result['workflow_records']);save()
        record['frontend_current_bytes_match']=all((ROOT/name).is_file() and hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest
                                                   and hashlib.sha256((source/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items())
        record['successful']=result.get('successful') is True and record.get('read_only_workflow_audit',{}).get('successful') is True and observed['exit_code']==0 and observed['owned_process_cleanup_verified'] and record['frontend_current_bytes_match']
    except Exception as error:
        record['error_type']=type(error).__name__
        if isinstance(error,RuntimeError):record['failure_stage']=str(error)
    finally:
        api_socket.close();web_socket.close()
        try:record['runtime_cleanup']=runtime.stop()
        except Exception as error:record['runtime_cleanup']={'successful':False,'error_type':type(error).__name__}
        users=processes_using(folder);record['source_reference_pids_after_checks']=users
        safe=not users and all(item['owned_process_cleanup_verified'] for item in outcomes)
        valid=(folder.parent==Path(tempfile.gettempdir()).resolve() and folder.name.startswith('wefylabs-v6-actual-journey-')
               and json.loads((folder/'owner.json').read_text(encoding='utf-8'))==marker)
        if safe and valid:
            shutil.rmtree(folder);record['source_cleanup']='REMOVED' if not folder.exists() else 'RETAINED_REMOVAL_UNVERIFIED'
        else:record['source_cleanup']='RETAINED_PROCESS_OR_OWNERSHIP_UNVERIFIED'
        record['successful']=record['successful'] and record['runtime_cleanup']['successful'] and record['source_cleanup']=='REMOVED'
        record['execution_status']='COMPLETED' if record['successful'] else 'FAILED';save()
    print(json.dumps({'successful':record['successful'],'execution_status':record['execution_status'],
                      'failure_stage':record.get('failure_stage'),'source_cleanup':record['source_cleanup'],
                      'runtime_cleanup':record['runtime_cleanup'],'evidence':destination.name}))
    return 0 if record['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
