"""Offline current-source SDK checks using an existing pinned local test image.

No pulls/builds, credentials, provider requests, database connections or deployment.
The selected cached image is a dependency environment, not a current release image.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path('/verification/source') if '--child' in sys.argv else Path(__file__).resolve().parents[3]
if '--child' not in sys.argv:
    sys.path.insert(0,str(ROOT/'scripts/launch'))
    from evidence_source import source_identity
    from safe_runtime import clean_environment
    from local_services import LABEL

IMAGE='sha256:e79d0547913361538e3bbc9269f1bbcd855f9f7a93161cfb627b7dd8a998fb46'
TESTS=['tests/test_master_sdk_lifecycle.py','tests/test_google_adapter_contract.py',
    '/verification/source/tests/audit/test_v6_model_transport.py',
    '/verification/source/tests/audit/test_v6_model_attempts.py']
OUT=ROOT/'docs/launch/evidence'


def docker(*args,timeout=30):
    return subprocess.run(['docker',*args],capture_output=True,text=True,encoding='utf-8',
        errors='replace',env=clean_environment(),timeout=timeout,check=True).stdout


def freeze(destination):
    names=subprocess.check_output(['git','ls-files','-z','apps/api/app'],cwd=ROOT).decode().rstrip('\0').split('\0')
    names=[name for name in names if name.endswith('.py')]
    names+=['apps/api/app/core/domain/currency_reference_2026_09_17.json',
        'apps/api/requirements.lock.txt','apps/api/requirements-test.txt',
        'apps/api/tests/conftest.py','apps/api/tests/__init__.py',
        'apps/api/tests/test_master_sdk_lifecycle.py','apps/api/tests/test_google_adapter_contract.py',
        'tests/audit/test_v6_model_transport.py','tests/audit/test_v6_model_attempts.py',
        'scripts/launch/safe_runtime.py']
    manifest={}
    for name in sorted(set(names)):
        original=ROOT/name
        if not original.is_file():
            raise RuntimeError('Required allowlisted source missing: '+name)
        target=destination/name;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(original,target)
        manifest[name]=hashlib.sha256(target.read_bytes()).hexdigest()
    (destination/'source-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(),len(manifest)


def child():
    import asyncio
    import importlib.metadata as metadata
    import platform
    import xml.etree.ElementTree as ET
    sys.path.insert(0,'/verification/source/scripts/launch')
    from safe_runtime import install_guard
    install_guard()
    source=Path('/verification/source')
    expected={}
    for name in ['requirements.lock.txt','requirements-test.txt']:
        for line in (source/'apps/api'/name).read_text().splitlines():
            if line and not line.startswith('#'):
                package,version=line.split('==');expected[package]=version
    installed={}
    for package in expected:
        try:installed[package]=metadata.version(package)
        except metadata.PackageNotFoundError:installed[package]=None
    mismatch={key:{'expected':value,'actual':installed[key]} for key,value in expected.items() if installed[key]!=value}
    result={'python':platform.python_version(),'locked_distributions':len(expected),
        'versions':installed,'pin_mismatches':mismatch,'native_sdk_checks':[],
        'network':'Docker network none plus Python external socket/DNS denial',
        'provider_requests':0,'provider_acceptance':'NOT VERIFIED'}
    if mismatch or sys.version_info[:2]!=(3,11):
        result['successful']=False
    else:
        async def native():
            from openai import AsyncOpenAI
            from anthropic import AsyncAnthropic
            from google import genai
            from google.genai import types
            for factory,name in [(AsyncOpenAI,'openai'),(AsyncAnthropic,'anthropic')]:
                client=factory(api_key='synthetic-offline-not-a-provider-key',max_retries=0,timeout=25)
                try:
                    endpoint=client.chat.completions if name=='openai' else client.messages
                    assert callable(endpoint.create)
                    assert client.max_retries==0
                    result['native_sdk_checks'].append(name+' constructs with retries disabled and closes')
                finally:await client.close()
            client=genai.Client(api_key='synthetic-offline-not-a-provider-key',vertexai=False,
                http_options=types.HttpOptions(timeout=25000,retry_options=types.HttpRetryOptions(attempts=1)))
            try:
                assert callable(client.aio.chats.create)
                result['native_sdk_checks'].append('google constructs retry configuration and async chat interface and closes')
            finally:
                await client.aio.aclose();client.close()
        asyncio.run(native())
        os.chdir(source/'apps/api')
        sys.path.insert(0,str(source/'apps/api'));sys.path.insert(0,str(source/'tests/audit'))
        import pytest
        class Collection:
            collected=None
            def pytest_collection_finish(self,session):self.collected=len(session.items)
        collection=Collection()
        code=pytest.main(['-q','-p','no:cacheprovider','--tb=short','--timeout=45',
            '-k','not test_complete_safe_live_inference_path_when_authorized',
            '--junitxml=/tmp/sdk-checks.xml',*TESTS],plugins=[collection])
        suite=ET.parse('/tmp/sdk-checks.xml').getroot()
        rows=list(suite.iter('testsuite'))
        result['pytest']={key:sum(int(row.get(key,0)) for row in rows) for key in ['tests','failures','errors','skipped']}
        result['pytest']['exit_code']=int(code)
        result['pytest']['selected_collected_tests']=collection.collected
        result['pytest']['xml_test_count_includes_subtests']=True
        result['excluded_live_test']='test_complete_safe_live_inference_path_when_authorized; live provider calls are outside this offline selection'
        result['successful']=code==0 and result['pytest']['tests']>0 and result['pytest']['skipped']==0
    print('V6_RUNTIME_RESULT='+json.dumps(result),flush=True)
    return 0 if result['successful'] else 1


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--child',action='store_true');parser.add_argument('--label',default='pinned-sdk-offline')
    args=parser.parse_args()
    if args.child:return child()
    if not args.label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    OUT.mkdir(parents=True,exist_ok=True);target=OUT/(args.label+'.json')
    if target.exists():parser.error('Use a fresh label; prior evidence is retained')
    image=json.loads(docker('image','inspect',IMAGE))[0]
    # Refuse unexpected baked application secrets. Only base/runtime settings
    # observed in this cached image are eligible; values are never printed.
    allowed={'PATH','LANG','GPG_KEY','PYTHON_VERSION','PYTHON_SHA256','PYTHONUNBUFFERED',
        'PYTHONDONTWRITEBYTECODE','ENV','PORT','WORKERS','LOG_LEVEL'}
    if any(item.split('=',1)[0] not in allowed for item in image['Config'].get('Env',[])):
        raise RuntimeError('Unexpected image environment key; refusing execution')
    if image['Id']!=IMAGE:raise RuntimeError('Cached dependency image identity mismatch')
    run_id=uuid.uuid4().hex;name='wefylabs-v6-sdk-'+run_id[:12]
    before=source_identity();result=None;created=False;failure=None
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-sdk-') as temp:
        workspace=Path(temp);source=workspace/'source'
        digest,count=freeze(source)
        shutil.copyfile(Path(__file__),workspace/'probe.py')
        env=clean_environment()
        entries=['ENV','DATABASE_URL','REDIS_URL','SUPABASE_JWT_SECRET','PYTHONDONTWRITEBYTECODE','PYTHONIOENCODING']
        command=['create','--name',name,'--label','wefylabs.v6.workspace='+LABEL,
            '--label','wefylabs.v6.run='+run_id,'--network','none','--read-only','--memory','768m',
            '--cpus','1','--pids-limit','128','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--tmpfs','/tmp:rw,noexec,nosuid,size=128m','--mount',f'type=bind,source={workspace},target=/verification,readonly',
            '--workdir','/tmp','--entrypoint','python']
        for key in entries:command+=['--env',key+'='+env[key]]
        command+=['--env','ENV_FILE=/tmp/nonexistent-v6-empty.env',
            '--env','PYTHONPATH=/verification/source/apps/api:/verification/source/tests/audit',
            IMAGE,'/verification/probe.py','--child']
        try:
            docker(*command);created=True
            process=subprocess.run(['docker','start','--attach',name],capture_output=True,text=True,
                encoding='utf-8',errors='replace',env=env,timeout=300,check=False)
            log=process.stdout+process.stderr
            (OUT/(args.label+'.log')).write_text(log,encoding='utf-8')
            markers=[line for line in process.stdout.splitlines() if line.startswith('V6_RUNTIME_RESULT=')]
            if markers:result=json.loads(markers[-1].split('=',1)[1])
            else:failure='Child did not produce a result; inspect the retained local log'
            if process.returncode:failure=failure or 'Offline child checks failed'
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            failure='Owned offline container command failed or reached its deadline'
        finally:
            if created:
                actual=json.loads(docker('inspect',name))[0]['Config']['Labels']
                if actual.get('wefylabs.v6.workspace')!=LABEL or actual.get('wefylabs.v6.run')!=run_id:
                    raise RuntimeError('Container ownership changed; refuse cleanup')
                docker('rm','--force',name)
        after=source_identity()
        evidence={'run_at_utc':datetime.now(timezone.utc).isoformat(),'source_before':before,'source_after':after,
            'allowlisted_source_manifest_sha256':digest,'allowlisted_source_file_count':count,
            'cached_dependency_image_id':IMAGE,'harness_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'result':result,'error':failure,'owned_container_removed':created,
            'scope':'Current allowlisted API source in cached exact dependency image; no pull/build, accounts, requests or database',
            'limits':['Not a rebuilt release image or full backend/worker acceptance.',
                'Constructor/interface checks and transport/normalization doubles do not prove live provider/model/account availability.'],
            'successful':bool(result and result['successful'] and not failure)}
        target.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
        print(json.dumps({'successful':evidence['successful'],'result':str(target),'error':failure,
            'pytest':result.get('pytest') if result else None},indent=2))
        return 0 if evidence['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
