"""Consistent synthetic PostgreSQL dump, separate restore and rollback drill.

Only the labelled V6 loopback database is accepted. Never drops/replaces the
source database. The restore target and dump are retained for inspection.
"""
import argparse
import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit

from safe_runtime import clean_environment,install_guard
from evidence_source import source_identity
from local_services import start

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'docs/launch/evidence'


def docker(container,*args):
    result=subprocess.run(['docker','exec',container,*args],capture_output=True,text=True,
        encoding='utf-8',errors='replace',timeout=180,check=False)
    if result.returncode:
        raise RuntimeError('Local database utility failed: '+args[0]+'; '+result.stderr[:400])
    return result


async def table_fingerprints(connection):
    tables=await connection.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
    result={}
    for row in tables:
        name=row['tablename']
        if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',name):
            raise RuntimeError('Unexpected relation identifier in the disposable database.')
        values=await connection.fetchrow(f'SELECT count(*) AS n,md5(coalesce(string_agg(row_to_json(t)::text,chr(10) '
            f'ORDER BY row_to_json(t)::text),\'\')) AS h FROM public."{name}" t')
        result[name]={'rows':values['n'],'content_md5':values['h']}
    return result


async def drill(runtime):
    import asyncpg
    started=time.monotonic()
    source=urlsplit(runtime['database_url'].replace('postgresql+asyncpg://','postgresql://'))
    if source.hostname!='127.0.0.1' or source.path!='/wefylabs_v6':
        raise RuntimeError('Only the owned synthetic loopback source is accepted.')
    container=runtime['containers'][0]
    target='v6_restore_'+uuid.uuid4().hex
    dump_path='/tmp/'+target+'.dump'
    connection=await asyncpg.connect(urlunsplit(source))
    try:
        async with connection.transaction(isolation='repeatable_read',readonly=True):
            snapshot=await connection.fetchval('SELECT pg_export_snapshot()')
            expected=await table_fingerprints(connection)
            dump_start=time.monotonic()
            result=docker(container,'pg_dump','-U',source.username,'-d','wefylabs_v6','-Fc',
                '--snapshot='+snapshot,'--file='+dump_path)
            dump_duration=round(time.monotonic()-dump_start,3)
            warnings=result.stderr.strip()
    finally:
        await connection.close()
    # CREATE DATABASE is deliberate and isolated; no DROP/--clean/overwrite.
    docker(container,'createdb','-U',source.username,target)
    restore_start=time.monotonic()
    docker(container,'pg_restore','-U',source.username,'--no-owner','--exit-on-error','-d',target,dump_path)
    restore_duration=round(time.monotonic()-restore_start,3)
    restored_url=urlunsplit(source._replace(path='/'+target))
    restored=await asyncpg.connect(restored_url)
    try:
        actual=await table_fingerprints(restored)
        differences=[name for name in sorted(set(expected)|set(actual)) if expected.get(name)!=actual.get(name)]
        if differences:
            raise RuntimeError('Restored table fingerprints differ: '+','.join(differences[:20]))
        revision=await restored.fetchval('SELECT version_num FROM alembic_version')
        lead_id=await restored.fetchval('SELECT id FROM leads LIMIT 1')
        if not lead_id:
            raise RuntimeError('Rollback drill requires actual synthetic lead data in the restored clone.')
        transaction=restored.transaction();await transaction.start()
        await restored.execute('UPDATE leads SET name=$1 WHERE id=$2','SYNTHETIC_ROLLBACK_PROBE',lead_id)
        await transaction.rollback()
        rolled_back=await table_fingerprints(restored)
        if rolled_back!=actual:
            raise RuntimeError('Rollback changed restored data.')
    finally:
        await restored.close()
    backups=ROOT/'backups/v6';backups.mkdir(parents=True,exist_ok=True)
    host_dump=backups/(target+'.dump')
    copied=subprocess.run(['docker','cp',container+':'+dump_path,str(host_dump)],capture_output=True,timeout=90,check=False)
    if copied.returncode:raise RuntimeError('Could not retain the synthetic dump artifact.')
    digest=hashlib.file_digest(host_dump.open('rb'),'sha256').hexdigest()
    result={**source_identity(),'successful':True,'source':'Owned synthetic V6 loopback PostgreSQL16',
        'restored_database':target,'migration_head':revision,'table_count':len(actual),
        'table_fingerprints':actual,'all_table_counts_and_contents_match':True,'rollback_preserved_all_tables':True,
        'dump_sha256':digest,'dump_bytes':host_dump.stat().st_size,'dump_artifact':str(host_dump.relative_to(ROOT)),
        'dump_seconds':dump_duration,'restore_seconds':restore_duration,'total_seconds':round(time.monotonic()-started,3),
        'dump_warnings':warnings,'snapshot':'pg_export_snapshot shared with pg_dump --snapshot',
        'scope':'Logical custom-format backup, separate local database restore, all public table row counts/content hashes and clone transaction rollback',
        'limits':['Same local Docker engine; no remote/offsite disaster or production recovery proof.',
            'Cluster roles/tablespaces, external blobs, provider data and Redis recovery not included.',
            'No populated evidence migration downgrade or live deployment rollback claimed.'],
        'sources':['https://www.postgresql.org/docs/16/app-pgdump.html',
            'https://www.postgresql.org/docs/16/functions-admin.html#FUNCTIONS-SNAPSHOT-SYNCHRONIZATION']}
    (OUT/'restore-drill.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({key:result[key] for key in ['successful','restored_database','migration_head','table_count',
        'all_table_counts_and_contents_match','rollback_preserved_all_tables','dump_bytes','dump_seconds','restore_seconds','total_seconds']},indent=2))


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--child',action='store_true');args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    if args.child:
        install_guard();runtime=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
        asyncio.run(drill(runtime));return
    start()
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-restore-') as temp:
        empty=Path(temp)/'empty.env';empty.write_text('',encoding='utf-8')
        result=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--child'],cwd=temp,
            env=dict(clean_environment(),ENV_FILE=str(empty)),capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=600,check=False)
        (OUT/'restore-drill.log').write_text(result.stdout+result.stderr,encoding='utf-8')
        print(result.stdout)
        if result.returncode:print('\n'.join(result.stderr.splitlines()[-10:]))
        raise SystemExit(result.returncode)


if __name__=='__main__':main()
