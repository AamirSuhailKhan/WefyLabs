"""Inspect an owned shipping image without network, source mounts or task execution."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/launch'))
from local_services import LABEL
from safe_runtime import clean_environment
from run_container_checks import cleanup_owned_container

CODE = r'''
import asyncio, hashlib, importlib.metadata as metadata, json, os, platform, socket, subprocess
from pathlib import Path
root=Path('/app')
hashes={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
        for folder in ['app','alembic','scripts'] for p in (root/folder).rglob('*') if p.is_file()}
for name in ['alembic.ini','entrypoint.sh']:
    hashes[name]=hashlib.sha256((root/name).read_bytes()).hexdigest()
packages={re_name:dist.version for dist in metadata.distributions()
          if (re_name:=dist.metadata.get('Name'))}
pip=subprocess.run(['python','-m','pip','check'],capture_output=True,text=True,timeout=30)
native={}
for name,cmd in [('tesseract',['tesseract','--version']),('pdftotext',['pdftotext','-v'])]:
    process=subprocess.run(cmd,capture_output=True,text=True,timeout=15)
    native[name]={'exit_code':process.returncode,'version':(process.stdout+process.stderr).splitlines()[0]}
network_calls=[]
def deny(name):
    def call(*args,**kwargs):
        network_calls.append(name)
        raise PermissionError('Isolated shipping probe forbids Python network')
    return call
socket.socket.connect=deny('connect')
socket.socket.connect_ex=deny('connect_ex')
socket.getaddrinfo=deny('getaddrinfo')
from app.main import app, lifespan
from app.infrastructure.events.event_bus import event_bus
from app.infrastructure.security.worker_profile import RecoveryBackgroundUnavailable
from app.celery_app import celery_app
before=(len(event_bus._handlers),len(event_bus._wildcard_handlers))
async def startup():
    async with lifespan(app):
        return {'profile':app.state.application_profile,'operations':len(app.state.recovery_preview_operations)}
startup_result=asyncio.run(startup())
after=(len(event_bus._handlers),len(event_bus._wildcard_handlers))
guards={}
for name in ['Worker','WorkController','Beat']:
    try:
        getattr(celery_app,name)()
    except RecoveryBackgroundUnavailable:
        guards[name]=True
    else:
        guards[name]=False
result={'uid':os.getuid(),'python':platform.python_version(),'packages':packages,'pip_check_exit':pip.returncode,
        'native':native,'source_hashes':hashes,'startup':startup_result,'initial_event_handlers':before,
        'event_handlers_unchanged':before==after,'worker_startup_guards':guards,'observed_python_network_calls':network_calls,
        'environment_files_in_app':[str(p.relative_to(root)) for p in root.rglob('.env*') if p.is_file()]}
print('SHIPPING_RESULT='+json.dumps(result))
'''


def normalized(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-label',required=True)
    parser.add_argument('--label',required=True)
    args=parser.parse_args()
    for label in [args.label,args.build_label]:
        if not label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    evidence=ROOT/'docs/launch/evidence';output=evidence/(args.label+'.json')
    if output.exists():parser.error('Retain prior evidence; use fresh label')
    build=json.loads((evidence/(args.build_label+'.json')).read_text(encoding='utf-8'))
    if not build['successful'] or not build.get('committed_blob_bytes_verified'):
        parser.error('Successful owned image build with verified committed blob bytes required')
    manifest_path=evidence/build['source_manifest'];raw=manifest_path.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==build['source_manifest_sha256']
    manifest=json.loads(raw)
    expected={name:digest for name,digest in manifest.items()
              if name.startswith(('app/','alembic/','scripts/')) or name in ['alembic.ini','entrypoint.sh']}
    # Dockerfile.prod intentionally removes CR at line endings for the shell
    # entrypoint. Account for that one declared transform; other bytes stay exact.
    dockerfile=subprocess.check_output(['git','show',build['source_commit']+':apps/api/Dockerfile.prod'],cwd=ROOT)
    assert hashlib.sha256(dockerfile).hexdigest()==manifest['Dockerfile.prod']
    assert b"sed -i 's/\\r$//' /app/entrypoint.sh" in dockerfile
    entrypoint=subprocess.check_output(['git','show',build['source_commit']+':apps/api/entrypoint.sh'],cwd=ROOT)
    assert hashlib.sha256(entrypoint).hexdigest()==manifest['entrypoint.sh']
    expected['entrypoint.sh']=hashlib.sha256(re.sub(rb'\r(?=\n|$)',b'',entrypoint)).hexdigest()
    image=build['image_id']
    actual=json.loads(subprocess.check_output(['docker','image','inspect',image],
                     env=clean_environment(),text=True,encoding='utf-8',timeout=30))[0]
    assert actual['Id']==image
    assert actual['Config']['Labels']['wefylabs.v6.workspace']==LABEL
    assert actual['Config']['Labels']['wefylabs.v6.run']==build['run_id']
    run_id=uuid.uuid4().hex;name='wefylabs-v6-shipping-probe-'+run_id[:12]
    result={'successful':False,'image_id':image,'source_commit':build['source_commit'],
            'source_manifest_sha256':build['source_manifest_sha256'],
            'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'network_mode':'none','readonly_root':True,'source_mounts':False,
            'scope':'Actual built image, no network, no source mount; nonroot/dependency/native executables, '
                'actual production app import/lifespan and pre-constructor background startup guards. '
                'No entrypoint/readiness/DB/Redis/server/HTTP/browser/worker task/provider/release acceptance. '
                'Python connect/connect_ex/getaddrinfo observation is not universal native I/O instrumentation.'}
    command=['docker','run','--pull=never','--name',name,'--label','wefylabs.v6.workspace='+LABEL,
             '--label','wefylabs.v6.run='+run_id,'--network','none','--read-only','--tmpfs','/tmp:rw,nosuid,nodev,size=128m',
             '--memory','1536m','--cpus','1','--cap-drop','ALL','--security-opt','no-new-privileges',
             '-e','ENV=production','-e','APPLICATION_PROFILE=recovery_preview',
             '-e','LIVE_EXTERNAL_ACTIONS_ENABLED=false','-e','AUTO_CREATE_SCHEMA_ON_STARTUP=false',
             '-e','SECRET_KEY=v6-synthetic-shipping-key-not-a-real-secret',
             '-e','SUPABASE_JWT_SECRET=v6-synthetic-shipping-jwt-not-a-real-secret',
             '-e','DATABASE_URL=postgresql+asyncpg://synthetic:synthetic@127.0.0.1:1/synthetic',
             '-e','REDIS_URL=redis://127.0.0.1:1/0','--entrypoint','python',image,'-c',CODE]
    try:
        process=subprocess.run(command,env=clean_environment(),capture_output=True,text=True,
                               encoding='utf-8',errors='replace',timeout=180)
        result['exit_code']=process.returncode
        markers=[line.split('=',1)[1] for line in process.stdout.splitlines() if line.startswith('SHIPPING_RESULT=')]
        if process.returncode!=0 or len(markers)!=1:
            result['failure_diagnostic_tail']=(process.stdout+process.stderr)[-3000:]
        else:
            observed=json.loads(markers[0]);result['observed']=observed
            observed_hashes=observed.pop('source_hashes')
            result['packaging_transforms']={'entrypoint.sh':{'operation':'Dockerfile sed removes CR at line endings',
                'committed_sha256':manifest['entrypoint.sh'],'expected_packaged_sha256':expected['entrypoint.sh']}}
            result['observed_packaged_manifest_sha256']=hashlib.sha256(
                json.dumps(observed_hashes,sort_keys=True).encode()).hexdigest()
            result['expected_packaged_manifest_sha256']=hashlib.sha256(
                json.dumps(expected,sort_keys=True).encode()).hexdigest()
            mismatches=sorted(name for name in set(expected)|set(observed_hashes)
                              if expected.get(name)!=observed_hashes.get(name))
            result.update(packaged_source_files=len(expected),packaged_source_mismatches=mismatches)
            lock=subprocess.check_output(['git','show',build['source_commit']+':apps/api/requirements.lock.txt'],
                                         cwd=ROOT,text=True,encoding='utf-8')
            pins={normalized(line.split('==')[0]):line.split('==')[1] for line in lock.splitlines()
                  if line.strip() and not line.lstrip().startswith('#')}
            packages={normalized(key):value for key,value in observed['packages'].items()}
            result['locked_distributions']=len(pins)
            result['pin_mismatches']=[key for key,value in pins.items() if packages.get(key)!=value]
            result['successful']=(not mismatches and not result['pin_mismatches']
                and observed['uid']!=0 and observed['python']=='3.11.18' and observed['pip_check_exit']==0
                and all(item['exit_code']==0 for item in observed['native'].values())
                and observed['startup']=={'profile':'recovery_preview','operations':28}
                and observed['initial_event_handlers']==[0,0] and observed['event_handlers_unchanged']
                and all(observed['worker_startup_guards'].values())
                and not observed['observed_python_network_calls'] and not observed['environment_files_in_app'])
    except Exception as error:
        result['error_type']=type(error).__name__
    finally:
        removed,error=cleanup_owned_container(name,run_id)
        result['owned_container_removed']=removed
        if error:result['cleanup_error']=error
        result['successful']=result['successful'] and removed
        output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result.get(key) for key in ['successful','exit_code','packaged_source_files',
        'packaged_source_mismatches','locked_distributions','pin_mismatches','owned_container_removed','error_type']}))
    return 0 if result['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
