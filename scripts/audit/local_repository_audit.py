"""Read-only source inventory and isolated, durable local audit command runner.

Does not read private .env contents, provision providers, or deploy anything.
Run from the repository root. Output is retained under docs/audit/local-20261207.
"""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/audit/local-20261207'
sys.path.insert(0, str(ROOT / 'scripts/launch'))
from safe_runtime import clean_environment
from owned_process import run_owned


def now():
    return datetime.now(timezone.utc).isoformat()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True, encoding='utf-8').strip()


def write(name, value):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def baseline():
    if (OUT / 'baseline.json').exists():
        raise SystemExit('Baseline already retained; refusing overwrite.')
    # The new audit script is the only mutation after the clean baseline was
    # inspected interactively. Preserve that distinction in the durable record.
    tracked = git('ls-files', '-z').split('\0')
    locks = [p for p in tracked if Path(p).name in {
        'package-lock.json', 'requirements.lock.txt', 'requirements-test.txt'}]
    data = dict(id='BASELINE-001', timestamp=now(), root=str(ROOT),
                head=git('rev-parse', 'HEAD'), branch=git('branch', '--show-current'),
                initial_status='clean; verified before audit helper creation',
                pre_existing_changes=[], status_at_capture=git('status', '--porcelain=v1', '--untracked-files=all'),
                diff=git('diff'), staged_diff=git('diff', '--cached'),
                remotes=re.sub(r'://[^/@\s]+@', '://[REDACTED]@', git('remote', '-v')),
                os=platform.platform(), architecture=platform.machine(), python=sys.version,
                disk_free_bytes=shutil.disk_usage(ROOT).free,
                locks={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in locks},
                private_file_names=[str(p.relative_to(ROOT)) for base in [ROOT, ROOT/'apps/api', ROOT/'apps/web']
                                    for p in base.glob('.env*') if p.is_file() and 'example' not in p.name],
                generated=['node_modules', 'apps/web/.next', 'apps/api/.venv', 'dist', '__pycache__', 'scratch'],
                historical=['backups', '.wefy-ultra-frontend-backup-20261109-142827', 'PHASE*', 'PART_*'],
                entrypoints=['apps/web/src/app/layout.tsx','apps/api/app/main.py','apps/api/entrypoint.sh'],
                configuration=['docker-compose.yml','apps/api/docker-compose.yml','turbo.json','apps/api/pyproject.toml'],
                ci=[p for p in tracked if p.startswith('.github/workflows/')],
                invariants='Local synthetic only; preserve recovery_preview, consent defaults, booking and worker/provider denial.')
    write('baseline.json', data)
    for name in ['audit-ledger.md','test-runs.md','architecture-map.md','dependency-map.md',
                 'browser-runs.md','database-checks.md','remaining-blockers.md','change-log.md']:
        (OUT/name).write_text('# '+name.removesuffix('.md').replace('-',' ').title()+'\n\n'
            +'BASELINE-001: clean da43e76; local implementation audit begun 7 December 2026 (Asia/Calcutta).\n'
            +'Current results are pending; historical reports are not current verification.\n', encoding='utf-8')
    for name in ['defects.json','verification-matrix.json','surface-inventory.json']:
        write(name, [])
    (OUT/'commands.log').write_text('BASELINE-001: read-only discovery, git status/diffs/HEAD/branch, manifests, contracts and tool versions.\n',encoding='utf-8')
    print(json.dumps({'baseline':'BASELINE-001','head':data['head'],'pre_existing_changes':[]}))


