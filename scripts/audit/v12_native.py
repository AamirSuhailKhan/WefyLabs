"""Run the V11 PostgreSQL skips against a new loopback-only synthetic restore."""
import hashlib
import json
import re
import secrets
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/launch'))
from local_services import POSTGRES_IMAGE, LABEL
from owned_process import run_owned
from safe_runtime import clean_environment

OUT = ROOT/'docs/neon/evidence'
DB = 'wefylabs_master_test'


def docker(*args, env=None, timeout=90):
    return subprocess.run(['docker', *args], check=True, capture_output=True, timeout=timeout,
                          env=env or clean_environment(), text=True).stdout.strip()


def selected():
    source = ROOT/'docs/launch/evidence/v11-bounded-serial.json'
    for row in json.loads(source.read_text())['result']['skipped_test_reasons']:
        module = row['class'].split('.')[-1]
        if (module.startswith('test_master_native_') and not module.endswith('_worker')
                and module != 'test_master_native_document_security') or module in {
            'test_master_vector_boundaries', 'test_master_transaction_boundaries',
            'test_database_bootstrap_and_migrations', 'test_true_pg_concurrency_race',
            'test_concurrent_invitation_acceptance', 'test_invitation_security',
            'test_exhaustive_domain_multitenancy', 'test_lead_count_correctness',
            'test_extended_core_security_boundaries'
        }:
            if not re.fullmatch(r'test_\w+', module) or not re.fullmatch(r'test_[\w\[\]-]+', row['name']):
                raise ValueError('Unexpected test selector')
            yield 'apps/api/tests/'+module+'.py::'+row['name']


def main(label):
    if not re.fullmatch('v12-[a-z0-9-]+', label) or list(OUT.glob(label+'.*')):
        raise ValueError('Use a fresh evidence label')
    info = json.loads((OUT/'v12-rehearsal-result.json').read_text())
    if info['status'] != 'PASS' or not re.fullmatch('neon_rehearsal_[0-9a-f]{32}', info['source_database']):
        raise ValueError('Unverified restore source')
    dump = ROOT/'backups/neon'/(info['source_database']+'.dump')
    if hashlib.sha256(dump.read_bytes()).hexdigest() != info['dump_sha256']:
        raise ValueError('Dump changed')
    run = uuid.uuid4().hex
    password = secrets.token_hex(32)
    env = clean_environment() | {'POSTGRES_PASSWORD': password}
    selection = [test for test in selected()
                 if ('test_database_bootstrap_and_migrations.py' in test) == ('bootstrap' in label)]
    state = {'run':run, 'dump':info['dump_sha256'], 'selection':selection, 'status':'STARTING'}
    result = OUT/(label+'.json')
    result.write_text(json.dumps(state,indent=2))
    cid = docker('create','--pull=never','--label','wefylabs.v6.workspace='+LABEL,
                 '--label','wefylabs.v12.run='+run,'--publish','127.0.0.1:55432:5432',
                 '--memory','768m','--cpus','2','-e','POSTGRES_PASSWORD','-e','POSTGRES_DB='+DB,
                 '-e','POSTGRES_USER=v12_test',POSTGRES_IMAGE.split('@')[-1],env=env)
    try:
        docker('start',cid)
        if docker('port',cid,'5432/tcp') != '127.0.0.1:55432':
            raise RuntimeError('Loopback binding mismatch')
        for _ in range(60):
            try:
                docker('exec',cid,'pg_isready','-h','127.0.0.1','-U','v12_test','-d',DB)
                break
            except subprocess.CalledProcessError:
                time.sleep(1)
        else:
            raise RuntimeError('PostgreSQL not ready')
        docker('cp',str(dump),cid+':/tmp/synthetic.dump')
        docker('exec',cid,'pg_restore','--exit-on-error','--no-owner','-U','v12_test',
               '-d',DB,'/tmp/synthetic.dump',timeout=240)
        revision = docker('exec',cid,'psql','-U','v12_test','-d',DB,'-Atc',
                          'select version_num from alembic_version')
        if revision != info['migration_head']:
            raise RuntimeError('Migration mismatch')
        state.update(status='RUNNING', revision=revision)
        with tempfile.TemporaryDirectory(prefix='v12-native-') as folder:
            temp = Path(folder)
            (temp/'empty.env').touch()
            (temp/'sitecustomize.py').write_text(
                'import sys\nsys.path.insert(0,'+repr(str(ROOT/'scripts/launch'))+')\n'
                'from safe_runtime import install_guard\ninstall_guard()\n')
            url = 'postgresql+asyncpg://v12_test:'+password+'@127.0.0.1:55432/'+DB
            child = clean_environment() | dict(DATABASE_URL=url,
                DATABASE_USE_NULLPOOL='true', ENV_FILE=str(temp/'empty.env'), PYTHONPATH=folder)
            with (temp/'run.log').open('w',encoding='utf-8') as log:
                state['process'] = run_owned([sys.executable,str(ROOT/'scripts/neon/verify.py'),
                    '--child','--label',label,*state['selection']],cwd=folder,env=child,
                    stdout=log,timeout_seconds=1200)
            for path in [temp/'run.log',OUT/(label+'.xml')]:
                if path.exists():
                    (OUT/path.with_stem(label).name).write_bytes(
                        path.read_bytes().replace(password.encode(),b'[redacted]'))
            state['status'] = 'PASS' if (state['process']['exit_code']==0 and
                state['process']['owned_process_cleanup_verified'] and (OUT/(label+'.xml')).is_file()) else 'FAIL'
    finally:
        labels = json.loads(docker('inspect','--format','{{json .Config.Labels}}',cid))
        if labels.get('wefylabs.v12.run')!=run or labels.get('wefylabs.v6.workspace')!=LABEL:
            raise RuntimeError('Refuse cleanup on identity mismatch')
        state['removed'] = docker('rm','-fv',cid)==cid
        result.write_text(json.dumps(state,indent=2))
    print(state['status'],len(state['selection']),state['removed'])
    return int(state['status']!='PASS' or not state['removed'])


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1]))
