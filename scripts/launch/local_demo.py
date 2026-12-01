"""Run an isolated synthetic API + Redis/Celery worker + Next workspace locally.

All Python child processes deny nonloopback sockets and ignore .env files.
No live credentials are loaded. The demo's JWTs are stored only in an ignored
local runtime file; never print that file or provider/service URLs with keys.
"""
import argparse
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from safe_runtime import clean_environment, install_guard

ROOT=Path(os.environ.get('V6_ORIGINAL_WORKSPACE',Path(__file__).resolve().parents[2]))
STATE=ROOT/'docs/launch/demo.runtime.local.json'
OUT=ROOT/'docs/launch/evidence'


def save(state):
    STATE.write_text(json.dumps(state,indent=2),encoding='utf-8')


def available_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));return sock.getsockname()[1]


def child_environment(state):
    runtime=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
    from urllib.parse import urlsplit,urlunsplit
    redis=urlsplit(runtime['redis_url'])
    env=dict(clean_environment(),DATABASE_URL=runtime['database_url'],
        REDIS_URL=urlunsplit(redis._replace(path='/15')),DATABASE_USE_NULLPOOL='true',
        LOCAL_SIMULATION_ENABLED='true',LOCAL_SIMULATION_ORGANIZATION_ID=state['organization_id'],
        LIVE_EXTERNAL_ACTIONS_ENABLED='false',ENV_FILE=str(Path(state['temp_root'])/'empty.env'),
        V6_ORIGINAL_WORKSPACE=str(ROOT),V6_DEMO_QUEUE=state['queue'],
        V6_DEMO_CHILD=state['queue'],
        PYTHONPATH=str(Path(state['source_root'])/'apps/api'),
        NEXT_PUBLIC_API_URL='',BACKEND_INTERNAL_URL=f"http://127.0.0.1:{state['api_port']}/api/v1")
    return env


async def seed(state):
    import app.models  # noqa: F401 -- canonical metadata registration
    from app.database import AsyncSessionLocal,engine
    from app.models.organization import Organization,OrganizationMember
    from app.models.broker import Broker
    from app.models.property_models import PropertyListing
    from app.models.follow_up_models import FollowUpPolicy
    from app.models.billing_models import EntitlementGrant
    from app.config import settings
    import jwt
    from datetime import UTC,datetime,timedelta
    org_id=uuid.UUID(state['organization_id'])
    owner_id,agent_id,foreign_id=uuid.uuid4(),uuid.uuid4(),uuid.uuid4()
    other_org=uuid.uuid4();property_id=uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([Organization(id=org_id,name='Synthetic recovery lab',slug='v6-demo-'+org_id.hex,is_demo=True,
            default_timezone='UTC',currency_code='INR',reporting_currency_code='INR'),
            Organization(id=other_org,name='Synthetic foreign lab',slug='v6-demo-'+other_org.hex,is_demo=True),
            Broker(id=owner_id,name='Synthetic owner',email=owner_id.hex+'@example.com',onboarding_status='ONBOARDED'),
            Broker(id=agent_id,name='Synthetic agent',email=agent_id.hex+'@example.com',onboarding_status='ONBOARDED'),
            Broker(id=foreign_id,name='Synthetic foreign owner',email=foreign_id.hex+'@example.com',onboarding_status='ONBOARDED')])
        await db.flush()
        db.add_all([OrganizationMember(organization_id=org_id,broker_id=owner_id,role='owner'),
            OrganizationMember(organization_id=org_id,broker_id=agent_id,role='agent'),
            OrganizationMember(organization_id=other_org,broker_id=foreign_id,role='owner'),
            PropertyListing(id=property_id,organization_id=org_id,broker_id=owner_id,title='Synthetic Harbour apartment',
                description='Synthetic inventory for local verification only. No real listing rights or availability asserted.',
                price=800000,currency_code='INR',area_value=1000,bedrooms=2,bathrooms=2,
                property_type='apartment',locality='Synthetic Harbour',city='Synthetic City',status='available'),
            FollowUpPolicy(organization_id=str(org_id),autonomy_level='LEVEL_1',allowed_channels=['EMAIL'],
                quiet_hours_start='00:00',quiet_hours_end='00:00',working_days=[1,2,3,4,5,6,7],
                max_messages_per_day=20,max_messages_per_week=50,min_hours_between_msgs=0)])
        db.add(EntitlementGrant(organization_id=org_id,entitlement_key='exports',limit_value=3,
            valid_from=datetime.now(UTC)-timedelta(minutes=1),valid_to=datetime.now(UTC)+timedelta(hours=24),
            source='SYNTHETIC_LOCAL_DEMO'))
        await db.commit()
    now=datetime.now(UTC)
    def token(broker):
        return jwt.encode({'sub':str(broker),'iat':now,'exp':now+timedelta(hours=2),'auth_version':0},
            settings.SUPABASE_JWT_SECRET,algorithm='HS256')
    state.update(owner_id=str(owner_id),agent_id=str(agent_id),foreign_owner_id=str(foreign_id),
        foreign_organization_id=str(other_org),property_id=str(property_id),owner_token=token(owner_id),
        agent_token=token(agent_id),foreign_token=token(foreign_id))
    save(state);await engine.dispose()


