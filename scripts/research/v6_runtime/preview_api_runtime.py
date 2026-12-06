"""Owned local API container on a disposable internal network with existing lab DB/cache.

No source mounts, schema writes, worker/scheduler, provider credentials or deployment.
Private environment values stay in an owned Temp file and Docker configuration.
"""
import json
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit, urlunsplit
import uuid

import httpx

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts/launch'))
from local_services import LABEL
from safe_runtime import clean_environment
from run_container_checks import cleanup_owned_container

PROXY = r'''
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
class Relay(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def forward(self):
        # Forward ordinary origin-form paths to the fixed API target, including
        # denied docs/routes. The relay must not manufacture the API gate proof.
        if not self.path.startswith('/') or self.path.startswith('//'):
            self.send_error(404);return
        maximum=6*1024*1024
        try:
            if self.headers.get('Transfer-Encoding','').lower()=='chunked':
                chunks=[];size=0
                while True:
                    line=self.rfile.readline(128)
                    length=int(line.split(b';',1)[0].strip(),16)
                    if length==0:
                        while self.rfile.readline(8192).strip():pass
                        break
                    size+=length
                    if size>maximum:raise ValueError('Body limit')
                    chunk=self.rfile.read(length)
                    if len(chunk)!=length or self.rfile.read(2)!=b'\r\n':raise ValueError('Chunk')
                    chunks.append(chunk)
                body=b''.join(chunks)
            else:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<=length<=maximum:raise ValueError('Body limit')
                body=self.rfile.read(length)
            headers={key:value for key,value in self.headers.items()
                if key.lower() not in {'host','connection','content-length','transfer-encoding','proxy-connection'}}
            headers['Content-Length']=str(len(body))
            upstream=http.client.HTTPConnection('api',8000,timeout=20)
            try:
                upstream.request(self.command,self.path,body=body,headers=headers)
                response=upstream.getresponse();content=response.read(10*1024*1024+1)
                if len(content)>10*1024*1024:raise ValueError('Response limit')
                self.send_response(response.status)
                for key,value in response.getheaders():
                    if key.lower() not in {'connection','content-length','transfer-encoding'}:
                        self.send_header(key,value)
                self.send_header('Content-Length',str(len(content)))
                self.end_headers();self.wfile.write(content)
            finally:upstream.close()
        except Exception:
            self.send_response(503);self.send_header('Cache-Control','no-store');self.end_headers()
    do_GET=do_POST=do_OPTIONS=do_PUT=do_PATCH=do_DELETE=do_HEAD=forward
ThreadingHTTPServer(('0.0.0.0',8000),Relay).serve_forever()
'''


def docker(*args,timeout=30):
    process=subprocess.run(['docker',*args],env=clean_environment(),capture_output=True,
                           text=True,encoding='utf-8',errors='replace',timeout=timeout)
    if process.returncode:
        # Operation commands contain environment-file paths, never secret values.
        # Keep CLI diagnostics private; expose a digest and operation, not values.
        import hashlib
        raise RuntimeError('Owned local Docker operation failed: '+args[0]
            +' exit='+str(process.returncode)+' diagnostic_sha256='
            +hashlib.sha256(process.stderr.encode()).hexdigest())
    return process.stdout.strip()


