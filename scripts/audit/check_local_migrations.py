"""Migrate a newly allocated, marked local clone; never downgrade the lab DB."""
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlsplit, urlunsplit
import uuid

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'docs/audit/local-20261207'
sys.path.insert(0,str(ROOT/'scripts/launch'))
from local_services import start, LABEL
from safe_runtime import install_guard


async def allocate(runtime, name, marker):
    import asyncpg
    url=urlsplit(runtime['database_url'].replace('postgresql+asyncpg://','postgresql://'))
    if url.hostname!='127.0.0.1' or url.path!='/wefylabs_v6' or not re.fullmatch('v6_audit_[0-9a-f]{32}',name):
        raise RuntimeError('Only a new marked local test clone is accepted')
    connection=await asyncpg.connect(urlunsplit(url))
    try:
        await connection.execute('CREATE DATABASE "'+name+'"')
        await connection.execute('COMMENT ON DATABASE "'+name+'" IS \''+marker+'\'')
    finally:await connection.close()


async def snapshot(marker):
    import asyncpg
    from restore_drill import table_fingerprints
    url=urlsplit(os.environ['DATABASE_URL'].replace('postgresql+asyncpg://','postgresql://'))
    if url.hostname!='127.0.0.1' or not re.fullmatch('/v6_audit_[0-9a-f]{32}',url.path):
        raise RuntimeError('Refuse non-disposable database')
    connection=await asyncpg.connect(urlunsplit(url))
    try:
        actual=await connection.fetchval("SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()")
        if actual!=marker:raise RuntimeError('Database ownership marker differs')
        tables=await table_fingerprints(connection)
        head=await connection.fetchval('SELECT version_num FROM alembic_version') if 'alembic_version' in tables else None
        return tables,head
    finally:await connection.close()


async def schema_drift():
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from app.database import Base
    import app.models
    from sqlalchemy.ext.asyncio import create_async_engine
    engine=create_async_engine(os.environ['DATABASE_URL'])
    try:
        async with engine.connect() as connection:
            def compare(sync):
                return compare_metadata(MigrationContext.configure(sync,opts={'compare_type':True,'compare_server_default':True}),Base.metadata)
            differences=await connection.run_sync(compare)
            return {'count':len(differences),'differences':[repr(d) for d in differences]}
    finally:await engine.dispose()


def main():
    if (OUT/'database-migrations.json').exists():raise SystemExit('Existing migration result retained; use a new audit directory')
    start()
    runtime=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
    name='v6_audit_'+uuid.uuid4().hex;marker='wefylabs-local-audit:'+LABEL+':'+name
    asyncio.run(allocate(runtime,name,marker))
    record={'started':datetime.now(timezone.utc).isoformat(),'database':name,'host':'127.0.0.1',
            'marker':marker,'scope':'New disposable synthetic clone only; retained for inspection; no primary DB downgrade',
            'successful':False}
    (OUT/'migration-allocation.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
    with tempfile.TemporaryDirectory(prefix='wefylabs-audit-migrate-') as folder:
        empty=Path(folder)/'empty.env';empty.write_text('',encoding='utf-8')
        os.environ.update(ENV_FILE=str(empty),DATABASE_URL=urlunsplit(urlsplit(runtime['database_url'])._replace(path='/'+name)),
                          DATABASE_USE_NULLPOOL='true',REDIS_URL=runtime['redis_url'])
        install_guard();sys.path.insert(0,str(ROOT/'apps/api'))
        from alembic import command
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        config=Config(str(ROOT/'apps/api/alembic.ini'));config.set_main_option('script_location',str(ROOT/'apps/api/alembic'))
        head=ScriptDirectory.from_config(config).get_current_head()
        asyncio.run(snapshot(marker)) # Require ownership before every migration group.
        command.upgrade(config,'head')
        fresh,actual=asyncio.run(snapshot(marker));assert actual==head
        record.update(migrate_from_zero=True,head=head,table_count=len(fresh))
        command.downgrade(config,'0061_quota_reservations')
        command.upgrade(config,'head')
        again,actual=asyncio.run(snapshot(marker));assert actual==head and len(again)==len(fresh)
        record['empty_latest_roundtrip']=True
        command.downgrade(config,'0061_quota_reservations')
        from migration_roundtrip import seed_legacy_costs,verify_cost_evidence
        asyncio.run(seed_legacy_costs())
        command.upgrade(config,'head');asyncio.run(verify_cost_evidence())
        before,before_head=asyncio.run(snapshot(marker));refused=False
        try:command.downgrade(config,'0061_quota_reservations')
        except RuntimeError as error:
            if 'Cannot downgrade populated cost/usage evidence' not in str(error):raise
            refused=True
        after,after_head=asyncio.run(snapshot(marker))
        assert refused and before==after and before_head==after_head
        record.update(populated_downgrade_refused=True,all_clone_contents_and_head_preserved=True,
                      legacy_cost_provenance_preserved=True,new_unknown_cost_null=True,
                      schema_drift=asyncio.run(schema_drift()),successful=True)
        (OUT/'database-migrations.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({k:v for k,v in record.items() if k!='schema_drift'}|{'schema_drift_count':record['schema_drift']['count']}))


if __name__=='__main__':main()
