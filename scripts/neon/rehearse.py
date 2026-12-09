"""Fresh migration and backup/failure drills on newly allocated owned local databases.

Never accepts a hosted URL, drops a database or downgrades existing data.
The synthetic source, restore database and backup are retained for inspection.
"""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'docs/neon/evidence'
sys.path.insert(0, str(ROOT/'scripts/launch'))
from local_services import LABEL, start
from safe_runtime import clean_environment, install_guard


def utility(container, *args):
    result = subprocess.run(['docker', 'exec', container, *args], capture_output=True,
        text=True, encoding='utf-8', timeout=180)
    if result.returncode:
        raise RuntimeError('Owned local PostgreSQL utility failed: '+args[0])
    return result


async def identity(url, marker):
    import asyncpg
    connection = await asyncpg.connect(url.replace('postgresql+asyncpg://', 'postgresql://'), timeout=10)
    actual = await connection.fetchval("SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()")
    if actual != marker:
        await connection.close()
        raise RuntimeError('Disposable database marker mismatch')
    return connection


async def allocate(runtime, name, marker):
    from urllib.parse import urlsplit, urlunsplit
    import asyncpg
    url = urlsplit(runtime['database_url'])
    if url.hostname != '127.0.0.1' or url.path != '/wefylabs_v6' or not re.fullmatch(r'neon_rehearsal_[0-9a-f]{32}', name):
        raise RuntimeError('Only a newly named local synthetic clone is allowed')
    connection = await asyncpg.connect(urlunsplit(url).replace('postgresql+asyncpg://', 'postgresql://'), timeout=10)
    try:
        await connection.execute(f'CREATE DATABASE "{name}"')
        await connection.execute(f'COMMENT ON DATABASE "{name}" IS \'{marker}\'')
    finally:
        await connection.close()
    return urlunsplit(url._replace(path='/'+name))