def inventory():
    paths = git('ls-files', '-z').split('\0')
    rows = []
    def add(kind, path, symbol, **extra):
        rows.append(dict(id=f'SURFACE-{len(rows)+1:05}', kind=kind, source=path, symbol=symbol,
                         runtime_verification='UNKNOWN', **extra))
    failures=[]
    for name in paths:
        path=ROOT/name
        if not path.is_file(): continue
        if name.startswith('apps/web/src/') and path.suffix in {'.ts','.tsx'}:
            text=path.read_text(encoding='utf-8-sig')
            if name.startswith('apps/web/src/app/') and path.stem in {'page','layout','route','loading','error','not-found'}:
                url='/'+'/'.join(p for p in Path(name).parts[4:-1] if not p.startswith('('))
                add('frontend_'+path.stem,name,url,
                    access='preview candidates: /login, /dashboard/recovery/**, /visit-response; other access requires profile gate review',
                    api_references=sorted(set(re.findall(r"['\"`](/(?:api/v1|recovery|auth|calendar)[^'\"`\s]*)",text))),
                    controls={tag:len(re.findall(r'<'+tag+r'\b',text)) for tag in ['button','input','select','textarea','a','Link']})
        if name.startswith('apps/api/app/') and path.suffix=='.py':
            try: tree=ast.parse(path.read_text(encoding='utf-8-sig'))
            except (SyntaxError,UnicodeError) as e: failures.append({'source':name,'error':type(e).__name__});continue
            if any(part in Path(name).parts for part in ('tests','__pycache__')): continue
            for node in ast.walk(tree):
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    decorators=[ast.unparse(d) for d in node.decorator_list]
                    for d in decorators:
                        if re.search(r'\.(get|post|put|patch|delete|options|head|websocket)\(',d):
                            add('api_route_declaration',name,node.name,line=node.lineno,decorator=d,
                                availability='declaration only; mounted exact route/profile inventory is authoritative')
                    if '/services/' in name or '/service/' in name or name.endswith('_service.py'):
                        if not node.name.startswith('_'): add('service_function',name,node.name,line=node.lineno)
                    if any('task' in d for d in decorators):add('job',name,node.name,line=node.lineno,decorators=decorators)
                if isinstance(node,ast.ClassDef):
                    table=next((n.value.value for n in node.body if isinstance(n,ast.Assign)
                        and any(isinstance(t,ast.Name) and t.id=='__tablename__' for t in n.targets)
                        and isinstance(n.value,ast.Constant)),None)
                    if table:
                        add('database_model',name,node.name,line=node.lineno,table=table,
                            declarations=[ast.unparse(n) for n in node.body if isinstance(n,(ast.Assign,ast.AnnAssign))])
                    if any(p in name for p in ['/providers/','/adapters/','/integrations/']):
                        add('integration_class',name,node.name,line=node.lineno,availability='not proof of live activation')
        if name.startswith('apps/api/alembic/versions/') and path.suffix=='.py':
            text=path.read_text(encoding='utf-8-sig')
            add('migration',name,path.stem,revisions=re.findall(r'^(?:revision|down_revision)\s*(?::[^=]+)?=\s*(.+)',text,re.M))
        if name.startswith('.github/workflows/'):add('ci',name,path.name)
    for name in ['apps/api/app/config.py','apps/api/app/infrastructure/security/recovery_profile.py','apps/web/src/lib/application-profile.ts']:
        if (ROOT/name).exists():
            text=(ROOT/name).read_text(encoding='utf-8-sig')
            add('configuration',name,'named settings',names=sorted(set(re.findall(r'^\s{0,4}([A-Z][A-Z_0-9]{2,})\s*(?::|=)',text,re.M))))
    write('surface-inventory.json',dict(generated=now(),basis='tracked current source; static declarations are not runtime acceptance',
                                       surfaces=rows,parse_failures=failures))
    counts={kind:sum(r['kind']==kind for r in rows) for kind in sorted({r['kind'] for r in rows})}
    write('inventory-summary.json',counts)
    print(json.dumps(counts))


def run(args):
    if not re.fullmatch(r'[\w-]+',args.label):raise SystemExit('Invalid label')
    destination=OUT/(args.label+'.json')
    if destination.exists():raise SystemExit('Use a fresh label; evidence is never overwritten.')
    command=args.command
    if command and command[0]=='--': command=command[1:]
    cwd=(ROOT/args.cwd).resolve()
    if not cwd.is_relative_to(ROOT):raise SystemExit('cwd must remain in workspace')
    meta=dict(label=args.label,command=command,cwd=str(cwd),started=now(),status='RUNNING',
              environment='allowlisted OS variables + synthetic testing settings; inherited app keys removed')
    write(destination.name,meta)
    with (OUT/'commands.log').open('a',encoding='utf-8') as log:log.write(json.dumps(meta)+'\n')
    start=time.monotonic()
    with (OUT/(args.label+'.log')).open('w',encoding='utf-8') as stream:
        try:
            result=run_owned(command,cwd=cwd,env=clean_environment(),stdout=stream,timeout_seconds=args.timeout)
            meta.update(result)
            meta['status']='BLOCKED' if result['parent_timed_out'] else 'PASS' if result['exit_code']==0 and result['owned_process_cleanup_verified'] else 'FAIL'
            if result['parent_timed_out']:
                meta.update(exit_code=124,blocker='command deadline; owned process cleanup recorded')
        except subprocess.TimeoutExpired:
            meta.update(exit_code=124,status='BLOCKED',blocker='command deadline')
    meta.update(finished=now(),duration_seconds=round(time.monotonic()-start,2),artifact=args.label+'.log')
    write(destination.name,meta)
    with (OUT/'test-runs.md').open('a',encoding='utf-8') as stream:
        stream.write('\n- '+args.label+': '+meta['status']+'; exit '+str(meta['exit_code'])+'; '+str(meta['duration_seconds'])+'s; see '+args.label+'.log\n')
    print(json.dumps(meta))
    raise SystemExit(meta['exit_code'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='mode',required=True)
    sub.add_parser('baseline');sub.add_parser('inventory')
    cmd=sub.add_parser('run');cmd.add_argument('--label',required=True);cmd.add_argument('--cwd',default='.')
    cmd.add_argument('--timeout',type=int,default=2400);cmd.add_argument('command',nargs=argparse.REMAINDER)
    args=parser.parse_args()
    {'baseline':baseline,'inventory':inventory,'run':lambda:run(args)}[args.mode]()
