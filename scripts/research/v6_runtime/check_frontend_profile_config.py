"""Fresh Node configuration checks with clean synthetic environment only."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts/launch'))
from safe_runtime import clean_environment


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--label',required=True);args=parser.parse_args()
    if not args.label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    output=ROOT/'docs/launch/evidence'/(args.label+'.json')
    if output.exists():parser.error('Retain prior evidence; use a fresh label')
    cases=[('production_default',{'NODE_ENV':'production'},'recovery_preview'),
        ('development_default',{'NODE_ENV':'development'},'legacy_development'),
        ('development_preview',{'NODE_ENV':'development','APPLICATION_PROFILE':'recovery_preview'},'recovery_preview'),
        ('deployed_broad',{'NODE_ENV':'production','APPLICATION_PROFILE':'legacy_development'},None),
        ('staging_broad',{'NODE_ENV':'development','ENV':'staging','APPLICATION_PROFILE':'legacy_development'},None),
        ('unknown',{'NODE_ENV':'production','APPLICATION_PROFILE':'unknown'},None),
        ('empty',{'NODE_ENV':'production','APPLICATION_PROFILE':''},None),
        ('disagreement',{'NODE_ENV':'production','APPLICATION_PROFILE':'legacy_development','NEXT_PUBLIC_APPLICATION_PROFILE':'recovery_preview'},None)]
    code="try{const config=require('./next.config.js');process.stdout.write(JSON.stringify({profile:config.env.NEXT_PUBLIC_APPLICATION_PROFILE}));}catch(error){process.stdout.write(JSON.stringify({error_type:error.constructor.name}));process.exitCode=2;}"
    hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['apps/web/next.config.js','apps/web/src/lib/frontend-profile.cjs']}
    results=[]
    for name,values,expected in cases:
        env=clean_environment()
        for key in ['NODE_ENV','ENV','APPLICATION_PROFILE','NEXT_PUBLIC_APPLICATION_PROFILE']:env.pop(key,None)
        process=subprocess.run([shutil.which('node'),'-e',code],cwd=ROOT/'apps/web',env={**env,**values},capture_output=True,text=True,encoding='utf-8',timeout=15)
        data=json.loads(process.stdout)
        passed=(process.returncode==2 and data.get('error_type')=='Error') if expected is None else (process.returncode==0 and data.get('profile')==expected)
        results.append({'case':name,'expected':expected or 'REJECT','exit_code':process.returncode,'successful':passed})
    unchanged=all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==value for name,value in hashes.items())
    result={'successful':all(item['successful'] for item in results) and unchanged,'cases':results,'source_hashes':hashes,'source_unchanged':unchanged,
        'scope':'Fresh Node Next configuration imports with clean synthetic environment. No server, handler, backend/provider or deployment acceptance.'}
    output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps({'successful':result['successful'],'cases':len(results),'evidence':output.name}))
    return 0 if result['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
