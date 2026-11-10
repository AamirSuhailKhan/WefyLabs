"""Start only labelled disposable V6 local PostgreSQL/Redis, published on loopback."""
import argparse
import asyncio
import hashlib
import json
import re
import secrets
import shutil
import subprocess
import sys
import time
from datetime import datetime,timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT/'docs/launch/runtime.local.json'
LABEL = hashlib.sha256(str(ROOT).lower().encode()).hexdigest()[:16]
POSTGRES_IMAGE = 'pgvector/pgvector@sha256:0dd3149a06e4579a0d70d8fef9945636cd514005e7237deb27f9b67886f8dc4f'
REDIS_IMAGE = 'redis@sha256:e7723ff73d963f5cc6d9c4643ea3d989527a402a319239054e9472a7fb9219a2'


def docker(*args):
    try:
        return subprocess.check_output(['docker', *args], text=True, encoding='utf-8', stderr=subprocess.STDOUT,timeout=180).strip()
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
        # Never include the original run command: its environment/Redis args
        # contain synthetic service passwords that still belong only in runtime.
        raise RuntimeError(f'Owned local Docker {args[0]} failed. Check engine/container state; no data was automatically replaced.') from None


def wait_postgres(name):
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        ready=subprocess.run(['docker','exec',name,'pg_isready','-U','v6_local','-d','wefylabs_v6'],capture_output=True,check=False)
        if ready.returncode==0:return
        time.sleep(.5)
    raise RuntimeError('Owned local PostgreSQL did not become ready.')


def start(refresh_bindings=False):
    if RUNTIME.exists():
        data = json.loads(RUNTIME.read_text(encoding='utf-8'))
        restarted=False
        for name in data['containers']:
            actual = docker('inspect','--format','{{index .Config.Labels "wefylabs.v6.workspace"}}',name)
            if actual != LABEL:
                raise RuntimeError('Local runtime ownership mismatch; refusing reuse')
            if docker('inspect','--format','{{.State.Running}}',name) != 'true':
                docker('start',name)
                restarted=True
        from urllib.parse import urlsplit
        changed=False
        for key, container, port in [('database_url', data['containers'][0], '5432/tcp'),
                                     ('redis_url', data['containers'][1], '6379/tcp')]:
            url = urlsplit(data[key])
            published = docker('port', container, port)
            match=re.fullmatch(r'127\.0\.0\.1:(\d{1,5})',published)
            if url.hostname != '127.0.0.1' or match is None or not 1 <= int(match[1]) <= 65535:
                raise RuntimeError('Runtime URL does not match the owned loopback container binding')
            if int(match[1]) != url.port:
                if not (refresh_bindings or restarted):
                    raise RuntimeError('Owned loopback port changed. Run local_services.py --refresh-owned-bindings after stopping its clients.')
                # Docker may allocate a new ephemeral host port after restart.
                # Retain the exact owned container, credentials, scheme and DB;
                # only its independently verified loopback port may change.
                data[key]=url._replace(netloc=url.netloc.rsplit(':',1)[0]+':'+match[1]).geturl()
                changed=True
        if urlsplit(data['database_url']).path != '/wefylabs_v6':
            raise RuntimeError('Unrecognized local database name')
        if changed:
            RUNTIME.write_text(json.dumps(data,indent=2),encoding='utf-8')
        print('Reusing verified V6 local containers; no hosted resource touched')
        wait_postgres(data['containers'][0])
        return
    suffix = secrets.token_hex(4)
    pg_name, redis_name = 'wefylabs-v6-pg-'+suffix, 'wefylabs-v6-redis-'+suffix
    pg_password, redis_password = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    volumes=[pg_name+'-data',redis_name+'-data']
    for volume in volumes:
        docker('volume','create','--label','wefylabs.v6.workspace='+LABEL,volume)
    docker('run','--pull=never','-d','--name',pg_name,'--label','wefylabs.v6.workspace='+LABEL,
           '--mount',f'type=volume,source={volumes[0]},target=/var/lib/postgresql/data',
           '--memory','768m','--cpus','2','-p','127.0.0.1::5432','-e','POSTGRES_DB=wefylabs_v6',
           '-e','POSTGRES_USER=v6_local','-e','POSTGRES_PASSWORD='+pg_password,POSTGRES_IMAGE)
    docker('run','--pull=never','-d','--name',redis_name,'--label','wefylabs.v6.workspace='+LABEL,
           '--mount',f'type=volume,source={volumes[1]},target=/data',
           '--memory','256m','--cpus','1','-p','127.0.0.1::6379',REDIS_IMAGE,
           'redis-server','--requirepass',redis_password,'--appendonly','yes')
    pg_port = docker('port',pg_name,'5432/tcp').split(':')[-1]
    redis_port = docker('port',redis_name,'6379/tcp').split(':')[-1]
    wait_postgres(pg_name)
    data = {'scope':'Disposable synthetic V6 local services, NOT production', 'workspace_label':LABEL,
            'containers':[pg_name,redis_name], 'volumes':volumes,'postgres_image':POSTGRES_IMAGE,'redis_image':REDIS_IMAGE,
            'database_url':f'postgresql+asyncpg://v6_local:{pg_password}@127.0.0.1:{pg_port}/wefylabs_v6',
            'redis_url':f'redis://:{redis_password}@127.0.0.1:{redis_port}/0'}
    RUNTIME.write_text(json.dumps(data,indent=2),encoding='utf-8')
    print('Local PostgreSQL16 and Redis7 ready on loopback, using cached images. Credentials saved only in ignored runtime.local.json.')


