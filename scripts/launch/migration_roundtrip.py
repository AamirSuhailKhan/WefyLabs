"""Fresh/empty migration roundtrip and populated refusal on a new marked clone."""
import argparse
import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit

from evidence_source import source_identity
from local_services import LABEL,start
from safe_runtime import clean_environment,install_guard

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'docs/launch/evidence'
CASES={'quota':('0061_quota_reservations','0060_visit_response_evidence','quota-reservation-migration'),
       'cost-evidence':('0062_unknown_cost_evidence','0061_quota_reservations','cost-evidence-migration')}


async def snapshot():
    import asyncpg
    from restore_drill import table_fingerprints
    connection=await asyncpg.connect(os.environ['DATABASE_URL'].replace('postgresql+asyncpg://','postgresql://'))
    try:
        marker=await connection.fetchval("SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()")
        if marker!=os.environ['V6_MIGRATION_DB_TAG']:raise RuntimeError('Migration clone ownership marker does not match.')
        tables=await table_fingerprints(connection)
        revision=await connection.fetchval('SELECT version_num FROM alembic_version') if 'alembic_version' in tables else None
        return tables,revision
    finally:await connection.close()


async def populate_guard():
    from sqlalchemy.ext.asyncio import async_sessionmaker,create_async_engine
    from sqlalchemy.pool import NullPool
    from app.models.organization import Organization
    from app.models.billing_models import EntitlementGrant
    from app.modules.billing.services.entitlement_service import EntitlementService
    engine=create_async_engine(os.environ['DATABASE_URL'],poolclass=NullPool)
    try:
        async with async_sessionmaker(engine,expire_on_commit=False)() as db:
            organization=Organization(id=uuid.uuid4(),name='Synthetic migration guard',slug='quota-guard-'+uuid.uuid4().hex)
            db.add(organization);await db.flush()
            db.add(EntitlementGrant(organization_id=organization.id,entitlement_key='synthetic_migration_units',
                limit_value=1,valid_from=datetime.now(timezone.utc)-timedelta(minutes=1),
                valid_to=datetime.now(timezone.utc)+timedelta(hours=1),source='SYNTHETIC_MIGRATION_TEST'))
            await db.commit()
            await EntitlementService(db).reserve_entitlement(organization.id,'synthetic_migration_units',1,
                action_reference='synthetic-migration-guard',request_fingerprint=hashlib.sha256(b'No external handoff').hexdigest())
    finally:await engine.dispose()


async def seed_legacy_costs():
    import asyncpg
    connection=await asyncpg.connect(os.environ['DATABASE_URL'].replace('postgresql+asyncpg://','postgresql://'))
    try:
        org=uuid.uuid4()
        # Raw legacy columns deliberately bypass the new ORM defaults. Preserve
        # both a historical zero and a non-finite legacy number without recoding.
        await connection.execute("""INSERT INTO ai_request_records
            (id,organization_id,feature,task_type,model,provider,input_tokens,output_tokens,latency_ms,cost,
             status,retrieval_count,tool_count,human_override)
            VALUES ($1,$2,'synthetic_migration','completion','synthetic','UNKNOWN',0,0,0,0,'FAILED',0,0,false)""",
            uuid.uuid4(),org)
        await connection.execute("""INSERT INTO cost_events
            (id,organization_id,service,vendor,unit,quantity,unit_cost,total_cost,currency,occurred_at,metadata_payload)
            VALUES ($1,$2,'SYNTHETIC','UNKNOWN','TOKENS',0,0,'NaN','USD',now(),'{}'::jsonb)""",uuid.uuid4(),org)
    finally:await connection.close()


async def verify_cost_evidence():
    import asyncpg
    connection=await asyncpg.connect(os.environ['DATABASE_URL'].replace('postgresql+asyncpg://','postgresql://'))
    try:
        row=await connection.fetchrow('SELECT cost,input_tokens,cost_status,usage_status FROM ai_request_records')
        cost=await connection.fetchrow('SELECT total_cost::text,cost_status FROM cost_events')
        if tuple(row)!=(0.0,0,'LEGACY_UNVERIFIED','LEGACY_UNVERIFIED') or tuple(cost)!=('NaN','LEGACY_UNVERIFIED'):
            raise RuntimeError('Historical cost values or provenance changed unexpectedly.')
        await connection.execute("""INSERT INTO ai_request_records
            (id,organization_id,feature,task_type,model,provider,status,retrieval_count,tool_count,human_override)
            VALUES ($1,$2,'synthetic_unknown','completion','synthetic','UNKNOWN','FAILED',0,0,false)""",
            uuid.uuid4(),uuid.uuid4())
        row=await connection.fetchrow("SELECT cost,input_tokens,cost_status,usage_status FROM ai_request_records WHERE feature='synthetic_unknown'")
        if tuple(row)!=(None,None,'UNKNOWN','UNKNOWN'):
            raise RuntimeError('New unobserved values did not remain null and UNKNOWN.')
    finally:await connection.close()


