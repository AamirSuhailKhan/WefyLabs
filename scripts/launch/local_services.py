"""Start only labelled disposable V6 local PostgreSQL/Redis, published on loopback."""
import argparse
import hashlib
import json
import secrets
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT/'docs/launch/runtime.local.json'
LABEL = hashlib.sha256(str(ROOT).lower().encode()).hexdigest()[:16]
POSTGRES_IMAGE = 'pgvector/pgvector@sha256:0dd3149a06e4579a0d70d8fef9945636cd514005e7237deb27f9b67886f8dc4f'


def docker(*args):
    return subprocess.check_output(['docker', *args], text=True, encoding='utf-8', stderr=subprocess.STDOUT).strip()


def start():
    if RUNTIME.exists():
        data = json.loads(RUNTIME.read_text(encoding='utf-8'))
        for name in data['containers']:
            actual = docker('inspect','--format','{{index .Config.Labels "wefylabs.v6.workspace"}}',name)
            if actual != LABEL:
                raise RuntimeError('Local runtime ownership mismatch; refusing reuse')
        from urllib.parse import urlsplit
        for key, container, port in [('database_url', data['containers'][0], '5432/tcp'),
                                     ('redis_url', data['containers'][1], '6379/tcp')]:
            url = urlsplit(data[key])
            published = docker('port', container, port)
            if url.hostname != '127.0.0.1' or published != f'127.0.0.1:{url.port}':
                raise RuntimeError('Runtime URL does not match the owned loopback container binding')
        if urlsplit(data['database_url']).path != '/wefylabs_v6':
            raise RuntimeError('Unrecognized local database name')
        print('Reusing verified V6 local containers; no hosted resource touched')
        return
    suffix = secrets.token_hex(4)
    pg_name, redis_name = 'wefylabs-v6-pg-'+suffix, 'wefylabs-v6-redis-'+suffix
    pg_password, redis_password = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    docker('run','--pull=never','--rm','-d','--name',pg_name,'--label','wefylabs.v6.workspace='+LABEL,
           '--memory','768m','--cpus','2','-p','127.0.0.1::5432','-e','POSTGRES_DB=wefylabs_v6',
           '-e','POSTGRES_USER=v6_local','-e','POSTGRES_PASSWORD='+pg_password,POSTGRES_IMAGE)
    docker('run','--pull=never','--rm','-d','--name',redis_name,'--label','wefylabs.v6.workspace='+LABEL,
           '--memory','256m','--cpus','1','-p','127.0.0.1::6379','redis:7-alpine',
           'redis-server','--requirepass',redis_password,'--appendonly','yes')
    pg_port = docker('port',pg_name,'5432/tcp').split(':')[-1]
    redis_port = docker('port',redis_name,'6379/tcp').split(':')[-1]
    deadline = time.monotonic()+45
    while time.monotonic()<deadline:
        ready = subprocess.run(['docker','exec',pg_name,'pg_isready','-U','v6_local','-d','wefylabs_v6'],capture_output=True,check=False)
        if ready.returncode==0:
            break
        time.sleep(.5)
    else:
        raise RuntimeError('Local PostgreSQL did not become ready')
    data = {'scope':'Disposable synthetic V6 local services, NOT production', 'workspace_label':LABEL,
            'containers':[pg_name,redis_name], 'postgres_image':POSTGRES_IMAGE,
            'database_url':f'postgresql+asyncpg://v6_local:{pg_password}@127.0.0.1:{pg_port}/wefylabs_v6',
            'redis_url':f'redis://:{redis_password}@127.0.0.1:{redis_port}/0'}
    RUNTIME.write_text(json.dumps(data,indent=2),encoding='utf-8')
    print('Local PostgreSQL16 and Redis7 ready on loopback, using cached images. Credentials saved only in ignored runtime.local.json.')


def replace_empty_bootstrap_postgres():
    """Create a separate vector-capable database; retain the previous partial bootstrap."""
    from urllib.parse import urlsplit
    start()
    data=json.loads(RUNTIME.read_text(encoding='utf-8'))
    old=data['containers'][0]
    if docker('inspect','--format','{{index .Config.Labels "wefylabs.v6.workspace"}}',old)!=LABEL:
        raise RuntimeError('Refuse unowned container replacement')
    url=urlsplit(data['database_url'])
    if url.hostname!='127.0.0.1' or url.path!='/wefylabs_v6':
        raise RuntimeError('Refuse non-disposable database')
    name='wefylabs-v6-vector-'+secrets.token_hex(4)
    image=POSTGRES_IMAGE
    docker('run','--pull=never','--rm','-d','--name',name,'--label','wefylabs.v6.workspace='+LABEL,
           '--memory','768m','--cpus','2','-p','127.0.0.1::5432','-e','POSTGRES_DB=wefylabs_v6',
           '-e','POSTGRES_USER=v6_local','-e','POSTGRES_PASSWORD='+url.password,image)
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        if subprocess.run(['docker','exec',name,'pg_isready','-U','v6_local','-d','wefylabs_v6'],capture_output=True,check=False).returncode==0:
            break
        time.sleep(.5)
    else:
        raise RuntimeError('Vector-capable local PostgreSQL not ready')
    port=docker('port',name,'5432/tcp').split(':')[-1]
    data['containers'][0]=name
    data.setdefault('retired_containers',[]).append(old)
    data['database_url']=f'postgresql+asyncpg://v6_local:{url.password}@127.0.0.1:{port}/wefylabs_v6'
    data['postgres_image']=image
    RUNTIME.write_text(json.dumps(data,indent=2),encoding='utf-8')
    print('Separate pinned pgvector/PostgreSQL16 ready; partial previous DB and Redis retained. No existing records removed.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replace-empty-bootstrap-with-pgvector',action='store_true')
    args=parser.parse_args()
    replace_empty_bootstrap_postgres() if args.replace_empty_bootstrap_with_pgvector else start()
