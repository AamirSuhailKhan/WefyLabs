"""Provision explicitly synthetic scoped records inside the owned local API image.

Fixture records are retained and labelled as synthetic; this is not import
reversal, erasure, customer provisioning, lawful-source verification or billing.
Only fixture IDs/names/roles are public; the password stays in owned private Temp.
"""
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import uuid

from preview_api_runtime import LABEL, clean_environment, docker

SEED = r'''
import asyncio,json,sys,uuid
from datetime import UTC,datetime,timedelta
from urllib.parse import urlsplit
from sqlalchemy import select
import app.models
from app.config import settings
from app.database import AsyncSessionLocal,engine
from app.models.broker import Broker
from app.models.user import User
from app.models.organization import Organization,OrganizationMember
from app.models.lead import Lead
from app.models.calendar_models import SchedulingMeeting
from app.modules.auth.service import hash_password
from app.infrastructure.events.event_bus import event_bus
payload=json.load(sys.stdin)
url=urlsplit(settings.DATABASE_URL)
assert url.hostname=='postgres' and url.path=='/wefylabs_v6'
assert settings.APPLICATION_PROFILE=='recovery_preview' and not settings.LIVE_EXTERNAL_ACTIONS_ENABLED
assert not event_bus._handlers and not event_bus._wildcard_handlers
async def seed():
    orgs=[uuid.UUID(value) for value in payload['org_ids']]
    actors=[uuid.UUID(value) for value in payload['actor_ids']]
    leads=[uuid.UUID(value) for value in payload['lead_ids']]
    async with AsyncSessionLocal.begin() as db:
        assert db.bind.dialect.name=='postgresql'
        assert not await db.scalar(select(Organization.id).where(Organization.id.in_(orgs)).limit(1))
        assert not await db.scalar(select(Broker.id).where(Broker.id.in_(actors)).limit(1))
        assert not await db.scalar(select(User.id).where(User.id.in_(actors)).limit(1))
        assert not await db.scalar(select(Lead.id).where(Lead.id.in_(leads)).limit(1))
        if payload['past_visit_ids']:
            assert not await db.scalar(select(SchedulingMeeting.id).where(SchedulingMeeting.id.in_(payload['past_visit_ids'])).limit(1))
        for index,oid in enumerate(orgs):
            db.add(Organization(id=oid,name=payload['org_names'][index],slug='v6-browser-'+oid.hex,
                is_demo=True,plan='pro',country_code=None,currency_code='INR',reporting_currency_code='INR',
                default_timezone='UTC',settings={'v6_fixture_run':payload['run_id'],
                    'synthetic':True,'real_customer_or_source_rights':False,'reporting_unit':'EXPLICIT_TEST_CONFIGURATION'}))
        for index,actor in enumerate(actors):
            db.add(Broker(id=actor,name='Synthetic browser operator '+str(index+1),email=payload['emails'][index],
                password_hash=hash_password(payload['password']),is_demo=True,
                onboarding_status='AUTHENTICATED_NOT_ONBOARDED',subscription_status='trial'))
        await db.flush()
        if payload.get('export_allowance',0):
            from app.models.billing_models import EntitlementGrant
            db.add(EntitlementGrant(organization_id=orgs[0],entitlement_key='exports',
                limit_value=payload['export_allowance'],valid_from=datetime.now(UTC)-timedelta(minutes=1),
                valid_to=datetime.now(UTC)+timedelta(hours=1),source='SYNTHETIC_LOCAL_AUDIT_NOT_BILLING'))
        # Match the canonical email-account Broker/User identity pairing.
        for index,actor in enumerate(actors):
            db.add(User(id=actor,email=payload['emails'][index],name='Synthetic browser operator '+str(index+1),
                organization_id=str(orgs[0] if index==0 else orgs[2]),auth_provider='email',
                password_hash=hash_password(payload['password']),is_active=True,timezone='UTC',locale='en',
                subscription_status='active'))
        db.add_all([OrganizationMember(organization_id=orgs[0],broker_id=actors[0],role='owner'),
                    OrganizationMember(organization_id=orgs[1],broker_id=actors[0],role='agent'),
                    OrganizationMember(organization_id=orgs[2],broker_id=actors[1],role='owner')])
        for index,lid in enumerate(leads):
            db.add(Lead(id=lid,organization_id=orgs[index],broker_id=actors[1] if index==2 else actors[0],
                name=payload['lead_names'][index],phone='+120255501'+str(index+1).zfill(2),
                email='synthetic-contact-'+lid.hex+'@example.com',source='SYNTHETIC_LOCAL_FIXTURE',
                status='pending',pipeline_stage='new',budget_min=None,budget_max=None,budget_currency=None,
                country_code=None,last_message_at=None))
        # Explicit ordering: this model has no ORM lead relationship to order the flush.
        await db.flush()
        for mid in payload['past_visit_ids']:
            db.add(SchedulingMeeting(id=mid,organization_id=str(orgs[0]),broker_id=actors[0],lead_id=leads[0],
                title='Synthetic seeded past visit; not a provider booking',status='CONFIRMED',
                start_utc=datetime.now(UTC)-timedelta(hours=2),end_utc=datetime.now(UTC)-timedelta(hours=1),
                customer_timezone='UTC',broker_timezone='UTC',calendar_sync_status='SIMULATED'))
        await db.flush()
    await engine.dispose()
    assert not event_bus._handlers and not event_bus._wildcard_handlers
    return {'org_ids':payload['org_ids'],'actor_ids':payload['actor_ids'],'lead_ids':payload['lead_ids'],
            'org_names':payload['org_names'],'lead_names':payload['lead_names'],
            'membership_roles':['owner','agent','foreign-owner'],'synthetic_records_retained':True,
            'paired_broker_user_identities':len(actors),'past_visit_ids':payload['past_visit_ids'],
            'past_visit_basis':'EXPLICIT_SYNTHETIC_SEED_NOT_BOOKING_EXECUTION',
            'reporting_currency':'INR','reporting_currency_basis':'EXPLICIT_TEST_CONFIGURATION_NOT_CUSTOMER_LOCATION',
            'outreach_consent_grant_performed':False,'provider_task_execution_verified':False}
try:
    print('JOURNEY_FIXTURE_RESULT='+json.dumps(asyncio.run(seed())))
except Exception as error:
    # Exception text/SQL parameters may contain the private credential payload.
    original=getattr(error,'orig',None)
    cause=getattr(original,'__cause__',None)
    safe={'error_type':type(error).__name__,'original_type':type(original).__name__}
    for name in ['sqlstate','constraint_name','table_name','column_name']:
        value=getattr(cause,name,None) or getattr(original,name,None)
        if isinstance(value,str) and value.replace('_','').isalnum():safe[name]=value[:100]
    print('JOURNEY_FIXTURE_FAILURE='+json.dumps(safe))
    sys.exit(1)
'''


