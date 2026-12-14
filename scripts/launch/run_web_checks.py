"""Frozen frontend checks, excluding local environment files and inherited keys."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from evidence_source import source_identity
from safe_runtime import clean_environment

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'docs/launch/evidence'


def snapshot_web(destination, *, link_modules=True):
    extra=subprocess.check_output(['git','ls-files','--others','--exclude-standard','apps/web/src'],cwd=ROOT,text=True).splitlines()
    names=subprocess.check_output(['git','ls-files','-z','apps/web'],cwd=ROOT).decode().rstrip('\0').split('\0')
    # Pick up new specs in the frozen test run without including local env files.
    specs = subprocess.check_output(
        ['git','ls-files','--others','--exclude-standard','-z','apps/web/tests'], cwd=ROOT
    ).decode().split('\0')
    names += [name for name in specs if name.endswith('.spec.ts') and not (ROOT/name).is_symlink()]
    # Read-only inclusion prevents concurrent source additions from being omitted
    # without staging or committing someone else's work. Never copy env/key/data
    # files; only browser source/assets under src are eligible here.
    names += [name for name in extra if Path(name).suffix.lower() in {'.ts','.tsx','.js','.jsx','.css','.svg','.json','.mjs','.html'}]
    (destination).mkdir(parents=True,exist_ok=True)
    (destination/'.v6-source-files.json').write_text(json.dumps(sorted(set(names))),encoding='utf-8')
    for name in names:
        original=ROOT/name
        if not original.is_file() or original.name.startswith('.env') or original.suffix == '.tsbuildinfo':
            continue
        target=destination/name;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(original,target)
    web=destination/'apps/web'
    modules=web/'node_modules'
    if not link_modules:
        return web,modules,None
    installed=(ROOT/'apps/web/node_modules').resolve()
    if os.name == 'nt':
        # Creation only: the junction reuses installed dependencies without
        # copying credentials or local project .env files into the snapshot.
        subprocess.run(['cmd','/c','mklink','/J',str(modules),str(installed)],check=True,capture_output=True)
    else:
        modules.symlink_to(installed,target_is_directory=True)
    return web,modules,installed


def install_locked_web(web, log):
    # Next standalone tracing tries to recreate a dependency junction as a
    # symlink on Windows. Use real files in the disposable snapshot instead.
    if os.path.lexists(web/'node_modules') or (web/'.npmrc').exists():
        raise RuntimeError('Expected a clean web snapshot')
    config=web.parents[1]/'empty.npmrc'
    config.touch(exist_ok=False)
    env=clean_environment() | {'NPM_CONFIG_USERCONFIG':str(config),
        'NPM_CONFIG_REGISTRY':'https://registry.npmjs.org/'}
    subprocess.run([shutil.which('npm.cmd' if os.name=='nt' else 'npm'),
                    'ci','--ignore-scripts','--prefer-offline','--no-audit','--no-fund'],
                   cwd=web,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=600,check=True)


def verify_standalone(web, build_log):
    bundle=web/'.next/standalone'
    if ('Failed to copy traced files' in build_log or
        not (bundle/'apps/web/server.js').is_file() or
        not any((root/'node_modules/next/package.json').is_file()
                for root in (bundle,bundle/'apps/web'))):
        raise RuntimeError('Incomplete standalone web package')


def detach_modules(modules,installed):
    if modules.resolve() != installed:
        raise RuntimeError('Dependency link target changed; refuse cleanup.')
    if os.name == 'nt':
        if not os.path.isjunction(modules):
            raise RuntimeError('Expected only the created dependency junction.')
        os.rmdir(modules)  # Remove this junction only; never recursively touch its target.
    else:
        modules.unlink()


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label',required=True)
    parser.add_argument('checks',nargs='*',default=['typecheck','test','lint','build'])
    args=parser.parse_args()
    if not args.label.replace('-','').replace('_','').isalnum() or any(check not in {'typecheck','test','lint','build'} for check in args.checks):
        parser.error('Invalid evidence label or check.')
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-web-') as temp:
        source=Path(temp)/'source'
        web,_,_=snapshot_web(source,link_modules=False)
        with (OUT/f'{args.label}-install.log').open('w',encoding='utf-8') as log:
            install_locked_web(web,log)
        identity=source_identity(source)
        env=dict(clean_environment(),NEXT_TELEMETRY_DISABLED='1',NEXT_PUBLIC_API_URL='http://127.0.0.1:8000/api/v1',
            BACKEND_INTERNAL_URL='http://127.0.0.1:8000/api/v1')
        results=[]
        for check in args.checks:
            started=time.monotonic()
            with (OUT/f'{args.label}-{check}.log').open('w',encoding='utf-8') as log:
                result=subprocess.run([shutil.which('npm.cmd' if os.name == 'nt' else 'npm'),'run',check],
                    cwd=web,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=900,check=False)
            if check=='build' and result.returncode==0:
                verify_standalone(web,(OUT/f'{args.label}-build.log').read_text(encoding='utf-8'))
            results.append({'command':['npm','run',check],'exit_code':result.returncode,
                'duration_seconds':round(time.monotonic()-started,2)})
            print(f'{check}: exit{result.returncode}',flush=True)
        metadata={**identity,'checks':results,'scope':'Frozen frontend, npm ci without lifecycle scripts, local env files excluded',
            'browser_e2e':'NOT INCLUDED','successful':all(row['exit_code']==0 for row in results)}
        (OUT/f'{args.label}.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
        print(json.dumps(metadata,indent=2))
        return 0 if metadata['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