def child(database_name,case,label=None):
    install_guard();sys.path.insert(0,str(ROOT/'apps/api'))
    runtime=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
    original=urlsplit(runtime['database_url']);target=urlsplit(os.environ['DATABASE_URL'])
    if (re.fullmatch('v6_quota_roundtrip_[0-9a-f]{32}',database_name or '') is None
            or target.path!='/'+database_name or target._replace(path=original.path)!=original
            or target.hostname!='127.0.0.1' or original.path!='/wefylabs_v6'):
        raise RuntimeError('Only a new owned local migration clone is accepted.')
    if os.environ.get('V6_MIGRATION_DB_TAG')!='wefylabs-v6-migration:'+LABEL+':'+database_name:
        raise RuntimeError('Clone ownership tag is unavailable.')
    asyncio.run(snapshot())  # Verify marker before running any migration.
    from alembic import command
    from alembic.config import Config
    config=Config(str(ROOT/'apps/api/alembic.ini'))
    config.set_main_option('script_location',str(ROOT/'apps/api/alembic'))
    identity=source_identity()
    expected,prior,filename=CASES[case]
    filename=label or filename
    command.upgrade(config,expected)
    fresh,head=asyncio.run(snapshot())
    if head!=expected or 'entitlement_reservations' not in fresh:
        raise RuntimeError('Fresh migration did not reach the expected head.')
    command.downgrade(config,prior)
    previous,prior_head=asyncio.run(snapshot())
    if prior_head!=prior or (case=='quota' and 'entitlement_reservations' in previous):
        raise RuntimeError('Empty migration did not downgrade correctly.')
    if case=='cost-evidence':
        command.upgrade(config,expected)
        empty_reupgraded,empty_head=asyncio.run(snapshot())
        if empty_head!=expected or len(empty_reupgraded)!=len(fresh):
            raise RuntimeError('Empty cost migration did not re-upgrade correctly.')
        command.downgrade(config,prior)
        asyncio.run(seed_legacy_costs())
    command.upgrade(config,expected)
    reupgraded,head=asyncio.run(snapshot())
    if len(reupgraded)!=len(fresh) or head!=expected:
        raise RuntimeError('Migration did not re-upgrade correctly.')
    if case=='quota':asyncio.run(populate_guard())
    else:asyncio.run(verify_cost_evidence())
    before,head=asyncio.run(snapshot())
    refused=False
    try:command.downgrade(config,prior)
    except RuntimeError as error:
        if not any(message in str(error) for message in ('Destructive downgrade refused.','Cannot downgrade populated cost/usage evidence')):raise
        refused=True
    after,after_head=asyncio.run(snapshot())
    if not refused or before!=after or head!=after_head:
        raise RuntimeError('Populated downgrade failed to preserve all clone data and head.')
    record={**identity,'successful':True,'scope':'New marked local clone only; primary database never downgraded',
        'clone_database':database_name,'fresh_table_count':len(fresh),'prior_table_count':len(previous),
        'migration_head':after_head,'empty_roundtrip_verified':True,'populated_downgrade_refused':True,
        'legacy_values_preserved_with_unverified_provenance':case=='cost-evidence',
        'new_unknown_values_remain_null':case=='cost-evidence',
        'all_clone_table_counts_contents_and_head_preserved':True,
        'limits':['No production migration, populated application downgrade or offsite recovery proof.',
                  'Clone retained for inspection; schema/model parity is a separate reviewed gate, not measured by this probe.']}
    (OUT/(filename+'.json')).write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(record,indent=2))


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--child',action='store_true');parser.add_argument('--database-name')
    parser.add_argument('--case',choices=CASES,default='quota')
    parser.add_argument('--label',help='Fresh evidence label; previous artifacts are never overwritten')
    args=parser.parse_args()
    if args.label and not args.label.replace('-','').replace('_','').isalnum():parser.error('Invalid evidence label')
    if args.child:child(args.database_name,args.case,args.label);return
    if args.database_name:parser.error('Parent always creates a new database; existing targets are refused.')
    filename=args.label or CASES[args.case][2]
    if any((OUT/(filename+suffix)).exists() for suffix in ('.json','.log')):
        parser.error('Use a fresh --label; retain previous evidence')
    start();runtime=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
    source=urlsplit(runtime['database_url'])
    if source.hostname!='127.0.0.1' or source.path!='/wefylabs_v6':raise RuntimeError('Refuse unknown source runtime.')
    database_name='v6_quota_roundtrip_'+uuid.uuid4().hex
    tag='wefylabs-v6-migration:'+LABEL+':'+database_name
    def docker(*args):
        result=subprocess.run(['docker','exec',runtime['containers'][0],*args],capture_output=True,timeout=60,check=False)
        if result.returncode:raise RuntimeError('Could not prepare a new marked migration clone.')
    docker('createdb','-U',source.username,database_name)
    docker('psql','-U',source.username,'-d','postgres','-v','ON_ERROR_STOP=1','-c',
        "COMMENT ON DATABASE "+database_name+" IS '"+tag+"'")
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-quota-migration-') as temp:
        empty=Path(temp)/'empty.env';empty.write_text('',encoding='utf-8')
        env=dict(clean_environment(),ENV_FILE=str(empty),DATABASE_URL=urlunsplit(source._replace(path='/'+database_name)),
            REDIS_URL=runtime['redis_url'],DATABASE_USE_NULLPOOL='true',V6_MIGRATION_DB_TAG=tag)
        command=[sys.executable,str(Path(__file__).resolve()),'--child','--database-name',database_name,'--case',args.case]
        if args.label:command+=['--label',args.label]
        with (OUT/(filename+'.log')).open('w',encoding='utf-8') as log:
            result=subprocess.run(command,
                cwd=ROOT/'apps/api',env=env,stdout=log,stderr=subprocess.STDOUT,timeout=600,check=False)
        if result.returncode:print('Migration probe failed; inspect its ignored local log.')
        else:print((OUT/(filename+'.json')).read_text(encoding='utf-8'))
        raise SystemExit(result.returncode)


if __name__=='__main__':main()
