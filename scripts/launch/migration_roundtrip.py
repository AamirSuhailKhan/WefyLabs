"""Fresh/empty quota migration roundtrip and populated downgrade refusal on a new owned clone."""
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


def child(database_name):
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
    command.upgrade(config,'head')
    fresh,head=asyncio.run(snapshot())
    if head!='0061_quota_reservations' or 'entitlement_reservations' not in fresh:
        raise RuntimeError('Fresh quota migration did not reach the expected head.')
    command.downgrade(config,'0060_visit_response_evidence')
    previous,prior_head=asyncio.run(snapshot())
    if 'entitlement_reservations' in previous or prior_head!='0060_visit_response_evidence':
        raise RuntimeError('Empty quota migration did not downgrade correctly.')
    command.upgrade(config,'head')
    reupgraded,head=asyncio.run(snapshot())
    if len(reupgraded)!=len(fresh) or head!='0061_quota_reservations':
        raise RuntimeError('Empty quota migration did not re-upgrade correctly.')
    asyncio.run(populate_guard())
    before,head=asyncio.run(snapshot())
    refused=False
    try:command.downgrade(config,'0060_visit_response_evidence')
    except RuntimeError as error:
        if 'Destructive downgrade refused.' not in str(error):raise
        refused=True
    after,after_head=asyncio.run(snapshot())
    if not refused or before!=after or head!=after_head:
        raise RuntimeError('Populated downgrade failed to preserve all clone data and head.')
    record={**identity,'successful':True,'scope':'New marked local clone only; primary database never downgraded',
        'clone_database':database_name,'fresh_table_count':len(fresh),'prior_table_count':len(previous),
        'migration_head':after_head,'empty_roundtrip_verified':True,'populated_downgrade_refused':True,
        'all_clone_table_counts_contents_and_head_preserved':True,
        'limits':['No production migration, populated application downgrade or offsite recovery proof.',
                  'Clone retained for inspection; the existing493schema differences are a separate open gate.']}
    (OUT/'quota-reservation-migration.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(record,indent=2))


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--child',action='store_true');parser.add_argument('--database-name');args=parser.parse_args()
    if args.child:child(args.database_name);return
    if args.database_name:parser.error('Parent always creates a new database; existing targets are refused.')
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
        with (OUT/'quota-reservation-migration.log').open('w',encoding='utf-8') as log:
            result=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--child','--database-name',database_name],
                cwd=ROOT/'apps/api',env=env,stdout=log,stderr=subprocess.STDOUT,timeout=600,check=False)
        if result.returncode:print('Migration probe failed; inspect its ignored local log.')
        else:print((OUT/'quota-reservation-migration.json').read_text(encoding='utf-8'))
        raise SystemExit(result.returncode)


if __name__=='__main__':main()