async def fixture_action(state,mode,lead_id):
    from datetime import UTC,datetime
    from sqlalchemy import select
    from app.database import AsyncSessionLocal,engine
    from app.models.lead import Lead
    from app.models.organization import Organization
    from app.models.global_models import ConsentRecord
    from app.models.audit_log import AuditLog
    from app.models.communication_models import ChannelMessage,OmnichannelConversation
    async with AsyncSessionLocal() as db:
        org=await db.get(Organization,uuid.UUID(state['organization_id']))
        lead=await db.scalar(select(Lead).where(Lead.id == uuid.UUID(lead_id),Lead.organization_id == org.id,
            Lead.deleted_at.is_(None)).with_for_update())
        if not org.is_demo or not lead or not (lead.email or '').endswith('.invalid'):
            raise RuntimeError('Only the designated synthetic demo contact is allowed.')
        if mode == 'permit':
            consent=await db.scalar(select(ConsentRecord).where(ConsentRecord.lead_id == lead.id,
                ConsentRecord.organization_id == org.id,ConsentRecord.channel == 'EMAIL',ConsentRecord.purpose == 'marketing'))
            if consent is None:
                db.add(ConsentRecord(organization_id=org.id,lead_id=lead.id,channel='EMAIL',purpose='marketing',
                    status='GRANTED',source='EXPLICIT',granted_at=datetime.now(UTC)))
            db.add(AuditLog(organization_id=org.id,actor_id=uuid.UUID(state['owner_id']),action='demo.synthetic_consent_fixture',
                resource_type='lead',resource_id=str(lead.id),new_values={'simulation':True,'external_customer_permission':False}))
        elif mode == 'reply':
            conversation=await db.scalar(select(OmnichannelConversation).where(
                OmnichannelConversation.organization_id == str(org.id),OmnichannelConversation.lead_id == str(lead.id)).limit(1))
            if not conversation:
                conversation=OmnichannelConversation(organization_id=str(org.id),lead_id=str(lead.id));db.add(conversation);await db.flush()
            key='demo-reply:'+str(lead.id)
            existing=await db.scalar(select(ChannelMessage.id).where(ChannelMessage.organization_id == str(org.id),ChannelMessage.idempotency_key == key))
            if not existing:
                db.add(ChannelMessage(organization_id=str(org.id),lead_id=str(lead.id),conversation_id=conversation.id,
                    provider_name='local_simulation',channel='email',direction='inbound',sender_identifier=lead.email,
                    recipient_identifier='synthetic-agent@example.invalid',content='Synthetic buyer reply: please arrange a property visit.',
                    delivery_status='received',idempotency_key=key,metadata_={'simulation':True,'source':'EXPLICIT_BUYER_FIXTURE'},received_at=datetime.now(UTC)))
                lead.last_message_at=datetime.now(UTC)
        await db.commit()
    await engine.dispose()


