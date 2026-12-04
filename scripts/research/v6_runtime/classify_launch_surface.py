"""Freeze and inventory launch candidates; classification never activates a route."""
import argparse
import collections
import hashlib
import json
import re
import sys
import tempfile
import uuid
from pathlib import Path


def endpoint_name(value):
    return getattr(value,'__module__',type(value).__module__)+'.'+getattr(value,'__qualname__',type(value).__qualname__)


def collect(source,output):
    sys.path.insert(0,str(source/'scripts/launch'))
    from safe_runtime import install_guard
    install_guard()
    sys.path.insert(0,str(source/'apps/api'))
    import fastapi
    from fastapi.routing import iter_route_contexts
    from starlette.routing import compile_path
    from app.main import app
    from dataclasses import asdict
    profile=getattr(app.state,'application_profile','UNSPECIFIED')
    operations=tuple(getattr(app.state,'recovery_preview_operations',()))
    support={
        'app.modules.auth.router','app.modules.auth.invitations_router','app.routers.brokers',
        'app.modules.sales_action.router','app.modules.calendar.router','app.modules.calendar.visit_evidence',
        'app.modules.property_recommendation.router','app.modules.lead_qualification.router',
        'app.modules.onboarding.router',
    }
    def dependencies(value,seen=None):
        seen=set() if seen is None else seen
        result=set()
        for child in getattr(value,'dependencies',[]):
            if id(child) in seen:continue
            seen.add(id(child));result.add(endpoint_name(child.call));result.update(dependencies(child,seen))
        return sorted(result)
    rows=[];patterns={};non_http=[]
    for order,route in enumerate(iter_route_contexts(app.routes)):
        if not route.methods:
            non_http.append({'order':order,'path':route.path,
                'endpoint':endpoint_name(getattr(route,'endpoint',None)),'shipping_accepted':False})
            continue
        name=endpoint_name(getattr(route,'endpoint',None));module=name.rsplit('.',1)[0]
        category=('RECOVERY_CORE_REVIEW_REQUIRED' if module=='app.modules.follow_up.recovery_router'
            else 'SUPPORT_REVIEW_REQUIRED' if module in support or '/health' in route.path
            else 'OUTSIDE_SELECTED_RECOVERY_SCOPE')
        patterns.setdefault(route.path,compile_path(route.path)[0])
        for method in sorted(route.methods):
            included=any(item.method==method and item.path==route.path and item.endpoint==name for item in operations)
            rows.append({'order':order,'method':method,'path':route.path,'endpoint':name,
                'dependencies':dependencies(getattr(route,'dependant',None)),
                'include_in_schema':getattr(route,'include_in_schema',None),'classification':category,
                'preview_included':included,
                'shipping_accepted':False,'acceptance_evidence':None})
    groups=collections.defaultdict(list)
    for index,row in enumerate(rows):
        # One representative URL is an overlap observation, not universal proof.
        sample=re.sub(r'\{[^}]+\}','11111111-1111-4111-8111-111111111111',row['path'])
        first=next((i for i,prior in enumerate(rows[:index+1])
            if prior['method']==row['method'] and patterns[prior['path']].fullmatch(sample)),None)
        row['representative_path']=sample
        row['representative_first_match_row']=first
        row['representative_shadowed']=first is not None and first!=index
        groups[row['method']+' '+row['path']].append(index)
    required={'GET /api/v1/recovery/queue','POST /api/v1/recovery/imports','POST /api/v1/calendar/book'}
    if not required<=groups.keys():raise RuntimeError('Required mounted core/support routes are missing')
    if not rows or any(row['shipping_accepted'] for row in rows):raise RuntimeError('Inventory cannot activate routes')
    result={'fastapi_version':fastapi.__version__,'route_method_count':len(rows),
        'application_profile':profile,'preview_operations':[asdict(item) for item in operations],
        'preview_included_method_count':sum(row['preview_included'] for row in rows),
        'distinct_method_paths':len(groups),'classification_counts':dict(collections.Counter(row['classification'] for row in rows)),
        'duplicate_method_paths':{key:value for key,value in groups.items() if len(value)>1},'routes':rows,
        'non_http_route_contexts':non_http,
        'scope':'Frozen imported HTTP registry/dependencies; lifespan and handlers not run; Python external socket/DNS denial',
        'limits':['Candidate classification is not safety, authorization, functionality or shipping acceptance.',
            'All shipping_accepted values remain false; profile inclusion is not live release acceptance.',
            'The selected profile is installed during isolated app import; registry extraction does not certify gate behavior.',
            'Imported-module side effects are not universally traced.',
            'Dependency names do not prove current membership/resource authority.',
            'Representative URL overlaps do not prove routing for every parameter value, method or middleware.',
            'Non-HTTP contexts are listed separately; websocket/mount handling, lifespan additions and workers require separate review.',
            'Outside-product classification does not declare a legacy feature broken or authorize removing its data.']}
    output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label');parser.add_argument('--child',nargs=2,metavar=('SOURCE','OUTPUT'))
    parser.add_argument('--profile',choices=['legacy_development','recovery_preview'])
    args=parser.parse_args()
    if args.child:
        collect(Path(args.child[0]),Path(args.child[1]));return 0
    if not args.label or not args.label.replace('-','').replace('_','').isalnum():parser.error('Fresh alphanumeric label required')
    root=Path(__file__).resolve().parents[3]
    sys.path.insert(0,str(root/'scripts/launch'))
    from evidence_source import source_identity
    from owned_process import run_owned
    from run_tests import cleanup_workdir
    from safe_runtime import clean_environment
    from run_container_checks import freeze
    evidence=root/'docs/launch/evidence';target=evidence/(args.label+'.json')
    if any(evidence.glob(args.label+'*')):parser.error('Retain prior evidence; use a fresh label')
    run_id=uuid.uuid4().hex
    folder=Path(tempfile.mkdtemp(prefix='wefylabs-v6-tests-')).resolve()
    (folder/'owner.json').write_text(json.dumps({'workspace':str(root.resolve()),'run_id':run_id}),encoding='utf-8')
    invocation=evidence/(args.label+'-invocation.json');state={'execution_status':'PREPARING','source_before':source_identity(),
        'run_id':run_id,'harness_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    invocation.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
    process=None
    try:
        source=folder/'source';digest,count=freeze(source,'backend')
        manifest=evidence/(args.label+'-source-manifest.json')
        manifest.write_bytes((source/'source-manifest.json').read_bytes())
        empty=folder/'empty.env';empty.write_text('',encoding='utf-8')
        env=dict(clean_environment(),ENV_FILE=str(empty))
        if args.profile:env['APPLICATION_PROFILE']=args.profile
        state.update(execution_status='RUNNING',manifest_sha256=digest,manifest_files=count)
        invocation.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
        with (evidence/(args.label+'.log')).open('w',encoding='utf-8') as log:
            process=run_owned([sys.executable,str(Path(__file__).resolve()),'--child',str(source),str(folder/'result.json')],
                cwd=source/'apps/api',env=env,stdout=log,timeout_seconds=180)
        if process['exit_code']!=0:raise RuntimeError('Inventory child failed; inspect the retained local log')
        result=json.loads((folder/'result.json').read_text(encoding='utf-8'))
        target.write_text(json.dumps({**state,**result},indent=2)+'\n',encoding='utf-8')
    except Exception as error:
        state['error_type']=type(error).__name__
    finally:
        cleanup,refs=cleanup_workdir(folder,run_id,bool(process and process['owned_process_cleanup_verified']))
        state.update(process=process,source_after=source_identity(),temporary_source_cleanup=cleanup,source_cleanup_processes=refs)
        state['successful']=bool(target.exists() and not state.get('error_type') and process
            and process['exit_code']==0 and cleanup=='REMOVED'
            and state['source_before']['source_sha256']==state['source_after']['source_sha256'])
        state['execution_status']='COMPLETED' if state['successful'] else 'INCOMPLETE'
        invocation.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
        if target.exists():
            result=json.loads(target.read_text(encoding='utf-8'));result.update(state)
            target.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'successful':state['successful'],'metadata':invocation.name,
        'scope':'Frozen app registry with selected profile installed; no server, deployment or shipping acceptance'}))
    return 0 if state['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
