"""Build then run actual local Recovery auth/API/browser with retained synthetic fixtures."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import uuid

from preview_api_runtime import OwnedPreviewApi,ROOT
from preview_journey_fixture import seed_journey_fixture
from preview_workflow_audit import audit_workflow
sys.path.insert(0,str(ROOT/'scripts/launch'))
from evidence_source import source_identity
from owned_process import processes_using,run_owned
from check_committed_web import export_web
from safe_runtime import clean_environment


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label',required=True);parser.add_argument('--build-label',required=True);args=parser.parse_args()
    for label in [args.label,args.build_label]:
        if not label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    base=ROOT/'docs/launch/evidence';destination=base/(args.label+'-invocation.json')
    if list(base.glob(args.label+'*')):parser.error('Use fresh label; retain previous artifacts')
    build=json.loads((base/(args.build_label+'.json')).read_text(encoding='utf-8'))
    if not build['successful'] or not build.get('committed_blob_bytes_verified'):parser.error('Successful blob-verified candidate required')
    folder=Path(tempfile.mkdtemp(prefix='wefylabs-v6-committed-journey-')).resolve();run_id=uuid.uuid4().hex
    marker={'workspace':str(ROOT.resolve()),'run_id':run_id};(folder/'owner.json').write_text(json.dumps(marker),encoding='utf-8')
    api_socket=socket.socket();api_socket.bind(('127.0.0.1',0));api_port=api_socket.getsockname()[1]
    web_socket=socket.socket();web_socket.bind(('127.0.0.1',0));web_port=web_socket.getsockname()[1]
    origin='http://127.0.0.1:'+str(web_port)
    runtime=OwnedPreviewApi(build['image_id'],frontend_origin=origin,relay_port=api_port)
    record={'execution_status':'PREPARING','successful':False,'run_id':run_id,'temporary_workdir':str(folder),'image_id':build['image_id'],
            'source_commit':build['source_commit'],'runtime_observations':runtime.observed,
            'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'frontend_git_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'frontend_source_mode':'COMMITTED_GIT_BLOBS_FRESH_LOCKED_DEPENDENCIES',
            'fixture_checker_sha256':hashlib.sha256(Path(__file__).with_name('preview_journey_fixture.py').read_bytes()).hexdigest(),
            'runtime_checker_sha256':hashlib.sha256(Path(__file__).with_name('preview_api_runtime.py').read_bytes()).hexdigest(),
            'scope':'Actual committed frontend with fresh locked dependencies and local synthetic import/evidence/API/browser journey. Frontend build precedes API/browser to limit resource overlap. '
                    'No API reply mocks, schema writes requested, data reset, worker/provider/account/deploy action. Imports and visit evidence are retained synthetic application writes. '
                    'Scoped synthetic fixture rows retained and labelled; not erasure/import reversal or release acceptance.'}
    def save():destination.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    save();modules=folder/'source/apps/web/node_modules';outcomes=[]
    try:
        source=folder/'source';source.mkdir();web=source/'apps/web'
        manifest,excluded=export_web(record['frontend_git_commit'],web)
        record['committed_blob_bytes_verified']=True;record['frontend_excluded_paths']=excluded
        names=['apps/web/'+name for name in manifest]
        (source/'.v6-source-files.json').write_text(json.dumps(names),encoding='utf-8')
        record['frontend_source']=source_identity(source)
        names=json.loads((source/'.v6-source-files.json').read_text(encoding='utf-8'))
        hashes={name:hashlib.sha256((source/name).read_bytes()).hexdigest() for name in names
                if (source/name).is_file() and not Path(name).name.startswith('.env') and Path(name).suffix!='.tsbuildinfo'}
        record['frontend_file_hashes']=hashes
        driver=Path(__file__).with_name('check_committed_recovery_workflows.mjs')
        record['driver_sha256']=hashlib.sha256(driver.read_bytes()).hexdigest()
        env=clean_environment()|{'NEXT_PUBLIC_API_URL':origin+'/api/v1','BACKEND_INTERNAL_URL':'http://127.0.0.1:'+str(api_port)+'/api/v1',
            'APPLICATION_PROFILE':'recovery_preview','NEXT_PUBLIC_APPLICATION_PROFILE':'recovery_preview'}
        lock=json.loads((web/'package-lock.json').read_text(encoding='utf-8'))
        from urllib.parse import urlsplit
        for entry in lock['packages'].values():
            if entry.get('resolved'):
                url=urlsplit(entry['resolved'])
                if url.scheme!='https' or url.hostname!='registry.npmjs.org' or url.username or url.password or url.query:
                    raise RuntimeError('Only public npm registry lockfile URLs allowed')
        for name in ['npm-user.conf','npm-global.conf']:(folder/name).write_text('',encoding='utf-8')
        env|={'NEXT_TELEMETRY_DISABLED':'1','NODE_OPTIONS':'--max-old-space-size=2048',
            'NPM_CONFIG_USERCONFIG':str(folder/'npm-user.conf'),'NPM_CONFIG_GLOBALCONFIG':str(folder/'npm-global.conf'),
            'NPM_CONFIG_CACHE':str(folder/'npm-cache'),'NPM_CONFIG_REGISTRY':'https://registry.npmjs.org/',
            'NPM_CONFIG_UPDATE_NOTIFIER':'false'}
        record['execution_status']='INSTALLING_COMMITTED_FRONTEND';save()
        with (base/(args.label+'-install.log')).open('w',encoding='utf-8') as log:
            installed=run_owned([shutil.which('npm.cmd' if os.name=='nt' else 'npm'),'ci','--ignore-scripts','--no-audit','--no-fund'],
                cwd=web,env=env,stdout=log,timeout_seconds=900)
        record['fresh_dependency_install']=installed;outcomes.append(installed);save()
        if installed['exit_code']!=0 or not installed['owned_process_cleanup_verified']:
            raise RuntimeError('Fresh frontend dependency install failed or cleanup unverified')
        package=json.loads((web/'package.json').read_text(encoding='utf-8'));pins={}
        for name in set(package.get('dependencies',{}))|set(package.get('devDependencies',{})):
            actual=json.loads((web/'node_modules'/name/'package.json').read_text(encoding='utf-8'))['version']
            expected=lock['packages']['node_modules/'+name]['version']
            pins[name]={'expected':expected,'actual':actual,'matches':expected==actual}
        record['fresh_direct_dependency_pins']=pins
        if not all(row['matches'] for row in pins.values()) or pins['next']['actual']!='15.5.29':
            raise RuntimeError('Fresh frontend dependency pins do not match reviewed patch')
        record['execution_status']='BUILDING_FRONTEND';save()
        with (base/(args.label+'-build.log')).open('w',encoding='utf-8') as log:
            built=run_owned([shutil.which('node'),str(web/'node_modules/next/dist/bin/next'),'build'],
                            cwd=web,env=env,stdout=log,timeout_seconds=240)
        record['frontend_build']=built;outcomes.append(built)
        if built['exit_code']!=0 or not built['owned_process_cleanup_verified']:
            raise RuntimeError('Actual journey frontend build failed or cleanup unverified')
        api_socket.close();record['execution_status']='STARTING_ACTUAL_API';save()
        runtime.start();record['runtime_observations']=runtime.observed;save()
        def allocated(data):record['allocated_fixture_ids']=data;record['execution_status']='PROVISIONING_SYNTHETIC_FIXTURE';save()
        private,public=seed_journey_fixture(runtime,on_allocated=allocated,past_visit=True)
        record['synthetic_fixture']=public;record['execution_status']='RUNNING_ACTUAL_BROWSER';save()
        web_socket.close()
        with (base/(args.label+'-browser.log')).open('w',encoding='utf-8') as log:
            observed=run_owned([shutil.which('node'),str(driver),'--web',str(web),'--port',str(web_port),
                '--fixture',str(private),'--profile',str(folder/'browser-profile'),'--output',str(base),'--label',args.label],
                cwd=ROOT,env=env,stdout=log,timeout_seconds=300)
        record['browser_process']=observed;outcomes.append(observed)
        result=json.loads((base/(args.label+'.json')).read_text(encoding='utf-8'))
        record['frontend_snapshot_bytes_unchanged']=all((source/name).is_file() and
            hashlib.sha256((source/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items());save()
        if result.get('successful') is True:
            record['read_only_workflow_audit']=audit_workflow(runtime,public,result['workflow_records']);save()
        record['successful']=result.get('successful') is True and record.get('read_only_workflow_audit',{}).get('successful') is True and observed['exit_code']==0 and observed['owned_process_cleanup_verified'] and record['frontend_snapshot_bytes_unchanged']
    except Exception as error:
        record['error_type']=type(error).__name__
        if isinstance(error,RuntimeError):record['failure_stage']=str(error)
    finally:
        api_socket.close();web_socket.close()
        try:record['runtime_cleanup']=runtime.stop()
        except Exception as error:record['runtime_cleanup']={'successful':False,'error_type':type(error).__name__}
        users=processes_using(folder);record['source_reference_pids_after_checks']=users
        safe=not users and all(item['owned_process_cleanup_verified'] for item in outcomes)
        valid=(folder.parent==Path(tempfile.gettempdir()).resolve() and folder.name.startswith('wefylabs-v6-committed-journey-')
               and json.loads((folder/'owner.json').read_text(encoding='utf-8'))==marker)
        if safe and valid:
            if modules.is_symlink() or os.path.isjunction(modules) or not modules.resolve().is_relative_to(folder):
                record['source_cleanup']='RETAINED_DEPENDENCY_OWNERSHIP_UNVERIFIED'
            else:
                try:shutil.rmtree(folder)
                except OSError as error:record['source_cleanup_error_type']=type(error).__name__
                record['source_cleanup']='REMOVED' if not folder.exists() else 'RETAINED_REMOVAL_UNVERIFIED'
        else:record['source_cleanup']='RETAINED_PROCESS_OR_OWNERSHIP_UNVERIFIED'
        record['successful']=record['successful'] and record['runtime_cleanup']['successful'] and record['source_cleanup']=='REMOVED'
        record['execution_status']='COMPLETED' if record['successful'] else 'FAILED';save()
    print(json.dumps({'successful':record['successful'],'execution_status':record['execution_status'],
                      'failure_stage':record.get('failure_stage'),'source_cleanup':record['source_cleanup'],
                      'runtime_cleanup':record['runtime_cleanup'],'evidence':destination.name}))
    return 0 if record['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
