"""Probe an omitted legacy consent decision inside a rolled-back synthetic transaction."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from preview_api_runtime import ROOT, LABEL, OwnedPreviewApi, clean_environment, docker

PROBE = r'''
import asyncio,json,sys,uuid
from sqlalchemy import select,func
import app.models
from app.config import settings
from app.database import AsyncSessionLocal,engine
from app.models.organization import Organization
from app.models.lead import Lead
from app.models.follow_up_models import CommunicationConsent
from app.modules.sales_action.guards.consent_guard import ConsentGuard
p=json.load(sys.stdin)
assert settings.APPLICATION_PROFILE=='recovery_preview' and not settings.LIVE_EXTERNAL_ACTIONS_ENABLED
async def probe():
    oid=uuid.UUID(p['org_id']);lid=uuid.UUID(p['lead_id'])
    async with AsyncSessionLocal() as db:
        assert db.bind.dialect.name=='postgresql'
        org=await db.get(Organization,oid);lead=await db.get(Lead,lid)
        assert org.is_demo and org.settings['v6_fixture_run']==p['fixture_run_id']
        assert lead.organization_id==oid and lead.source=='SYNTHETIC_LOCAL_FIXTURE'
        before=await db.scalar(select(func.count()).select_from(CommunicationConsent).where(CommunicationConsent.lead_id==str(lid)))
        assert before==0
        item=CommunicationConsent(lead_id=str(lid),organization_id=str(oid),channel='EMAIL')
        db.add(item)
        await db.flush()
        stored=item.status
        allowed,status,_=await ConsentGuard(db).evaluate_consent(str(lid),str(oid),'EMAIL')
        await db.rollback() # Never commit an omitted decision, even in this labelled fixture.
        after=await db.scalar(select(func.count()).select_from(CommunicationConsent).where(CommunicationConsent.lead_id==str(lid)))
        await db.rollback()
    await engine.dispose()
    return {'stored_omitted_decision':stored,'effective_permission':allowed,'effective_status':status.value,
        'selected_rows_before':before,'selected_rows_after_rollback':after,'no_commit_performed':True,
        'successful':not allowed and stored=='PENDING' and after==before==0,
        'scope':'Actual ORM/PG/consent guard, selected existing synthetic lead, uncommitted row rolled back; no API/send/worker or legal consent assertion.'}
print('CONSENT_DEFAULT_RESULT='+json.dumps(asyncio.run(probe())))
'''
compile(PROBE, __file__+':child', 'exec')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['label','journey-label','build-label']: parser.add_argument('--'+name, required=True)
    args = parser.parse_args()
    for value in [args.label,args.journey_label,args.build_label]:
        if not value.replace('-','').replace('_','').isalnum(): parser.error('Invalid label')
    base = ROOT/'docs/launch/evidence'; output = base/(args.label+'.json')
    if output.exists(): parser.error('Retain previous evidence')
    journey = json.loads((base/(args.journey_label+'-invocation.json')).read_text(encoding='utf-8'))
    assert journey['successful'] and journey['synthetic_fixture']['synthetic_records_retained']
    build = json.loads((base/(args.build_label+'.json')).read_text(encoding='utf-8')); assert build['successful']
    runtime = OwnedPreviewApi(build['image_id'])
    result = {'successful':False,'runtime_observations':runtime.observed,'image_id':build['image_id'],
        'source_commit':build['source_commit'],'fixture_journey':args.journey_label,
        'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'probe_code_sha256':hashlib.sha256(PROBE.encode()).hexdigest()}
    try:
        runtime.start()
        current=json.loads(docker('inspect',runtime.name))[0]
        assert current['Config']['Labels'].get('wefylabs.v6.workspace')==LABEL and current['Config']['Labels'].get('wefylabs.v6.run')==runtime.run_id
        payload={'org_id':journey['synthetic_fixture']['org_ids'][0], 'lead_id':journey['synthetic_fixture']['lead_ids'][0],
                 'fixture_run_id':journey['runtime_observations']['run_id']}
        process = subprocess.run(['docker','exec','-i',runtime.name,'python','-c',PROBE],input=json.dumps(payload),
            env=clean_environment(),capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=60)
        rows=[line.split('=',1)[1] for line in process.stdout.splitlines() if line.startswith('CONSENT_DEFAULT_RESULT=')]
        assert process.returncode==0 and len(rows)==1
        result['probe']=json.loads(rows[0]);result['successful']=result['probe']['successful']
    except Exception as error: result['error_type']=type(error).__name__
    finally:
        result['runtime_cleanup']=runtime.stop();result['successful']=result['successful'] and result['runtime_cleanup']['successful']
        output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result.get(key) for key in ['successful','probe','runtime_cleanup','error_type']}))
    return 0 if result['successful'] else 1


if __name__=='__main__': raise SystemExit(main())