def launch(production=False, web_api_only=False):
    from local_services import start
    from run_web_checks import snapshot_web
    from run_pytest import excluded
    from evidence_source import source_identity
    import psutil
    start();OUT.mkdir(parents=True,exist_ok=True)
    if STATE.exists():
        previous=json.loads(STATE.read_text(encoding='utf-8'))
        for item in previous.get('processes',[]):
            try:
                if abs(psutil.Process(item['pid']).create_time()-item['created']) < 1:
                    raise RuntimeError('An owned demo is already running. Stop it before creating another.')
            except psutil.NoSuchProcess:
                pass
    temp=Path(tempfile.mkdtemp(prefix='wefylabs-v6-demo-'))
    source=temp/'source';web,modules,installed=snapshot_web(source)
    names=subprocess.check_output(['git','ls-files','-z','apps/api','scripts/launch'],cwd=ROOT).decode().rstrip('\0').split('\0')
    # Include this new launcher while it is being developed; it contains no keys.
    names.append('scripts/launch/local_demo.py')
    for name in set(names):
        original=ROOT/name
        if original.is_file() and not excluded(name):
            target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(original,target)
    (temp/'empty.env').write_text('',encoding='utf-8')
    state={'organization_id':str(uuid.uuid4()),'queue':'v6-recovery-'+uuid.uuid4().hex,'production_build':production,
        'api_port':available_port(),'web_port':available_port(),'temp_root':str(temp),'source_root':str(source),
        'node_modules_target':str(installed),'processes':[],'source_identity':source_identity(source),
        'web_api_only':web_api_only}
    save(state);env=child_environment(state);launcher=source/'scripts/launch/local_demo.py'
    if production:
        with (OUT/'demo-build.log').open('wb') as log:
            built=subprocess.run([shutil.which('npm.cmd' if os.name=='nt' else 'npm'),'run','build'],
                cwd=web,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=900,check=False)
        if built.returncode:
            raise RuntimeError('Frozen production build failed; inspect demo-build.log. No demo services started.')
    seed_result=subprocess.run([sys.executable,str(launcher),'--mode','seed'],cwd=source/'apps/api',env=env,
        capture_output=True,timeout=90,check=False)
    (OUT/'demo-seed.log').write_bytes(seed_result.stdout+seed_result.stderr)
    if seed_result.returncode:
        raise RuntimeError('Synthetic seed failed; inspect the private local demo log.')
    state=json.loads(STATE.read_text(encoding='utf-8'))
    commands={'api':[sys.executable,str(launcher),'--mode','api'],
        'worker':[sys.executable,str(launcher),'--mode','worker'],
        'pump':[sys.executable,str(launcher),'--mode','pump'],
        'web':[shutil.which('node'),str(installed/'next/dist/bin/next'),'start' if production else 'dev','--hostname','127.0.0.1','--port',str(state['web_port'])]}
    if web_api_only:
        commands={name:command for name,command in commands.items() if name in {'api','web'}}
    for name,command in commands.items():
        log=(OUT/f'demo-{name}.log').open('wb')
        process=subprocess.Popen(command,cwd=web if name=='web' else source/'apps/api',env=env,stdin=subprocess.DEVNULL,
            stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        log.close();state['processes'].append({'name':name,'pid':process.pid,'created':psutil.Process(process.pid).create_time()})
        save(state)
    print(json.dumps({'scope':('Synthetic loopback only; frozen API/web; real PostgreSQL/Redis; no worker or pump started' if web_api_only else
            'Synthetic loopback only; frozen API/web; real PostgreSQL/Redis/Celery; simulated ACCEPTED transport'),
        'api_port':state['api_port'],'web_port':state['web_port'],'organization_id':state['organization_id'],
        'processes':[{'name':p['name'],'pid':p['pid']} for p in state['processes']]},indent=2))


def stop():
    import psutil
    from run_web_checks import detach_modules
    state=json.loads(STATE.read_text(encoding='utf-8'));source=Path(state['source_root']).resolve()
    for item in reversed(state['processes']):
        try:
            process=psutil.Process(item['pid'])
            if abs(process.create_time()-item['created']) >= 1 or not Path(process.cwd()).resolve().is_relative_to(source):
                raise RuntimeError('Process ownership changed; refuse to stop it.')
            children=process.children(recursive=True)
            for child in reversed(children):child.terminate()
            process.terminate();psutil.wait_procs(children+[process],timeout=10)
        except psutil.NoSuchProcess:
            pass
    temp=Path(state['temp_root']).resolve()
    if temp.parent != Path(tempfile.gettempdir()).resolve() or not temp.name.startswith('wefylabs-v6-demo-') or source.parent != temp:
        raise RuntimeError('Unexpected temporary source path; refuse recursive cleanup.')
    detach_modules(source/'apps/web/node_modules',Path(state['node_modules_target']).resolve())
    shutil.rmtree(temp)
    state['processes']=[];state['stopped']=True;save(state)
    print('Owned synthetic demo processes stopped; disposable source removed; database evidence retained.')


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=['launch','stop','seed','api','worker','pump','permit','reply'],required=True)
    parser.add_argument('--lead-id')
    parser.add_argument('--production',action='store_true',help='Build and exercise the frozen production frontend.')
    parser.add_argument('--web-api-only',action='store_true',help='Preview API/frontend without starting worker or pump.')
    args=parser.parse_args()
    if args.mode=='launch':launch(args.production,args.web_api_only);return
    if args.mode=='stop':stop();return
    state=json.loads(STATE.read_text(encoding='utf-8'))
    if os.environ.get('V6_DEMO_CHILD') != state['queue']:
        # Public CLI convenience modes also run with the same clean environment;
        # never let inherited DATABASE_URL or provider keys enter a fixture action.
        from local_services import start
        start()
        launcher=Path(state['source_root'])/'scripts/launch/local_demo.py'
        command=[sys.executable,str(launcher),'--mode',args.mode]
        if args.lead_id:command+=['--lead-id',args.lead_id]
        result=subprocess.run(command,cwd=Path(state['source_root'])/'apps/api',env=child_environment(state),
            capture_output=True,timeout=90,check=False)
        (OUT/f'demo-{args.mode}-fixture.log').write_bytes(result.stdout+result.stderr)
        if result.returncode:raise RuntimeError('Isolated synthetic fixture action failed; inspect local private log.')
        print('Explicit synthetic fixture action completed; no external provider called.')
        return
    install_guard()
    sys.path.insert(0,str(Path(state['source_root'])/'apps/api'))
    if args.mode=='seed':asyncio.run(seed(state));return
    if args.mode in {'permit','reply'}:asyncio.run(fixture_action(state,args.mode,args.lead_id));return
    if args.mode=='api':
        import uvicorn
        uvicorn.run('app.main:app',host='127.0.0.1',port=state['api_port'],access_log=False);return
    from app.celery_app import celery_app
    celery_app.conf.task_routes={'communication.process_outbound_queue':{'queue':state['queue']}}
    if args.mode=='worker':
        celery_app.worker_main(['worker','--pool=solo','--concurrency=1','--without-gossip','--without-mingle',
            '--without-heartbeat','--loglevel=WARNING','--queues',state['queue']]);return
    for _ in range(900):
        celery_app.send_task('communication.process_outbound_queue',kwargs={'batch_size':20,'organization_id':state['organization_id']},queue=state['queue'])
        time.sleep(2)


if __name__ == '__main__':main()
