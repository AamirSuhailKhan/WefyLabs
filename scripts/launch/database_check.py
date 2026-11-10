"""Fresh migration/parity probe against only the labelled disposable V6 database."""
import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from local_services import start
from safe_runtime import clean_environment, install_guard
from evidence_source import source_identity

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'docs/launch/evidence'


async def inspect_database():
    import app.models  # noqa: F401 -- registers canonical metadata
    from app.database import Base
    from sqlalchemy import inspect, text
    from sqlalchemy.ext.asyncio import create_async_engine
    engine=create_async_engine(os.environ['DATABASE_URL'])
    async with engine.connect() as conn:
        tables=await conn.run_sync(lambda c:set(inspect(c).get_table_names()))
        missing=sorted(set(Base.metadata.tables)-tables)
        head=(await conn.execute(text('select version_num from alembic_version'))).scalars().all()
        def compare(c):
            from alembic.autogenerate import compare_metadata
            from alembic.migration import MigrationContext
            return compare_metadata(MigrationContext.configure(c,opts={'compare_type':True,'compare_server_default':False}),Base.metadata)
        differences=await conn.run_sync(compare)
    await engine.dispose()
    result={**source_identity(),'migration_heads':head,'model_tables':len(Base.metadata.tables),'database_tables':len(tables),
            'missing_model_tables':missing,'schema_differences_count':len(differences),
            'schema_differences':[repr(d) for d in differences],
            'scope':'Real local PostgreSQL table/type/nullable/index/FK comparison; server-default comparison not included'}
    (OUT/'postgres-schema.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))
    if missing:
        raise RuntimeError('Missing model tables after migration')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--child',action='store_true')
    parser.add_argument('--roundtrip-evidence-migration', action='store_true')
    parser.add_argument('--roundtrip-visit-evidence', action='store_true')
    args=parser.parse_args();OUT.mkdir(parents=True,exist_ok=True)
    if args.child:
        install_guard();sys.path.insert(0,str(ROOT/'apps/api'))
        from alembic import command
        from alembic.config import Config
        config=Config(str(ROOT/'apps/api/alembic.ini'))
        config.set_main_option('script_location',str(ROOT/'apps/api/alembic'))
        command.heads(config)
        command.upgrade(config,'head')
        if args.roundtrip_visit_evidence:
            command.downgrade(config,'0059_unknown_rec_evidence')
            command.upgrade(config,'head')
            print('Empty local0060 ->0059 ->0060 visit-evidence roundtrip completed; guards refuse evidence loss')
        if args.roundtrip_evidence_migration:
            command.downgrade(config, '0058_explicit_schema_defaults')
            command.upgrade(config, 'head')
            print('Local 0059 -> 0058 -> 0059 schema roundtrip completed without evidence backfill')
        asyncio.run(inspect_database())
        return
    start()  # validates existing container ownership before use
    runtime=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
    if urlsplit(runtime['database_url']).hostname!='127.0.0.1' or urlsplit(runtime['database_url']).path!='/wefylabs_v6':
        raise RuntimeError('Refuse non-local or unrecognized database')
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-db-check-') as temp:
        empty=Path(temp)/'empty.env';empty.write_text('',encoding='utf-8')
        env=dict(clean_environment(),ENV_FILE=str(empty),DATABASE_URL=runtime['database_url'],
                 REDIS_URL=runtime['redis_url'],DATABASE_USE_NULLPOOL='true')
        command=[sys.executable,str(Path(__file__).resolve()),'--child']
        if args.roundtrip_evidence_migration:
            command.append('--roundtrip-evidence-migration')
        if args.roundtrip_visit_evidence:
            command.append('--roundtrip-visit-evidence')
        result=subprocess.run(command,cwd=ROOT/'apps/api',env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=300,check=False)
        log=result.stdout+result.stderr
        filename = 'postgres-visit-roundtrip.log' if args.roundtrip_visit_evidence else 'postgres-migrate-roundtrip.log' if args.roundtrip_evidence_migration else 'postgres-migrate.log'
        (OUT/filename).write_text(log,encoding='utf-8')
        if result.returncode:
            print('Owned migration/parity probe failed; inspect its ignored local log.')
        else:
            record=json.loads((OUT/'postgres-schema.json').read_text(encoding='utf-8'))
            print(json.dumps({key:record[key] for key in ('migration_heads','model_tables','database_tables',
                'missing_model_tables','schema_differences_count','scope')},indent=2))
        raise SystemExit(result.returncode)


if __name__=='__main__':
    main()
