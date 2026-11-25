"""One synthetic B01 API engineering rehearsal; no operator/vendor benchmark.

Uses only the existing owned loopback PostgreSQL and explicit synthetic corpus.
No server lifespan, worker, provider, contact, account, payment or deployment.
"""
import argparse
import asyncio
import csv
import hashlib
import io
import json
import os
import platform
import re
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts/launch'))
from evidence_source import source_identity
from safe_runtime import clean_environment,install_guard
from owned_process import run_owned

OUT=ROOT/'docs/launch/evidence'
CORPUS=ROOT/'docs/launch/pilot/benchmark'


def now():return datetime.now(timezone.utc).isoformat()


def csv_text(rows,fields):
    stream=io.StringIO(newline='');writer=csv.DictWriter(stream,fieldnames=fields,lineterminator='\n')
    writer.writeheader();writer.writerows(rows)
    return stream.getvalue()


def inputs():
    metadata=json.loads((CORPUS/'construction-controls-v1.json').read_text(encoding='utf-8'))
    parsed={};hashes={}
    for item in metadata['files']:
        name=item['file']
        if Path(name).name!=name:raise RuntimeError('Unexpected corpus filename')
        raw=(CORPUS/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=item['sha256']:raise RuntimeError('Original corpus hash changed')
        parsed[name]=list(csv.DictReader(io.StringIO(raw.decode('utf-8'))));hashes[name]=item['sha256']
    assert len(parsed['messy-1000-v1.csv'])==1000
    assert len({row['row_id'] for row in parsed['messy-1000-v1.csv']})==1000
    # Independent literal input controls: fictional NANPA555-01xx shapes and
    # example.invalid only. They never authorize a call or message.
    for row in parsed['clean-1000-v1.csv']:
        assert re.fullmatch(r'\+1\d{3}55501\d{2}',row['phone'])
        assert row['email'].endswith('@example.invalid')
    return parsed,hashes


async def child(label):
    install_guard()
    sys.path.insert(0,str(ROOT/'apps/api'))
    import httpx
    import jwt
    import app.models  # noqa: F401 -- canonical model registration
    from app.config import settings
    from app.database import AsyncSessionLocal,engine
    from app.main import app
    from app.models.broker import Broker
    from app.models.organization import Organization,OrganizationMember
    from app.models.lead import Lead
    from app.models.ingestion_models import LeadImportBatch
    from app.models.audit_log import AuditLog
    from app.models.communication_models import ChannelMessage,OutboundQueue
    from app.models.follow_up_models import CommunicationConsent
    from app.models.global_models import ConsentRecord
    from sqlalchemy import select,func,text

    db_url=urlsplit(os.environ['DATABASE_URL'])
    assert db_url.hostname=='127.0.0.1' and db_url.path=='/wefylabs_v6'
    assert settings.ENV=='testing'
    assert not settings.LIVE_EXTERNAL_ACTIONS_ENABLED and not settings.AI_EXTERNAL_GENERATION_ENABLED
    assert not settings.LOCAL_SIMULATION_ENABLED
    source=source_identity();started=time.monotonic();run_id=uuid.uuid4().hex
    org_id,actor_id=uuid.uuid4(),uuid.uuid4()
    result={'run_id':run_id,'task_id':'B01_ENGINEERING_ONLY','started_at_utc':now(),
        'source_before':source,'python':platform.python_version(),'organization_id':str(org_id),
        'input_hashes':{},'operations':[],'checks':[], 'row_reconciliation':[],
        'successful':False,'error_type':None,'real_contacts':0,'provider_requests':0,
        'evidence_type':'One automated ASGI/API/PostgreSQL engineering rehearsal; no operator comparison',
        'clicks_taps':None,'operator_time_seconds':None,'support_minutes':None,
        'software_cost_amount':None,'labor_cost_amount':None,'cost_currency':None,
        'limits':['N=1; no practice/counterbalancing/human usability or competitor trial.',
            'Concurrent full backend run and host resource pressure; timings are diagnostic observations, not product latency.',
            'ASGI requests use actual dependencies/JWT/database commits without network-server/lifespan/worker acceptance.',
            'Synthetic NANPA-shaped corpus does not establish market/locale or lawful customer-source fit.',
            'No import reversal/erasure or full benchmark outcome is established.']}
    destination=OUT/(label+'.json')
    def save():destination.write_text(json.dumps(result,indent=2),encoding='utf-8')
    def check(name,condition):
        result['checks'].append({'name':name,'passed':bool(condition)});save()
        if not condition:raise AssertionError(name)
    async def counts():
        async with AsyncSessionLocal() as db:
            return {'leads':await db.scalar(select(func.count()).select_from(Lead).where(Lead.organization_id==org_id)),
                'batches':await db.scalar(select(func.count()).select_from(LeadImportBatch).where(LeadImportBatch.organization_id==str(org_id))),
                'receipts':await db.scalar(select(func.count()).select_from(AuditLog).where(
                    AuditLog.organization_id==org_id,AuditLog.action=='recovery.permissioned_import'))}
    try:
        data,hashes=inputs();result['input_hashes']=hashes;save()
        async with AsyncSessionLocal() as db:
            result['database_revision']=(await db.execute(text('SELECT version_num FROM alembic_version'))).scalar_one()
            db.add_all([Organization(id=org_id,name='Synthetic B01 engineering '+run_id,slug='v6-b01-'+run_id,
                is_demo=True,default_timezone='UTC',currency_code='USD',reporting_currency_code='USD'),
                Broker(id=actor_id,name='Synthetic B01 owner',email=run_id+'@example.invalid',onboarding_status='ONBOARDED')])
            await db.flush();db.add(OrganizationMember(organization_id=org_id,broker_id=actor_id,role='owner'))
            await db.commit()
        token=jwt.encode({'sub':str(actor_id),'iat':int(time.time()),'exp':int(time.time())+5400,'auth_version':0},
            settings.SUPABASE_JWT_SECRET,algorithm='HS256')
        headers={'Authorization':'Bearer '+token,'X-WefyLabs-Organization-Id':str(org_id)}
        payloads=[]
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,raise_app_exceptions=False),
            base_url='http://v6.local',headers=headers) as client:
            async def post(name,raw,key=None,expected=200):
                body={'raw_csv':raw,'filename':'synthetic-b01.csv','authorized_source':True,
                    'permission_note':'Synthetic local construction corpus generated for this authorized engineering rehearsal; no real customer or outreach rights asserted.',
                    'idempotency_key':str(key or uuid.uuid4())}
                before=await counts();begin=time.monotonic();at=now()
                response=await asyncio.wait_for(client.post('/api/v1/recovery/imports',json=body),timeout=600)
                elapsed=time.monotonic()-begin;after=await counts()
                record={'name':name,'started_at_utc':at,'finished_at_utc':now(),
                    'request_sha256':hashlib.sha256(raw.encode()).hexdigest(),
                    'elapsed_seconds':round(elapsed,6),'status_code':response.status_code,'counts_before':before,'counts_after':after}
                if response.status_code==200:
                    receipt=response.json()
                    record['receipt']={key:value for key,value in receipt.items() if key!='imported_ids'}
                    record['imported_id_count']=len(receipt.get('imported_ids',[]))
                    record['receipt_sha256']=hashlib.sha256(response.content).hexdigest()
                else:receipt=None
                result['operations'].append(record);save()
                check(name+' expected HTTP status',response.status_code==expected)
                if expected!=200:check(name+' has no committed domain/receipt effect',before==after)
                return body,receipt

            whole=(CORPUS/'messy-1000-v1.csv').read_text(encoding='utf-8')
            await post('single1000 request rejected',whole,expected=422)
            check('Initial tenant has no imported contacts', (await counts())=={'leads':0,'batches':0,'receipts':0})
            for number in range(1,5):
                name=f'messy-batch-{number:02}-v1.csv';raw=(CORPUS/name).read_text(encoding='utf-8')
                body,receipt=await post('original batch '+str(number),raw,expected=422 if number==4 else 200)
                if receipt:
                    check('Original valid batch balances source rows '+str(number),receipt['total_rows']==250
                        and receipt['imported_count']+receipt['duplicate_count']==250
                        and receipt['outreach_consent']=='NOT_GRANTED_BY_IMPORT')
                    payloads.append(body)
            check('Invalid final batch leaves all150new/50duplicate/50invalid rows uncommitted',
                (await counts())=={'leads':750,'batches':3,'receipts':3})
            # Quarantine the50 originally missing-phone rows explicitly. Never
            # invent replacement phones, discard them silently or call them imported.
            repair_started=time.monotonic();all_rows=data['messy-1000-v1.csv']
            last=data['messy-batch-04-v1.csv'];accepted=[row for row in last if row['phone']]
            quarantined=[row['row_id'] for row in last if not row['phone']]
            raw=csv_text(accepted,list(last[0]));result['repair']={'policy':'Explicit quarantine of missing-phone source rows',
                'source_rows':250,'resubmitted_rows':len(accepted),'quarantined_row_ids':quarantined,
                'automated_preparation_seconds':round(time.monotonic()-repair_started,6),
                'human_repair_time_seconds':None,'repair_csv_sha256':hashlib.sha256(raw.encode()).hexdigest()};save()
            body,receipt=await post('explicitly repaired final batch',raw)
            payloads.append(body)
            check('Repaired batch has150new and50duplicate rows',receipt['total_rows']==200
                and receipt['imported_count']==150 and receipt['duplicate_count']==50 and receipt['invalid_count']==0)
            before=await counts()
            for index,payload in enumerate(payloads):
                _,receipt=await post('exact replay '+str(index+1),payload['raw_csv'],key=payload['idempotency_key'])
                check('Replay is recorded without new contacts '+str(index+1),receipt['replayed'] is True and await counts()==before)
            await post('changed request under existing key',payloads[0]['raw_csv']+'\n',key=payloads[0]['idempotency_key'],expected=409)
            _,receipt=await post('new key for same first batch',payloads[0]['raw_csv'])
            check('Same contacts under fresh key reconcile as duplicates',receipt['imported_count']==0 and receipt['duplicate_count']==250)

        async with AsyncSessionLocal() as db:
            leads=list((await db.scalars(select(Lead).where(Lead.organization_id==org_id))).all())
            by_phone={lead.phone:lead for lead in leads}
            expected={row['phone']:row for row in data['clean-1000-v1.csv'][:900]}
            check('Exactly900 distinct owned contacts match the construction phone set',len(leads)==900
                and len(by_phone)==900 and set(by_phone)==set(expected))
            mismatch=[];seen=set()
            for row in all_rows:
                if not row['phone']:
                    result['row_reconciliation'].append({'row_id':row['row_id'],'outcome':'QUARANTINED_MISSING_PHONE'});continue
                digits=''.join(character for character in row['phone'] if character.isdigit())
                phone='+'+digits;lead=by_phone.get(phone)
                kind='DUPLICATE_EXISTING' if phone in seen else 'IMPORTED_DISTINCT';seen.add(phone)
                result['row_reconciliation'].append({'row_id':row['row_id'],'outcome':kind,'lead_id':str(lead.id) if lead else None})
                if kind=='DUPLICATE_EXISTING':continue
                expected_name="'=1+1" if row['name']=='=1+1' else row['name']
                if lead is None or (lead.name,lead.email,lead.budget_currency,lead.budget_max,lead.property_type,lead.preferred_locations)!=(
                    expected_name,row['email'],row['currency'] or None,int(row['budget_max']),row['property_type'],row['locations'].split(';')):
                    mismatch.append(row['row_id'])
            result['field_mismatch_row_ids']=mismatch
            check('Recorded name email currency budget type and locations match the independent corpus oracle',not mismatch)
            check('Literal formula sentinels are stored inert',sum(lead.name=="'=1+1" for lead in leads)==20)
            result['untrusted_consent_true_source_rows']=sum(row['consent']=='true' for row in all_rows)
            grants={}
            for model in [CommunicationConsent,ConsentRecord]:
                organization=str(org_id) if model is CommunicationConsent else org_id
                grants[model.__name__]=await db.scalar(select(func.count()).select_from(model).where(
                    model.organization_id==organization,func.upper(model.status).in_(['GRANTED','OPTED_IN'])))
            result['recorded_consent_grants']=grants
            check('Untrusted consent cells create zero recorded outreach grants',all(count==0 for count in grants.values()))
            transport={}
            for model in [ChannelMessage,OutboundQueue]:
                transport[model.__name__]=await db.scalar(select(func.count()).select_from(model).where(model.organization_id==str(org_id)))
            result['transport_rows']=transport
            check('No communication or outbound queue rows are created',all(count==0 for count in transport.values()))
        result['final_counts']=await counts()
        result['source_row_outcomes']={name:sum(row['outcome']==name for row in result['row_reconciliation'])
            for name in ['IMPORTED_DISTINCT','DUPLICATE_EXISTING','QUARANTINED_MISSING_PHONE']}
        check('Every source row reconciles once',len(result['row_reconciliation'])==1000
            and result['source_row_outcomes']=={'IMPORTED_DISTINCT':900,'DUPLICATE_EXISTING':50,'QUARANTINED_MISSING_PHONE':50})
        result['successful']=True
    except Exception as exc:
        result['error_type']=type(exc).__name__
    finally:
        result['finished_at_utc']=now();result['total_diagnostic_seconds']=round(time.monotonic()-started,6)
        result['source_after']=source_identity();save();await engine.dispose()
    print(json.dumps({'successful':result['successful'],'checks':len(result['checks']),
        'error_type':result['error_type'],'final_counts':result.get('final_counts'),'evidence':str(destination)}),flush=True)
    return 0 if result['successful'] else 1


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--child',action='store_true')
    parser.add_argument('--label',required=True);args=parser.parse_args()
    if not args.label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    OUT.mkdir(parents=True,exist_ok=True)
    if args.child:return asyncio.run(child(args.label))
    if any((OUT/(args.label+suffix)).exists() for suffix in ['.json','-invocation.json','.log']):parser.error('Use a fresh label')
    from local_services import start
    start()
    runtime=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-import-') as temp:
        empty=Path(temp)/'empty.env';empty.write_text('',encoding='utf-8')
        env=dict(clean_environment(),ENV_FILE=str(empty),DATABASE_URL=runtime['database_url'],
            REDIS_URL=runtime['redis_url'],DATABASE_USE_NULLPOOL='true',LOCAL_SIMULATION_ENABLED='false',
            LIVE_EXTERNAL_ACTIONS_ENABLED='false',AI_EXTERNAL_GENERATION_ENABLED='false')
        evidence={'started_at_utc':now(),'source':source_identity(),'status':'RUNNING',
            'harness_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
        invocation=OUT/(args.label+'-invocation.json');invocation.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
        with (OUT/(args.label+'.log')).open('w',encoding='utf-8') as log:
            completed=run_owned([sys.executable,str(Path(__file__).resolve()),'--child','--label',args.label],
                cwd=temp,env=env,stdout=log,timeout_seconds=5400)
        evidence.update(completed,finished_at_utc=now(),status='COMPLETED' if completed['exit_code']==0 else 'INCOMPLETE_OR_FAILED')
        invocation.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
        print(json.dumps({'successful':completed['exit_code']==0,'status':evidence['status'],
            'owned_process_cleanup_verified':completed['owned_process_cleanup_verified'],'invocation':str(invocation)},indent=2))
        return 0 if completed['exit_code']==0 else 1


if __name__=='__main__':raise SystemExit(main())