class OwnedPreviewApi:
    def __init__(self,image,frontend_origin='http://127.0.0.1:1',relay_port=None):
        if not re.fullmatch('sha256:[0-9a-f]{64}',image):raise ValueError('Immutable image required')
        if relay_port is not None and (type(relay_port) is not int or not 1<=relay_port<=65535):
            raise ValueError('Relay port must be an integer1..65535')
        self.relay_port=relay_port
        self.image=image;self.frontend_origin=frontend_origin;self.run_id=uuid.uuid4().hex
        self.name='wefylabs-v6-preview-api-'+self.run_id[:12]
        self.proxy_name='wefylabs-v6-preview-relay-'+self.run_id[:12]
        self.network_name='wefylabs-v6-preview-net-'+self.run_id[:12]
        self.network_id=None;self.temp=None;self.attached=[];self.services=[];self.env={}
        self.observed={'run_id':self.run_id,'image_id':image,'api_container_name':self.name,
                       'runtime':'Actual image CMD/entrypoint; existing owned synthetic DB/Redis; no schema writes requested.'}
        self.cleanup={}

    def start(self):
        image=json.loads(docker('image','inspect',self.image))[0]
        if image['Config']['Labels'].get('wefylabs.v6.workspace')!=LABEL:
            raise RuntimeError('Image workspace ownership differs')
        data=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
        for name in data['containers']:
            info=json.loads(docker('inspect',name))[0]
            if info['Config']['Labels'].get('wefylabs.v6.workspace')!=LABEL or not info['State']['Running']:
                raise RuntimeError('Existing local service ownership/readiness differs')
            self.services.append(info)
        if len(self.services)!=2:raise RuntimeError('Expected exact existing PG/Redis pair')
        for index,key,port in [(0,'database_url','5432/tcp'),(1,'redis_url','6379/tcp')]:
            parsed=urlsplit(data[key]);bindings=self.services[index]['NetworkSettings']['Ports'].get(port)
            if (parsed.hostname!='127.0.0.1' or len(bindings or [])!=1
                    or bindings[0]['HostIp']!='127.0.0.1' or int(bindings[0]['HostPort'])!=parsed.port):
                raise RuntimeError('Existing runtime URL and owned loopback binding differ')
        self.temp=Path(tempfile.mkdtemp(prefix='wefylabs-v6-preview-api-'+self.run_id[:12]+'-')).resolve()
        marker={'workspace':str(ROOT.resolve()),'run_id':self.run_id}
        (self.temp/'owner.json').write_text(json.dumps(marker),encoding='utf-8')
        self.network_id=docker('network','create','--internal','--driver','bridge',
            '--label','wefylabs.v6.workspace='+LABEL,'--label','wefylabs.v6.run='+self.run_id,self.network_name)
        if not re.fullmatch('[0-9a-f]{64}',self.network_id):raise RuntimeError('Invalid network identity')
        for info,alias in zip(self.services,['postgres','redis']):
            docker('network','connect','--alias',alias,self.network_id,info['Id'])
            self.attached.append(info['Id'])
        database=urlsplit(data['database_url']);redis=urlsplit(data['redis_url'])
        private_db=urlunsplit(database._replace(netloc=database.netloc.rsplit('@',1)[0]+'@postgres:5432'))
        private_redis=urlunsplit(redis._replace(netloc=redis.netloc.rsplit('@',1)[0]+'@redis:6379',path='/14'))
        self.env={'ENV':'production','APPLICATION_PROFILE':'recovery_preview',
            'LIVE_EXTERNAL_ACTIONS_ENABLED':'false','AUTO_CREATE_SCHEMA_ON_STARTUP':'false',
            'RUN_MIGRATIONS_ON_STARTUP':'false','DATABASE_URL':private_db,'REDIS_URL':private_redis,
            'SECRET_KEY':secrets.token_urlsafe(48),'SUPABASE_JWT_SECRET':secrets.token_urlsafe(48),
            'CORS_ORIGINS':self.frontend_origin,'FRONTEND_URL':self.frontend_origin,
            'TRUSTED_PROXY_IPS':'127.0.0.1','WORKERS':'1','PORT':'8000',
            'DATABASE_POOL_SIZE':'3','DATABASE_MAX_OVERFLOW':'2'}
        if any('\n' in value or '\r' in value for value in self.env.values()):
            raise ValueError('Multiline environment value refused')
        envfile=self.temp/'runtime.env'
        envfile.write_text(''.join(key+'='+value+'\n' for key,value in self.env.items()),encoding='utf-8')
        docker('create','--pull=never','--name',self.name,'--label','wefylabs.v6.workspace='+LABEL,
            '--label','wefylabs.v6.run='+self.run_id,'--network',self.network_id,'--network-alias','api','--dns','127.0.0.1',
            '--read-only','--tmpfs','/tmp:rw,nosuid,nodev,size=128m','--memory','768m','--cpus','1',
            '--cap-drop','ALL','--security-opt','no-new-privileges',
            '--env-file',str(envfile),self.image)
        self.observed['container_created']=True
        docker('start',self.name)
        info=json.loads(docker('inspect',self.name))[0]
        if any(info['NetworkSettings']['Ports'].values()):
            raise RuntimeError('Internal API must have no host-published ports')
        net=json.loads(docker('network','inspect',self.network_id))[0]
        expected={item['Id'] for item in self.services}|{info['Id']}
        configuration={'internal_network':net['Internal'],
            'only_owned_members':set(net['Containers'])==expected,
            'network_owner':net['Labels'].get('wefylabs.v6.run')==self.run_id,
            'api_only_owned_network':set(info['NetworkSettings']['Networks'])=={self.network_name},
            'readonly_root':info['HostConfig']['ReadonlyRootfs'],
            'nonroot':info['Config']['User']=='appuser',
            'only_tmpfs_no_host_mounts':not info['HostConfig'].get('Binds')
                and all(item.get('Type')=='tmpfs' and item.get('Destination')=='/tmp' for item in info['Mounts']),
            'default_image_command':info['Config']['Cmd']==['/app/entrypoint.sh']}
        self.observed['configuration_checks']=configuration
        if not all(configuration.values()):
            raise RuntimeError('Actual isolated runtime configuration differs')
        self.observed.update(internal_network_verified=True,only_owned_network_members=True,
            api_uses_only_internal_network=True,api_has_no_published_port=True,read_only_root=True,
            nonroot_user='appuser',no_host_mounts=True,default_image_command=info['Config']['Cmd'])
        # Internal bridges do not provide the needed host-published ingress on
        # this engine. Keep the API internal; a separate fixed-target relay has
        # the loopback binding and no application credentials or source mounts.
        proxy_id=docker('create','--pull=never','--name',self.proxy_name,
            '--label','wefylabs.v6.workspace='+LABEL,'--label','wefylabs.v6.run='+self.run_id,
            '--network','bridge','--dns','127.0.0.1','--read-only',
            '--tmpfs','/tmp:rw,nosuid,nodev,size=16m','--memory','128m','--cpus','0.25',
            '--cap-drop','ALL','--security-opt','no-new-privileges','--publish',
            '127.0.0.1:'+('' if self.relay_port is None else str(self.relay_port))+':8000',
            '--entrypoint','python',self.image,'-u','-c',PROXY)
        docker('network','connect',self.network_id,proxy_id)
        docker('start',self.proxy_name)
        proxy=json.loads(docker('inspect',proxy_id))[0]
        bindings=proxy['NetworkSettings']['Ports'].get('8000/tcp')
        if len(bindings or [])!=1 or bindings[0]['HostIp']!='127.0.0.1':
            raise RuntimeError('Relay must publish only on loopback')
        if self.relay_port is not None and int(bindings[0]['HostPort'])!=self.relay_port:
            raise RuntimeError('Relay port differs from the reserved test endpoint')
        if set(proxy['NetworkSettings']['Networks'])!={'bridge',self.network_name}:
            raise RuntimeError('Relay has unexpected networks')
        net=json.loads(docker('network','inspect',self.network_id))[0]
        if set(net['Containers'])!=expected|{proxy_id}:
            raise RuntimeError('Unexpected internal-network member after relay attachment')
        self.base_url='http://127.0.0.1:'+bindings[0]['HostPort']
        self.observed.update(loopback_relay_binding=True,relay_fixed_target='api:8000',
            relay_has_application_credentials=False,relay_networks=['bridge',self.network_name])
        deadline=time.monotonic()+60
        with httpx.Client(trust_env=False,timeout=5) as client:
            while time.monotonic()<deadline:
                state=json.loads(docker('inspect',self.name))[0]['State']
                if not state['Running']:
                    self.observed.update(exit_code=state['ExitCode'],oom_killed=state['OOMKilled'])
                    raise RuntimeError('API exited during normal entrypoint startup')
                try:
                    response=client.get(self.base_url+'/health/readiness')
                    if response.status_code==200:
                        body=response.json()
                        if body.get('database')=='ok' and body.get('cache')=='ok':
                            self.observed['readiness']=body
                            return self
                except httpx.HTTPError:
                    pass
                time.sleep(.5)
        raise RuntimeError('Actual local API readiness deadline exceeded')

    def diagnostic(self):
        try:
            process=subprocess.run(['docker','logs','--tail','40',self.name],env=clean_environment(),
                capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=15)
            text=process.stdout+process.stderr
        except Exception:return 'Owned API log unavailable'
        # Never export raw runtime URLs, signing keys or service passwords.
        for key in ['DATABASE_URL','REDIS_URL','SECRET_KEY','SUPABASE_JWT_SECRET']:
            if self.env.get(key):text=text.replace(self.env[key],'<redacted>')
        text=re.sub(r'(?:postgresql(?:\+asyncpg)?|redis)://[^\s]+','<redacted-service-url>',text)
        return text[-3000:]

    def stop(self):
        proxy_removed,proxy_error=cleanup_owned_container(self.proxy_name,self.run_id)
        self.cleanup['relay_container_removed']=proxy_removed
        if proxy_error:self.cleanup['relay_error']=proxy_error
        removed,error=cleanup_owned_container(self.name,self.run_id)
        self.cleanup['api_container_removed']=removed
        if error:self.cleanup['container_error']=error
        network_removed=self.network_id is None
        if removed and proxy_removed and self.network_id:
            try:
                net=json.loads(docker('network','inspect',self.network_id))[0]
                if (net['Labels'].get('wefylabs.v6.workspace')!=LABEL
                        or net['Labels'].get('wefylabs.v6.run')!=self.run_id
                        or not set(net['Containers']).issubset(set(self.attached))):
                    raise RuntimeError('Network ownership or members changed')
                for identity in self.attached:
                    current=json.loads(docker('inspect',identity))[0]
                    if current['Config']['Labels'].get('wefylabs.v6.workspace')!=LABEL:
                        raise RuntimeError('Service ownership changed')
                    if identity in net['Containers']:
                        docker('network','disconnect',self.network_id,identity)
                remaining=json.loads(docker('network','inspect',self.network_id))[0]
                if remaining['Containers']:raise RuntimeError('Network still has members')
                docker('network','rm',self.network_id)
                network_removed=not docker('network','ls','--filter','id='+self.network_id,'--format','{{.ID}}')
            except Exception as exception:
                self.cleanup['network_error_type']=type(exception).__name__
        self.cleanup['owned_network_removed']=network_removed
        if removed and proxy_removed and network_removed and self.temp:
            target=self.temp.resolve()
            marker={'workspace':str(ROOT.resolve()),'run_id':self.run_id}
            if (target.parent==Path(tempfile.gettempdir()).resolve()
                    and target.name.startswith('wefylabs-v6-preview-api-')
                    and json.loads((target/'owner.json').read_text(encoding='utf-8'))==marker):
                shutil.rmtree(target)
                self.cleanup['private_temp_removed']=not target.exists()
            else:self.cleanup['private_temp_removed']=False
        else:self.cleanup['private_temp_removed']=self.temp is None
        self.cleanup['existing_services_preserved']=all(
            json.loads(docker('inspect',item['Id']))[0]['State']['Running'] for item in self.services)
        self.cleanup['successful']=all(self.cleanup.get(key) is True for key in
            ['api_container_removed','relay_container_removed','owned_network_removed','private_temp_removed','existing_services_preserved'])
        return self.cleanup
