"""Probe a temporary restricted login on a NEW owned synthetic clone only.

Uses the final source-verified production image. No hosted target, customer
database, applied migration, original data or application source is changed.
The clone is retained; temporary credentials, role and probe container removed.
"""
import argparse
import asyncio
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import uuid
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/neon/evidence'
sys.path.insert(0, str(ROOT / 'scripts/launch'))
sys.path.insert(0, str(ROOT / 'scripts/research/v6_schema'))
sys.path.insert(0, str(ROOT / 'scripts/research/v6_runtime'))
from inspect_schema import owned_runtime
from evidence_source import source_identity
from local_services import LABEL
from safe_runtime import clean_environment, install_guard
from run_container_checks import cleanup_owned_container


PROBE = r'''
import asyncio, json, uuid
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from app.database import engine, AsyncSessionLocal
from app.models.organization import Organization

async def main():
    checks={}
    try:
        async with engine.connect() as connection:
            flags=(await connection.execute(text("SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=current_user"))).one()
            checks['unprivileged_role_flags']=not any(flags)
            checks['role_has_no_memberships']=await connection.scalar(text("SELECT count(*) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=current_user)"))==0
            checks['not_database_owner']=await connection.scalar(text("SELECT pg_get_userbyid(datdba)<>current_user FROM pg_database WHERE datname=current_database()"))
            checks['no_permanent_schema_create']=not await connection.scalar(text("SELECT has_schema_privilege(current_user,'public','CREATE')"))
            checks['no_temporary_table_privilege']=not await connection.scalar(text("SELECT has_database_privilege(current_user,current_database(),'TEMP')"))
            checks['revision_readable']=await connection.scalar(text('SELECT version_num FROM alembic_version'))=='0062_unknown_cost_evidence'
            assert all(checks.values()), 'Privilege preflight failed'
        item_id=uuid.uuid4()
        async with AsyncSessionLocal() as db:
            item=Organization(id=item_id,name='Synthetic restricted-role probe',slug='synthetic-role-'+item_id.hex)
            db.add(item)
            await db.flush()
            db.expunge(item)
            item=await db.get(Organization,item_id)
            checks['orm_insert_and_read']=item is not None and item.name=='Synthetic restricted-role probe'
            item.name='Synthetic restricted-role update'
            await db.flush()
            checks['orm_update']=await db.scalar(text('SELECT name FROM organizations WHERE id=:id'),{'id':item_id})==item.name
            await db.delete(item)
            await db.flush()
            checks['orm_delete']=await db.scalar(text('SELECT count(*) FROM organizations WHERE id=:id'),{'id':item_id})==0
            await db.rollback()
        async with engine.connect() as connection:
            checks['probe_rows_absent_after_rollback']=await connection.scalar(text('SELECT count(*) FROM organizations WHERE id=:id'),{'id':item_id})==0
        denied={
            'create_table_denied':'CREATE TABLE public.neon_role_forbidden(id integer)',
            'create_schema_denied':'CREATE SCHEMA neon_role_forbidden',
            'alter_table_denied':'ALTER TABLE public.organizations ADD COLUMN neon_role_forbidden integer',
            'temporary_table_denied':'CREATE TEMP TABLE neon_role_forbidden(id integer)',
            'revision_update_denied':'UPDATE alembic_version SET version_num=version_num WHERE false',
            'role_escalation_denied':'SET ROLE v6_local',
            'credential_catalog_denied':'SELECT rolpassword FROM pg_authid LIMIT 0',
        }
        for name,query in denied.items():
            async with engine.connect() as connection:
                try:
                    await connection.execute(text(query))
                except DBAPIError as error:
                    checks[name]=getattr(error.orig,'sqlstate',None)=='42501'
                else:
                    checks[name]=False
                finally:
                    await connection.rollback()
        assert all(checks.values()), 'One or more permission probes failed'
        print('NEON_ROLE_RESULT='+json.dumps({'successful':True,'checks':checks}))
    finally:
        await engine.dispose()

try:
    asyncio.run(main())
except Exception as error:
    print('NEON_ROLE_RESULT='+json.dumps({'successful':False,'error_type':type(error).__name__}))
    raise SystemExit(1) from None
'''