async def seed_and_failure_drills(record):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError, TimeoutError as PoolTimeout
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from app.common.config.validated_settings import database_connection_options
    from app.models.organization import Organization, OrganizationMember
    from app.models.broker import Broker
    from app.models.lead import Lead
    url, options = database_connection_options(os.environ['DATABASE_URL'], statement_timeout=20000,
        command_timeout=20, connect_timeout=10)
    engine = create_async_engine(url, connect_args=options, pool_size=1,
        max_overflow=0, pool_timeout=.2, pool_pre_ping=True, hide_parameters=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    org, broker, lead = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    instant = datetime(2026, 12, 7, 3, 4, 5, 123456, tzinfo=timezone.utc)
    try:
        async with factory() as db:
            db.add(Organization(id=org, name='Synthetic migration 日本語 हिंदी العربية', slug='synthetic-'+org.hex))
            db.add(Broker(id=broker, name='Synthetic migration', email=broker.hex+'@example.invalid'))
            await db.flush()
            db.add(OrganizationMember(organization_id=org, broker_id=broker, role='owner'))
            db.add(Lead(id=lead, organization_id=org, broker_id=broker, phone='+12025550123',
                name='Synthetic café 日本語 हिंदी العربية', notes=[{'synthetic': True, 'nullable': None, 'text': 'مرحبا 🏠'}],
                preferred_locations=['東京', 'पुणे'], created_at=instant, budget_min=None))
            await db.commit()
        async with factory() as db:
            value = await db.get(Lead, lead)
            assert value.organization_id == org and value.created_at == instant
            assert value.notes[0]['text'] == 'مرحبا 🏠' and value.budget_min is None
            assert value.preferred_locations == ['東京', 'पुणे']
            assert value.status == 'pending'
        async with engine.connect() as held:
            try:
                async with engine.connect():
                    raise AssertionError('Pool should be exhausted')
            except PoolTimeout:
                record['pool_exhaustion_bounded'] = True
            try:
                await held.execute(text("SELECT set_config('statement_timeout','80',true)"))
                await held.execute(text('SELECT pg_sleep(0.3)'))
                raise AssertionError('Statement timeout did not fire')
            except DBAPIError:
                await held.rollback()
                assert await held.scalar(text('SELECT 1')) == 1
                record['statement_timeout_and_rollback_recovery'] = True
            pid = await held.scalar(text('SELECT pg_backend_pid()'))
        admin = await identity(os.environ['DATABASE_URL'], os.environ['NEON_REHEARSAL_MARKER'])
        try:
            assert await admin.fetchval('SELECT pg_terminate_backend($1)', pid)
        finally:
            await admin.close()
        async with engine.connect() as connection:
            assert await connection.scalar(text('SELECT pg_backend_pid()')) != pid
            record['stale_connection_pre_ping_recovers'] = True
        async with factory() as db:
            try:
                db.add(Organization(name='Synthetic duplicate', slug='synthetic-'+org.hex))
                await db.commit()
                raise AssertionError('Unique constraint did not reject duplicate')
            except DBAPIError:
                await db.rollback()
                assert await db.scalar(text('SELECT count(*) FROM organizations WHERE id=:id'), {'id': org}) == 1
            try:
                db.add(Lead(broker_id=uuid.uuid4(), organization_id=org, phone='+12025550124'))
                await db.commit()
                raise AssertionError('Foreign key did not reject orphan')
            except DBAPIError:
                await db.rollback()
            await db.execute(text('UPDATE leads SET name=:name WHERE id=:id'), {'id': lead, 'name': 'UNCOMMITTED_SYNTHETIC'})
            await db.rollback()
            assert (await db.get(Lead, lead)).name.startswith('Synthetic café')
        record.update(synthetic_unicode_json_null_timestamp_tenant_roundtrip=True,
            unique_and_foreign_key_enforced=True, interrupted_write_rolled_back=True,
            checked_out_after_drill=engine.pool.checkedout())
        # Descriptive localhost microbenchmark, not an API/load/Neon benchmark.
        samples=[]
        for _ in range(100):
            begin=time.perf_counter()
            async with engine.connect() as connection:
                assert await connection.scalar(text('SELECT 1')) == 1
            samples.append((time.perf_counter()-begin)*1000)
        samples.sort()
        record['local_checkout_select_return_ms'] = {'samples':len(samples), 'p50':round(samples[49],3),
            'p95':round(samples[94],3), 'p99':round(samples[98],3), 'errors':0,
            'scope':'localhost sequential pool checkout + SELECT 1 + rollback/return, including pre_ping; no concurrency or Neon comparison'}
    finally:
        await engine.dispose()


async def snapshot(url, marker=None):
    import asyncpg
    from restore_drill import table_fingerprints
    connection = await identity(url, marker) if marker else await asyncpg.connect(url.replace('postgresql+asyncpg://','postgresql://'))
    try:
        tables = await table_fingerprints(connection)
        constraints = [dict(row) for row in await connection.fetch("""SELECT c.conname, c.conrelid::regclass::text AS relation,
            pg_get_constraintdef(c.oid) AS definition FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace
            WHERE n.nspname='public' ORDER BY relation, conname""")]
        sequences = [dict(row) for row in await connection.fetch("SELECT sequencename, start_value, increment_by, last_value FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename")]
        extensions = [dict(row) for row in await connection.fetch('SELECT extname, extversion FROM pg_extension ORDER BY extname')]
        return {'tables':tables,'constraints':constraints,'sequences':sequences,'extensions':extensions,
                'head':await connection.fetchval('SELECT version_num FROM alembic_version')}
    finally:
        await connection.close()


def canonical_constraint(definition):
    """Normalize only PostgreSQL's equivalent varchar[] -> text[] deparse.

    Dump/restore can distribute the array's text cast over its constant elements.
    Keep every predicate, identifier, literal, operator and other cast unchanged.
    """
    def distribute(match):
        inner = re.sub(r"('(?:[^']|'')*'::character varying)", r'(\1)::text', match[1])
        return 'ARRAY['+inner+']'
    return re.sub(r'\(ARRAY\[(.*?)\]\)::text\[\]', distribute, definition)


def child(label):
    install_guard()
    sys.path.insert(0, str(ROOT/'apps/api'))
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    runtime = json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
    record = {'status':'RUNNING','scope':'New owned local PostgreSQL16 clones only; no hosted database or existing database downgrade',
              'source_database':os.environ['NEON_REHEARSAL_NAME']}
    destination = OUT/(label+'-result.json')
    def save(): destination.write_text(json.dumps(record, indent=2, default=str), encoding='utf-8')
    save()
    try:
        async def check_marker():
            connection = await identity(os.environ['DATABASE_URL'],os.environ['NEON_REHEARSAL_MARKER'])
            await connection.close()
        asyncio.run(check_marker())
        config = Config(str(ROOT/'apps/api/alembic.ini'))
        config.set_main_option('script_location', str(ROOT/'apps/api/alembic'))
        graph = ScriptDirectory.from_config(config)
        record['repository_heads'] = graph.get_heads()
        record['migration_count'] = len(list(graph.walk_revisions()))
        started=time.monotonic()
        command.upgrade(config, 'head')
        record['fresh_migration_seconds'] = round(time.monotonic()-started,3)
        record['fresh_migration_to_head'] = True
        from alembic.autogenerate import compare_metadata
        from alembic.migration import MigrationContext
        from app.database import Base
        from sqlalchemy.ext.asyncio import create_async_engine
        import app.models
        async def drift():
            engine=create_async_engine(os.environ['DATABASE_URL'])
            try:
                async with engine.connect() as conn:
                    return await conn.run_sync(lambda sync: compare_metadata(MigrationContext.configure(sync,
                        opts={'compare_type':True,'compare_server_default':True}), Base.metadata))
            finally:await engine.dispose()
        differences=asyncio.run(drift())
        record['schema_comparison']={'count':len(differences), 'kinds':dict(Counter(d[0] if isinstance(d,tuple) else d[0][0] for d in differences))}
        (OUT/(label+'-schema-drift.txt')).write_text('\n'.join(repr(d) for d in differences),encoding='utf-8')
        asyncio.run(seed_and_failure_drills(record))
        expected=asyncio.run(snapshot(os.environ['DATABASE_URL'],os.environ['NEON_REHEARSAL_MARKER']))
        name=os.environ['NEON_REHEARSAL_NAME']; target=name.replace('neon_rehearsal_', 'neon_restored_')
        container=runtime['containers'][0]
        path='/tmp/'+name+'.dump'
        utility(container,'pg_dump','-U','v6_local','-d',name,'-Fc','--file='+path)
        utility(container,'createdb','-U','v6_local',target)
        begin=time.monotonic()
        utility(container,'pg_restore','-U','v6_local','--no-owner','--exit-on-error','-d',target,path)
        record['restore_seconds']=round(time.monotonic()-begin,3)
        restored_url=os.environ['DATABASE_URL'].rsplit('/',1)[0]+'/'+target
        actual=asyncio.run(snapshot(restored_url))
        raw_changed = sum(x != y for x,y in zip(expected['constraints'], actual['constraints']))
        for data in (expected, actual):
            for constraint in data['constraints']:
                constraint['definition'] = canonical_constraint(constraint['definition'])
        assert expected==actual
        backups=ROOT/'backups/neon';backups.mkdir(parents=True,exist_ok=True)
        dump=backups/(name+'.dump')
        subprocess.run(['docker','cp',container+':'+path,str(dump)],check=True,capture_output=True,timeout=60)
        record.update(status='PASS', restored_database=target, table_count=len(actual['tables']),
            migration_head=actual['head'], all_table_row_counts_and_hashes_match=True,
            constraints_sequences_extensions_match=True, sequence_count=len(actual['sequences']),
            normalized_equivalent_array_casts=raw_changed,
            dump_bytes=dump.stat().st_size, dump_sha256=hashlib.sha256(dump.read_bytes()).hexdigest(),
            dump_artifact=str(dump.relative_to(ROOT)), database_bytes=None,
            extensions=actual['extensions'])
        (OUT/(label+'-integrity.json')).write_text(json.dumps(actual,indent=2,default=str),encoding='utf-8')
    except Exception as error:
        record.update(status='FAIL', error_type=type(error).__name__)
        raise
    finally:
        save()


def main():
    from owned_process import run_owned
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label',required=True);parser.add_argument('--child',action='store_true')
    args=parser.parse_args()
    if args.child:
        child(args.label);return 0
    if not args.label.replace('-','').isalnum() or list(OUT.glob(args.label+'*')):
        parser.error('Use a fresh alphanumeric/hyphen label')
    OUT.mkdir(parents=True,exist_ok=True)
    start()
    runtime=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
    name='neon_rehearsal_'+uuid.uuid4().hex
    marker='wefylabs-neon-synthetic:'+LABEL+':'+name
    url=asyncio.run(allocate(runtime,name,marker))
    (OUT/(args.label+'-allocation.json')).write_text(json.dumps({'database':name,'marker':marker}),encoding='utf-8')
    with tempfile.TemporaryDirectory(prefix='wefylabs-neon-rehearse-') as folder:
        empty=Path(folder)/'empty.env';empty.write_text('',encoding='utf-8')
        env=clean_environment()|{'ENV_FILE':str(empty),'DATABASE_URL':url,'DATABASE_DIRECT_URL':url,
            'DATABASE_USE_NULLPOOL':'true','NEON_REHEARSAL_MARKER':marker,'NEON_REHEARSAL_NAME':name}
        with (OUT/(args.label+'.log')).open('w',encoding='utf-8') as log:
            result=run_owned([sys.executable,str(Path(__file__).resolve()),'--child','--label',args.label],
                cwd=folder,env=env,stdout=log,timeout_seconds=900)
    (OUT/(args.label+'-process.json')).write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
    return result['exit_code'] or 0


if __name__=='__main__':raise SystemExit(main())