EXPIRED_BEARER = r'''
import json,sys,uuid,jwt
from datetime import datetime,timedelta,timezone
from urllib.parse import urlsplit
from app.config import settings
assert settings.APPLICATION_PROFILE=='recovery_preview' and not settings.LIVE_EXTERNAL_ACTIONS_ENABLED
assert urlsplit(settings.DATABASE_URL).hostname=='postgres'
actor=str(uuid.UUID(json.load(sys.stdin)['actor_id']))
now=datetime.now(timezone.utc)
print(jwt.encode({'sub':actor,'iat':now-timedelta(minutes=2),'exp':now-timedelta(minutes=1),
    'jti':str(uuid.uuid4()),'auth_version':0},settings.SUPABASE_JWT_SECRET,algorithm='HS256'))
'''


def seed_journey_fixture(runtime,on_allocated=None,*,past_visit=False,export_allowance=0):
    if runtime.observed.get('readiness',{}).get('status')!='ready':
        raise RuntimeError('Owned actual API readiness must pass before provisioning fixture')
    current=json.loads(docker('inspect',runtime.name))[0]
    if (current['Config']['Labels'].get('wefylabs.v6.workspace')!=LABEL
            or current['Config']['Labels'].get('wefylabs.v6.run')!=runtime.run_id):
        raise RuntimeError('Fixture target ownership differs')
    payload={'run_id':runtime.run_id,'org_ids':[str(uuid.uuid4()) for _ in range(3)],
             'actor_ids':[str(uuid.uuid4()) for _ in range(2)],'lead_ids':[str(uuid.uuid4()) for _ in range(3)],
             'org_names':['Synthetic owned workspace A','Synthetic agent workspace B','Synthetic foreign workspace C'],
             'lead_names':['Synthetic owned contact A','Synthetic assigned contact B','Synthetic foreign contact C'],
             'password':secrets.token_urlsafe(32)}
    payload['past_visit_ids']=[str(uuid.uuid4())] if past_visit else []
    if type(export_allowance) is not int or not 0<=export_allowance<=3:raise ValueError('Bounded synthetic export allowance required')
    payload['export_allowance']=export_allowance
    payload['emails']=['synthetic-operator-'+actor.replace('-','')+'@example.com' for actor in payload['actor_ids']]
    if on_allocated is not None:
        on_allocated({key:payload[key] for key in ['run_id','org_ids','actor_ids','lead_ids','org_names','lead_names','past_visit_ids']})
    private=runtime.temp/'journey-fixture.local.json'
    private.write_text(json.dumps(payload,indent=2)+'\n',encoding='utf-8')
    process=subprocess.run(['docker','exec','-i',runtime.name,'python','-c',SEED],
        input=json.dumps(payload),env=clean_environment(),capture_output=True,text=True,
        encoding='utf-8',errors='replace',timeout=60)
    markers=[line.split('=',1)[1] for line in process.stdout.splitlines() if line.startswith('JOURNEY_FIXTURE_RESULT=')]
    if process.returncode or len(markers)!=1:
        failures=[line.split('=',1)[1] for line in process.stdout.splitlines() if line.startswith('JOURNEY_FIXTURE_FAILURE=')]
        if len(failures)==1:runtime.observed['fixture_seed_failure']=json.loads(failures[0])
        # Preserve known fixture IDs publicly; never print a command or raw logs.
        raise RuntimeError('Owned synthetic fixture seed failed; inspect its journal before retrying')
    public=json.loads(markers[0]);public['seed_checker_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    public['seed_code_sha256']=hashlib.sha256(SEED.encode('utf-8')).hexdigest()
    if export_allowance:
        # Signature key stays in the owned API. Only an already-expired bearer
        # for this synthetic actor enters the private, deleted-on-cleanup fixture.
        expired=subprocess.run(['docker','exec','-i',runtime.name,'python','-c',EXPIRED_BEARER],
            input=json.dumps({'actor_id':payload['actor_ids'][0]}),env=clean_environment(),
            capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30)
        token=expired.stdout.strip()
        if expired.returncode or len(token.split('.'))!=3 or '\n' in token:
            raise RuntimeError('Could not provision the private expired synthetic session; values suppressed')
        payload['expired_bearer']=token
        private.write_text(json.dumps(payload,indent=2)+'\n',encoding='utf-8')
        public['expired_synthetic_session_provisioned']=True
    return private,public