def recover_missing_from_backup():
    """Restore only into new owned containers after all recorded containers vanished."""
    from urllib.parse import urlsplit,urlunsplit
    from restore_drill import table_fingerprints
    previous=json.loads(RUNTIME.read_text(encoding='utf-8'))
    if previous.get('workspace_label') != LABEL:
        raise RuntimeError('Recovery runtime does not belong to this workspace.')
    for name in previous['containers']:
        probe=subprocess.run(['docker','inspect',name],capture_output=True,check=False)
        if probe.returncode==0:
            raise RuntimeError('A recorded service still exists. Refuse replacement; inspect it before recovery.')
    docker('info','--format','{{.ServerVersion}}')
    evidence=ROOT/'docs/launch/evidence';record=json.loads((evidence/'restore-drill.json').read_text(encoding='utf-8'))
    dump=(ROOT/record['dump_artifact']).resolve();backups=(ROOT/'backups/v6').resolve()
    if not dump.is_relative_to(backups) or not record['successful'] or not dump.is_file():
        raise RuntimeError('Verified owned synthetic backup is required.')
    with dump.open('rb') as file:
        digest=hashlib.file_digest(file,'sha256').hexdigest()
    if digest!=record['dump_sha256']:
        raise RuntimeError('Backup digest does not match the executed restore drill.')
    archived=backups/('runtime-before-recovery-'+secrets.token_hex(4)+'.local.json')
    shutil.move(str(RUNTIME),str(archived))  # One exact file, retained in ignored backups.
    start()
    current=json.loads(RUNTIME.read_text(encoding='utf-8'));container=current['containers'][0]
    target='/tmp/v6-verified-recovery.dump'
    docker('cp',str(dump),container+':'+target)
    docker('exec',container,'pg_restore','-U','v6_local','--no-owner','--exit-on-error','-d','wefylabs_v6',target)
    async def verify():
        import asyncpg
        url=urlsplit(current['database_url'].replace('postgresql+asyncpg://','postgresql://'))
        if url.hostname!='127.0.0.1' or url.path!='/wefylabs_v6':raise RuntimeError('Non-local recovery URL refused.')
        connection=await asyncpg.connect(urlunsplit(url))
        try:
            actual=await table_fingerprints(connection)
            if actual!=record['table_fingerprints']:raise RuntimeError('Recovered table data does not match the verified backup.')
            return len(actual),await connection.fetchval('SELECT version_num FROM alembic_version')
        finally:await connection.close()
    count,head=asyncio.run(verify())
    result={'successful':True,'run_at_utc':datetime.now(timezone.utc).isoformat(),'scope':'Owned synthetic local services only',
        'reason':'Previous disposable containers absent after Docker interruption','backup_sha256':digest,
        'backup_artifact':record['dump_artifact'],'table_count':count,'migration_head':head,
        'all_table_counts_and_contents_match':True,'persistent_labelled_volumes':current['volumes'],
        'limits':['Recovered to the recorded backup snapshot; later synthetic test/demo writes were not in that dump.',
                  'Redis starts empty; no Redis backup or previous provider handoff was replayed.',
                  'No production/offsite recovery or automatic data deletion.']}
    (evidence/'local-service-recovery.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))


def replace_empty_bootstrap_postgres():
    """Retained CLI spelling; never redirect a populated runtime to an empty DB."""
    raise RuntimeError('Legacy bootstrap replacement is retired. Fresh setup already uses pinned pgvector; preserve existing data and use verified restore into new owned volumes.')


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replace-empty-bootstrap-with-pgvector',action='store_true')
    parser.add_argument('--recover-missing-from-backup',action='store_true')
    parser.add_argument('--refresh-owned-bindings',action='store_true')
    args=parser.parse_args()
    if args.recover_missing_from_backup:recover_missing_from_backup()
    elif args.replace_empty_bootstrap_with_pgvector:replace_empty_bootstrap_postgres()
    else:start(refresh_bindings=args.refresh_owned_bindings)
