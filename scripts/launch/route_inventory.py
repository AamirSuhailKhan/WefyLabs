"""Read-only mounted API/dependency inventory with no inherited app secrets."""
import argparse
import collections
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from evidence_source import source_identity
from safe_runtime import clean_environment,install_guard

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'docs/launch/evidence'


def callable_name(value):
    if value is None:return None
    return getattr(value,'__module__',type(value).__module__)+'.'+getattr(value,'__qualname__',type(value).__qualname__)


def collect():
    install_guard();sys.path.insert(0,str(ROOT/'apps/api'))
    import fastapi
    from app.main import app
    from fastapi.routing import iter_route_contexts
    rows=[]
    def dependencies(dependant,seen=None):
        seen=set() if seen is None else seen
        result=[]
        for child in getattr(dependant,'dependencies',[]):
            if id(child) in seen:continue
            seen.add(id(child));name=callable_name(child.call)
            if name:result.append(name)
            result+=dependencies(child,seen)
        return sorted(set(result))
    # FastAPI0.139 stores lazy included routers. Context iteration supplies the
    # actual mounted prefixes and inherited dependencies rather than silently
    # inventorying only the top-level health/docs routes.
    for order,route in enumerate(iter_route_contexts(app.routes)):
        if not route.methods:continue
        endpoint=getattr(route,'endpoint',None)
        code=getattr(endpoint,'__code__',None)
        location=None
        if code:
            try:location=str(Path(code.co_filename).resolve().relative_to(ROOT)).replace('\\','/')+':'+str(code.co_firstlineno)
            except ValueError:location=callable_name(endpoint)
        for method in sorted(route.methods or []):
            rows.append({'order':order,'method':method,'path':route.path,'endpoint':callable_name(endpoint),
                'source':location,'dependencies':dependencies(getattr(route,'dependant',None)),
                'include_in_schema':getattr(route,'include_in_schema',None)})
    grouped=collections.defaultdict(list)
    for row in rows:grouped[row['method']+' '+row['path']].append(row)
    duplicates={key:value for key,value in grouped.items() if len(value)>1}
    required=['GET /api/v1/recovery/queue','POST /api/v1/calendar/book','POST /api/v1/recovery/imports']
    if any(key not in grouped for key in required):raise RuntimeError('Mounted core routes were omitted; inventory is incomplete.')
    result={**source_identity(),'fastapi_version':fastapi.__version__,'route_method_count':len(rows),'distinct_method_paths':len(grouped),
        'duplicate_method_paths':duplicates,'routes':rows,
        'scope':'Actual imported app route order/dependency graph; application lifespan not run; external Python sockets denied',
        'limits':['Dependency presence is not proof of authorization or tenant correctness.',
                  'Missing auth-named dependency is not by itself proof of public access; middleware and internal checks require runtime audit.',
                  'First registered matching route normally wins; overlapping parameter/static routes need separate analysis.']}
    (OUT/'mounted-route-inventory.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({'route_method_count':len(rows),'distinct_method_paths':len(grouped),
        'duplicate_method_paths':{key:[row['endpoint'] for row in value] for key,value in duplicates.items()}},indent=2))


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--child',action='store_true');args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    if args.child:collect();return
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-routes-') as temp:
        empty=Path(temp)/'empty.env';empty.write_text('',encoding='utf-8')
        result=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--child'],cwd=temp,
            env=dict(clean_environment(),ENV_FILE=str(empty)),capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120,check=False)
        (OUT/'mounted-route-inventory.log').write_text(result.stdout+result.stderr,encoding='utf-8')
        print(result.stdout)
        if result.returncode:print('Route inventory failed; inspect its ignored local log.')
        raise SystemExit(result.returncode)


if __name__=='__main__':main()
