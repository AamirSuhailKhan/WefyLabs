"""Graceful restart proof for only owned persistent synthetic PostgreSQL/Redis."""
import argparse
import asyncio
import json
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from evidence_source import source_identity
from local_services import LABEL,RUNTIME,docker,start
from restore_drill import table_fingerprints
from safe_runtime import clean_environment,install_guard

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'docs/launch/evidence'


async def drill():
    import asyncpg
    from redis.asyncio import Redis
    from redis.asyncio.connection import ConnectionPool
    started=time.monotonic();start()
    state_path=ROOT/'docs/launch/demo.runtime.local.json'
    if state_path.exists() and json.loads(state_path.read_text(encoding='utf-8')).get('processes'):
        raise RuntimeError('Stop the owned demo processes before the service restart drill.')
    runtime=json.loads(RUNTIME.read_text(encoding='utf-8'))
    expected_volumes=runtime.get('volumes')
    if not expected_volumes or len(expected_volumes)!=2:
        raise RuntimeError('Both services must use recorded persistent volumes.')
    for container,volume in zip(runtime['containers'],expected_volumes):
        mounts=json.loads(docker('inspect','--format','{{json .Mounts}}',container))
        if not any(item.get('Type')=='volume' and item.get('Name')==volume for item in mounts):
            raise RuntimeError('Service mount differs from the recorded persistent volume.')
        if docker('volume','inspect','--format','{{index .Labels "wefylabs.v6.workspace"}}',volume)!=LABEL:
            raise RuntimeError('Persistent volume ownership mismatch.')
    connection=await asyncpg.connect(runtime['database_url'].replace('postgresql+asyncpg://','postgresql://'))
    try:
        other_connections=await connection.fetchval("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND backend_type='client backend' AND pid<>pg_backend_pid()")
        if other_connections:
            raise RuntimeError('Other PostgreSQL clients are active; refuse to interrupt them.')
        before=await table_fingerprints(connection)
        head=await connection.fetchval('SELECT version_num FROM alembic_version')
    finally:await connection.close()
    # Single Redis connection: WAITAOF must follow the probe write on that
    # same connection. A general connection pool could invalidate that proof.
    pool=ConnectionPool.from_url(runtime['redis_url'],decode_responses=True,max_connections=1,
        socket_connect_timeout=3,socket_timeout=8)
    client=Redis(connection_pool=pool)
    probe='v6:restart-probe:'+uuid.uuid4().hex;value=uuid.uuid4().hex
    try:
        own=await client.client_id()
        others=[item for item in await client.client_list() if int(item['id'])!=own]
        if others:raise RuntimeError('Other Redis clients are active; refuse to interrupt them.')
        persistence=await client.info('persistence')
        if persistence.get('aof_enabled')!=1:raise RuntimeError('Redis AOF is not enabled.')
        version=(await client.info('server'))['redis_version']
        await client.set(probe,value,ex=600,nx=True)
        acknowledgements=await client.execute_command('WAITAOF',1,0,5000)
        if not acknowledgements or acknowledgements[0]!=1:
            raise RuntimeError('Redis did not confirm a local AOF fsync for the probe.')
    finally:
        await client.aclose();await pool.disconnect()
    restart_start=time.monotonic()
    try:
        docker('stop','--time','10',*runtime['containers'])
    finally:
        # Start validates recorded container labels and loopback bindings before
        # reopening either service. It never creates replacement data here.
        start(refresh_bindings=True)
    after_runtime=json.loads(RUNTIME.read_text(encoding='utf-8'))
    connection=await asyncpg.connect(after_runtime['database_url'].replace('postgresql+asyncpg://','postgresql://'))
    try:
        after=await table_fingerprints(connection)
        if before!=after:raise RuntimeError('PostgreSQL contents changed across the graceful restart.')
        if await connection.fetchval('SELECT version_num FROM alembic_version')!=head:
            raise RuntimeError('Migration head changed across restart.')
    finally:await connection.close()
    pool=ConnectionPool.from_url(after_runtime['redis_url'],decode_responses=True,max_connections=1,
        socket_connect_timeout=3,socket_timeout=8)
    client=Redis(connection_pool=pool)
    try:
        if await client.get(probe)!=value:raise RuntimeError('The fsynced Redis probe did not survive restart.')
        await client.delete(probe)  # Only this randomly named, owned probe key.
    finally:await client.aclose();await pool.disconnect()
    result={**source_identity(),'successful':True,'scope':'Graceful stop/start of owned persistent synthetic loopback services',
        'table_count':len(after),'all_postgres_table_counts_and_contents_preserved':True,'migration_head':head,
        'redis_version':version,'redis_aof_local_fsync_confirmed':True,'redis_probe_survived':True,
        'persistent_volumes_preserved':after_runtime['volumes']==expected_volumes,
        'restart_and_verify_seconds':round(time.monotonic()-restart_start,3),'total_seconds':round(time.monotonic()-started,3),
        'limits':['Graceful container restart only; no power-loss, disk corruption, failover, offsite or production proof.',
            'One fsynced Redis key, not a full Celery task/result recovery or exactly-once external-effect proof.'],
        'sources':['https://redis.io/docs/latest/commands/waitaof/']}
    (OUT/'service-restart.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--child',action='store_true');args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    if args.child:
        install_guard();asyncio.run(drill());return
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-restart-') as temp:
        empty=Path(temp)/'empty.env';empty.write_text('',encoding='utf-8')
        result=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--child'],cwd=temp,
            env=dict(clean_environment(),ENV_FILE=str(empty)),capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180,check=False)
        (OUT/'service-restart.log').write_text(result.stdout+result.stderr,encoding='utf-8')
        if result.returncode:
            (OUT/'service-restart.json').write_text(json.dumps({**source_identity(),'successful':False,
                'scope':'Owned synthetic services only','detail':'See ignored service-restart.log; no private connection string is printed.'},indent=2),encoding='utf-8')
            print('Restart drill failed. Inspect the ignored local service-restart.log; credentials are not printed.')
        else:print(result.stdout)
        raise SystemExit(result.returncode)


if __name__=='__main__':main()