async def run(args, record):
    import asyncpg
    runtime=owned_runtime()
    allocation_path=OUT/(args.rehearsal_label+'-allocation.json')
    allocation=json.loads(allocation_path.read_text(encoding='utf-8'))
    source=allocation['database']
    if not re.fullmatch('neon_rehearsal_[0-9a-f]{32}',source):
        raise RuntimeError('Unknown source clone')
    base=urlsplit(runtime['database_url'].replace('postgresql+asyncpg://','postgresql://'))
    run_id=uuid.uuid4().hex
    database='neon_role_'+run_id
    role='neon_runtime_'+run_id
    marker='wefylabs-neon-role:'+LABEL+':'+run_id
    container='wefylabs-neon-role-'+run_id[:12]
    password=secrets.token_urlsafe(48)
    assert re.fullmatch('[A-Za-z0-9_-]+',password)
    build=json.loads((ROOT/'docs/launch/evidence'/(args.build_label+'.json')).read_text(encoding='utf-8'))
    manifest=json.loads((ROOT/'docs/launch/evidence'/build['source_manifest']).read_text(encoding='utf-8'))
    if not build['successful'] or not all(hashlib.sha256((ROOT/'apps/api'/n).read_bytes()).hexdigest()==h for n,h in manifest.items()):
        raise RuntimeError('Production image source no longer matches')
    record.update(database=database,source_database=source,source_allocation=allocation_path.name,image_id=build['image_id'],
                  production_source_files_verified=len(manifest),checks={})
    admin=await asyncpg.connect(urlunsplit(base),timeout=10,command_timeout=30)
    clone=None
    role_created=False
    try:
        actual=await admin.fetchval("SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=$1",source)
        if actual!=allocation['marker']:
            raise RuntimeError('Source clone ownership marker mismatch')
        await admin.execute(f'CREATE DATABASE "{database}" TEMPLATE "{source}"')
        await admin.execute(f"COMMENT ON DATABASE \"{database}\" IS '{marker}'")
        clone=await asyncpg.connect(urlunsplit(base._replace(path='/'+database)),timeout=10,command_timeout=30)
        await admin.execute(f'CREATE ROLE "{role}" LOGIN PASSWORD \'{password}\' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 4')
        role_created=True
        await admin.execute(f"COMMENT ON ROLE \"{role}\" IS '{marker}'")
        await admin.execute(f'REVOKE ALL ON DATABASE "{database}" FROM PUBLIC')
        await clone.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
        await admin.execute(f'GRANT CONNECT ON DATABASE "{database}" TO "{role}"')
        await clone.execute(f'GRANT USAGE ON SCHEMA public TO "{role}"')
        await clone.execute(f'GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO "{role}"')
        await clone.execute(f'GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO "{role}"')
        await clone.execute(f'REVOKE INSERT,UPDATE,DELETE ON public.alembic_version FROM "{role}"')
        before=await clone.fetchval('SELECT count(*) FROM organizations')
        with tempfile.TemporaryDirectory(prefix='wefylabs-neon-role-') as folder:
            private=Path(folder)/'runtime.env'
            values=dict(ENV='testing',ENV_FILE='/tmp/explicit-injected-settings.env',
                APPLICATION_PROFILE='recovery_preview',DATABASE_USE_NULLPOOL='true',
                DATABASE_URL=f'postgresql+asyncpg://{role}:{password}@127.0.0.1:5432/{database}',
                REDIS_URL='redis://127.0.0.1:1/0',SECRET_KEY=secrets.token_urlsafe(48),
                SUPABASE_JWT_SECRET=secrets.token_urlsafe(48),LIVE_EXTERNAL_ACTIONS_ENABLED='false',
                AI_EXTERNAL_GENERATION_ENABLED='false',FOLLOWUP_HUB_DISPATCH_ENABLED='false')
            private.write_text('\n'.join(k+'='+v for k,v in values.items())+'\n',encoding='utf-8')
            guard='import socket,ipaddress\n'+inspect.getsource(install_guard)+'\ninstall_guard()\n'
            process=await asyncio.to_thread(subprocess.run,['docker','run','-i','--name',container,
                '--label','wefylabs.v6.workspace='+LABEL,'--label','wefylabs.v6.run='+run_id,
                '--network','container:'+runtime['containers'][0],'--read-only','--memory','512m',
                '--cpus','1','--pids-limit','64','--cap-drop','ALL','--security-opt','no-new-privileges',
                '--tmpfs','/tmp:rw,noexec,nosuid,size=32m','--env-file',str(private),
                '--entrypoint','python',build['image_id'],'-'],
                input=guard+PROBE,capture_output=True,text=True,encoding='utf-8',errors='replace',
                timeout=90,env=clean_environment())
            # Only structured marker data leaves the child; diagnostics may contain
            # connection values and are deliberately neither printed nor retained.
            results=[line.split('=',1)[1] for line in process.stdout.splitlines() if line.startswith('NEON_ROLE_RESULT=')]
            record['child_exit_code']=process.returncode
            record['child']=json.loads(results[-1]) if results else {'successful':False,'error_type':'MissingChildResult'}
        record['private_environment_removed']=not private.exists()
        record['checks']['organization_count_preserved']=before==await clone.fetchval('SELECT count(*) FROM organizations')
        record['checks']['revision_preserved']=await clone.fetchval('SELECT version_num FROM alembic_version')=='0062_unknown_cost_evidence'
    finally:
        removed,error=cleanup_owned_container(container,run_id)
        record['owned_container_removed']=removed
        record['container_cleanup_error']=error
        if role_created:
            owned=await admin.fetchval("SELECT shobj_description(oid,'pg_authid') FROM pg_roles WHERE rolname=$1",role)
            if owned!=marker:
                raise RuntimeError('Role cleanup marker mismatch')
            await admin.execute(f'ALTER ROLE "{role}" NOLOGIN PASSWORD NULL')
            if clone:
                await clone.execute(f'REVOKE ALL ON ALL TABLES IN SCHEMA public FROM "{role}"')
                await clone.execute(f'REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM "{role}"')
                await clone.execute(f'REVOKE ALL ON SCHEMA public FROM "{role}"')
            await admin.execute(f'REVOKE ALL ON DATABASE "{database}" FROM "{role}"')
            await admin.execute(f'DROP ROLE "{role}"')
            record['temporary_role_removed']=not await admin.fetchval('SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=$1)',role)
        if clone:await clone.close()
        await admin.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label',required=True)
    parser.add_argument('--build-label',required=True)
    parser.add_argument('--rehearsal-label',default='local-rehearsal-final')
    args=parser.parse_args()
    if not all(re.fullmatch('[A-Za-z0-9_-]+',v) for v in [args.label,args.build_label,args.rehearsal_label]):parser.error('Invalid evidence label')
    destination=OUT/(args.label+'.json')
    if destination.exists():parser.error('Use a fresh evidence label')
    record={'status':'RUNNING','source_before':source_identity(),
        'scope':'New marked local clone; temporary login; final production-image ORM DML and negative privilege probes. No Neon, API/browser, tenant-RLS or production grant certification.'}
    try:
        asyncio.run(run(args,record))
    except Exception as error:
        record['error_type']=type(error).__name__
    record['source_unchanged']=record['source_before']['source_sha256']==source_identity()['source_sha256']
    successful=record.get('child',{}).get('successful') and all(record.get('checks',{}).values()) and all(record.get(k) for k in ['owned_container_removed','private_environment_removed','temporary_role_removed','source_unchanged'])
    record['status']='PASS' if successful else 'FAIL'
    record['tool_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    destination.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:record.get(k) for k in ['status','error_type','child_exit_code','owned_container_removed','temporary_role_removed','private_environment_removed']}))
    return 0 if successful else 1


if __name__=='__main__':raise SystemExit(main())
