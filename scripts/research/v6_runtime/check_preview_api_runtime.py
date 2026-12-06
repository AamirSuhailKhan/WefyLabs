"""Actual shipping candidate entrypoint and HTTP readiness against existing local lab."""
import argparse
import hashlib
import json
from pathlib import Path

import httpx

from preview_api_runtime import OwnedPreviewApi, ROOT


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--label',required=True)
    parser.add_argument('--build-label',required=True);args=parser.parse_args()
    for label in [args.label,args.build_label]:
        if not label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    base=ROOT/'docs/launch/evidence';output=base/(args.label+'.json')
    if output.exists():parser.error('Use fresh label')
    build=json.loads((base/(args.build_label+'.json')).read_text(encoding='utf-8'))
    if not build['successful'] or not build.get('committed_blob_bytes_verified'):
        parser.error('Successful blob-verified build required')
    runtime=OwnedPreviewApi(build['image_id']);checks=[]
    result={'successful':False,'execution_status':'RUNNING','source_commit':build['source_commit'],
        'image_id':build['image_id'],'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'runtime_checker_sha256':hashlib.sha256(Path(__file__).with_name('preview_api_runtime.py').read_bytes()).hexdigest(),
        'scope':'Actual image default entrypoint/HTTP server with existing owned synthetic PG/Redis on '
            'disposable internal network and loopback HTTP; no source mounts or schema writes requested. '
            'Readiness is SELECT1/PING connectivity, not schema semantics, approved worker or release acceptance. '
            'No provisioned login/browser/task/provider acceptance in this check.'}
    output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    try:
        runtime.start()
        with httpx.Client(trust_env=False,timeout=10) as client:
            for name,path,method,expected in [
                ('live','/health/liveness','GET',200),
                ('ready','/health/readiness','GET',200),
                ('docs_unavailable','/openapi.json','GET',503),
                ('registration_unavailable','/api/v1/auth/register','POST',503),
                ('queue_trailing_alias_unavailable','/api/v1/recovery/queue/','GET',503),
                ('queue_wrong_method_unavailable','/api/v1/recovery/queue','POST',503),
                ('legacy_execute_unavailable','/api/v1/leads/11111111-1111-4111-8111-111111111111/sales-actions/22222222-2222-4222-8222-222222222222/execute','POST',503),
                ('workspace_auth_required','/api/v1/recovery/workspaces','GET',401),
                ('queue_auth_required','/api/v1/recovery/queue','GET',401)]:
                response=client.request(method,runtime.base_url+path,
                    **({'content':b'not-json','headers':{'Content-Type':'application/json'}} if method=='POST' else {}))
                valid=response.status_code==expected and 'no-store' in response.headers.get('cache-control','')
                denial_code=None
                if expected==503:
                    body=response.json()
                    denial_code=body.get('detail',{}).get('code') if isinstance(body,dict) else None
                    valid=valid and denial_code=='FEATURE_OUTSIDE_ACTIVE_SURFACE'
                checks.append({'case':name,'status':response.status_code,'expected':expected,
                               'successful':valid,'cache_control':response.headers.get('cache-control'),
                               'api_denial_code':denial_code})
        result['successful']=all(item['successful'] for item in checks)
    except Exception as error:
        result.update(error_type=type(error).__name__,
            failure_stage=str(error) if isinstance(error,RuntimeError) else '<see error type>',
            sanitized_diagnostic=runtime.diagnostic())
    finally:
        result['runtime_observations']=runtime.observed;result['checks']=checks
        try:cleanup=runtime.stop()
        except Exception as error:cleanup={'successful':False,'error_type':type(error).__name__}
        result['cleanup']=cleanup;result['successful']=result['successful'] and cleanup['successful']
        result['execution_status']='COMPLETED' if result['successful'] else 'FAILED'
        output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'successful':result['successful'],'checks':len(checks),'cleanup':result['cleanup'],
                      'error_type':result.get('error_type'),'evidence':output.name}))
    return 0 if result['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
