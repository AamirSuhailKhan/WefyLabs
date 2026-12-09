"""Run the actual CI smoke shell recipe locally with isolated owned names.

Uses a cached immutable API/PG/Redis image, no deployment or provider accounts.
Filters CI add-mask values before retaining logs. Removes only labelled resources.
"""
import hashlib
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import uuid
import yaml

ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'docs/audit/local-20261207'
sys.path.insert(0,str(ROOT/'scripts/launch'))
from safe_runtime import clean_environment
from local_services import LABEL


def docker(*args):
    return subprocess.run(['docker',*args],capture_output=True,text=True,encoding='utf-8',env=clean_environment(),timeout=60)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--label',default='ci-smoke-rehearsal');args=parser.parse_args()
    if not args.label.replace('-','').isalnum():raise ValueError('Invalid label')
    result_path=OUT/(args.label+'.json')
    if result_path.exists():raise SystemExit('Retain previous rehearsal; use a fresh audit directory')
    doc=yaml.safe_load((ROOT/'.github/workflows/ci-cd.yml').read_text(encoding='utf-8'))
    steps=doc['jobs']['devsecops-pipeline']['steps']
    recipe=next(s['run'] for s in steps if s['name']=='Real Health & Readiness Smoke Test')
    build=json.loads((ROOT/'docs/launch/evidence/recovery-shipping-consent-build-20261207.json').read_text())
    runtime=json.loads((ROOT/'docs/launch/runtime.local.json').read_text())
    assert build['successful'] and build['committed_blob_bytes_verified']
    run_id=uuid.uuid4().hex;prefix='wl-audit-ci-'+run_id[:12]+'-';label='wefylabs.audit.run='+run_id
    services=[]
    for name in runtime['containers']:
        info=json.loads(docker('inspect',name).stdout)[0]
        assert info['Config']['Labels']['wefylabs.v6.workspace']==LABEL
        services.append(info['Image'])
    pg_image,redis_image=services
    for image in [build['image_id'],pg_image,redis_image]:
        if docker('image','inspect',image).returncode:raise RuntimeError('Required cached image unavailable')
    with socket.socket() as reservation:
        reservation.bind(('127.0.0.1',0));port=reservation.getsockname()[1]
    recipe=recipe.replace('wefylabs/api:${{ github.sha }}',build['image_id'])
    recipe=recipe.replace('pgvector/pgvector:pg16',pg_image).replace('redis:7-alpine',redis_image)
    recipe=recipe.replace('smoke-',prefix).replace('127.0.0.1:8000',f'127.0.0.1:{port}')
    # Only resource isolation/name/immutable-image substitutions. No app startup,
    # migration, signing validation or readiness assertion is bypassed.
    recipe=recipe.replace('docker network create ',f'docker network create --label {label} ')
    recipe=recipe.replace('docker run ',f'docker run --label {label} --pull=never ')
    shell=shutil.which('bash') if os.name!='nt' else 'C:/Program Files/Git/bin/bash.exe'
    if not shell or not Path(shell).is_file():raise RuntimeError('Git Bash required for the local CI shell rehearsal')
    record={'successful':False,'run_id':run_id,'api_image':build['image_id'],
            'recipe_sha256':hashlib.sha256(recipe.encode()).hexdigest(),
            'scope':'Actual CI shell recipe with unique labelled local names, owned bridge network, loopback port and immutable cached image substitutions. Bridge egress is possible; no provider calls are made by the preview. Not a GitHub runner execution.'}
    names=[prefix+part for part in ['api','migrate','redis','pg']]
    try:
        with tempfile.TemporaryDirectory(prefix='wefylabs-audit-ci-') as folder:
            script=Path(folder)/'smoke.sh';script.write_text(recipe,encoding='utf-8',newline='\n')
            # A separate bash -n check precedes actual execution.
            checked=subprocess.run([shell,'--noprofile','--norc','-n',str(script)],capture_output=True,env=clean_environment(),timeout=30)
            assert checked.returncode==0
            record['bash_syntax_verified']=True
            process=subprocess.Popen([shell,'--noprofile','--norc',str(script)],cwd=folder,env=clean_environment(),
                                     stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',
                                     creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            masks=[]
            with (OUT/(args.label+'-shell.log')).open('w',encoding='utf-8') as log:
                for line in process.stdout:
                    if line.startswith('::add-mask::'):
                        masks.append(line.strip().removeprefix('::add-mask::'));log.write('[ephemeral CI signing key masked]\n');continue
                    for value in masks:line=line.replace(value,'[REDACTED_SYNTHETIC_KEY]')
                    log.write(line);log.flush()
            record['exit_code']=process.wait(timeout=15)
            if (Path(folder)/'readiness.json').exists():
                ready=json.loads((Path(folder)/'readiness.json').read_text())
                record['readiness']={k:ready.get(k) for k in ['status','database','cache']}
            record['successful']=record['exit_code']==0 and record.get('readiness',{}).get('status')=='ready'
    finally:
        cleaned=[]
        for name in names:
            existing=docker('inspect','--format','{{index .Config.Labels "wefylabs.audit.run"}}',name)
            if existing.returncode:continue
            if existing.stdout.strip()!=run_id:raise RuntimeError('Resource ownership differs; refusing cleanup')
            removed=docker('rm','-fv',name);assert removed.returncode==0;cleaned.append(name)
        network=prefix+'net'
        existing=docker('network','inspect','--format','{{index .Labels "wefylabs.audit.run"}}',network)
        if existing.returncode==0:
            assert existing.stdout.strip()==run_id
            assert docker('network','rm',network).returncode==0
        record['owned_resource_cleanup']=all(docker('inspect',name).returncode!=0 for name in names) and docker('network','inspect',network).returncode!=0
        record['successful']=record['successful'] and record['owned_resource_cleanup']
        result_path.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(record));raise SystemExit(0 if record['successful'] else 1)


if __name__=='__main__':main()
