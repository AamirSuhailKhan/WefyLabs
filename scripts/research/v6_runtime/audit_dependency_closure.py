"""Read exact-image dependency metadata offline; never resolve/install packages."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime,timezone
from pathlib import Path

IMAGE='sha256:e79d0547913361538e3bbc9269f1bbcd855f9f7a93161cfb627b7dd8a998fb46'
FILES=['requirements.lock.txt','requirements-test.txt']


def child():
    import importlib.metadata as metadata
    import platform
    import re
    from collections import defaultdict,deque
    from packaging.requirements import Requirement
    normal=lambda value:re.sub('[-_.]+','-',value).lower()
    pins={};requested={};hashes={}
    for name in FILES:
        raw=(Path('/verification')/name).read_bytes();hashes[name]=hashlib.sha256(raw).hexdigest()
        for line in raw.decode().splitlines():
            if not line.strip() or line.lstrip().startswith('#'):continue
            requirement=Requirement(line);spec=list(requirement.specifier)
            assert len(spec)==1 and spec[0].operator=='==' and '*' not in spec[0].version
            if requirement.marker and not requirement.marker.evaluate({'extra':''}):continue
            key=normal(requirement.name)
            assert key not in pins or pins[key]==spec[0].version
            pins[key]=spec[0].version;requested[key]=set(requirement.extras)
    pending=deque(requested.items());seen={};installed={};unpinned=defaultdict(set);conflicts=set();edges=set()
    while pending:
        name,extras=pending.popleft()
        if name in seen and extras.issubset(seen[name]):continue
        enabled=seen.setdefault(name,set());enabled.update(extras)
        try:distribution=metadata.distribution(name);installed[name]=distribution.version
        except metadata.PackageNotFoundError:
            conflicts.add((name,'MISSING',None));continue
        for raw in distribution.requires or []:
            requirement=Requirement(raw)
            if requirement.marker and not any(requirement.marker.evaluate({'extra':extra}) for extra in {''} | enabled):continue
            target=normal(requirement.name);edges.add((name,str(requirement)))
            try:actual=metadata.version(target)
            except metadata.PackageNotFoundError:actual=None
            if actual is None or actual not in requirement.specifier:conflicts.add((name,str(requirement),actual))
            if target not in pins:unpinned[target].add(name)
            pending.append((target,set(requirement.extras)))
    mismatches={name:{'expected':version,'actual':installed.get(name)} for name,version in pins.items()
        if installed.get(name)!=version}
    checked=subprocess.run([sys.executable,'-m','pip','check'],capture_output=True,text=True,check=False,timeout=60)
    result={'python':platform.python_version(),'declared_active_pins':len(pins),'required_closure_distributions':len(seen),
        'required_unpinned_dependencies':[{'name':name,'installed_version':installed.get(name),'required_by':sorted(parents)}
            for name,parents in sorted(unpinned.items())],
        'requirement_conflicts':[{'parent':row[0],'requirement':row[1],'installed':row[2]} for row in sorted(conflicts)],
        'declared_pin_mismatches':mismatches,'installed_required_versions':installed,
        'requested_extras':{name:sorted(extras) for name,extras in seen.items() if extras},
        'dependency_edges_checked':len(edges),'source_lock_sha256':hashes,
        'pip_check':{'exit_code':checked.returncode,'output':(checked.stdout+checked.stderr)[:8000]},
        'successful':not unpinned and not conflicts and not mismatches and checked.returncode==0,
        'scope':'Declared root pins plus dependency-requested extras and active markers in this Python3.11 Linux image; installed metadata only',
        'limits':['No resolver/install, package/wheel hash, vulnerability, licence, optional undeclared feature or OS dependency acceptance.',
            'An exact cached environment is not a freshly built release image or live provider/account acceptance.']}
    print(json.dumps(result),flush=True)
    return 0 if result['successful'] else 1


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--child',action='store_true')
    parser.add_argument('--label');args=parser.parse_args()
    if args.child:return child()
    if not args.label or not args.label.replace('-','').replace('_','').isalnum():parser.error('Use a fresh simple label')
    root=Path(__file__).resolve().parents[3];sys.path.insert(0,str(root/'scripts/launch'))
    from safe_runtime import clean_environment
    from local_services import LABEL
    out=root/'docs/launch/evidence'/(args.label+'.json')
    if out.exists():parser.error('Prior evidence is retained; choose a fresh label')
    run_id=uuid.uuid4().hex;name='wefylabs-v6-dependencies-'+run_id[:10]
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-dependencies-') as temp:
        workspace=Path(temp)
        for filename in FILES:shutil.copyfile(root/'apps/api'/filename,workspace/filename)
        shutil.copyfile(Path(__file__),workspace/'audit.py')
        command=['docker','run','--rm','--name',name,'--label','wefylabs.v6.workspace='+LABEL,
            '--label','wefylabs.v6.run='+run_id,'--network','none','--no-healthcheck','--read-only',
            '--memory','256m','--pids-limit','64','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--env','PYTHONDONTWRITEBYTECODE=1','--env','PIP_DISABLE_PIP_VERSION_CHECK=1',
            '--mount',f'type=bind,source={workspace},target=/verification,readonly','--workdir','/tmp',
            '--entrypoint','python',IMAGE,'/verification/audit.py','--child']
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',env=clean_environment(),timeout=90,check=False)
        if result.returncode not in {0,1} or not result.stdout.startswith('{'):
            raise RuntimeError('Offline metadata child failed before a structured result; no package operation attempted')
        evidence=json.loads(result.stdout)
        evidence.update(review_date='2026-11-25',run_at_utc=datetime.now(timezone.utc).isoformat(),
            cached_dependency_image_id=IMAGE,harness_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            parent_exit_code=result.returncode)
        # --rm is verified by a successful exact-name inventory, not assumed.
        retained=subprocess.check_output(['docker','ps','-a','--filter','name=^/'+name+'$','--format','{{.Names}}'],
            text=True,env=clean_environment(),timeout=30).strip()
        evidence['owned_container_absent']=not retained
        evidence['successful']=bool(evidence['successful'] and not retained)
        out.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
        print(json.dumps({key:evidence[key] for key in ['successful','declared_active_pins','required_closure_distributions',
            'required_unpinned_dependencies','requirement_conflicts','owned_container_absent']},indent=2))
        return 0 if evidence['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
