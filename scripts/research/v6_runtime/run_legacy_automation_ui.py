"""Owned controlled component preview; no live backend/auth/provider claim."""
import argparse
import hashlib
import json
import os
import shutil
import socket
import sys
import tempfile
import uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts/launch'))
from evidence_source import source_identity
from owned_process import processes_using, run_owned
from run_web_checks import detach_modules, snapshot_web
from safe_runtime import clean_environment

COMPONENTS=['apps/web/src/components/follow-up/LeadAutomationPanel.tsx',
    'apps/web/src/components/dashboard/FollowUpWorkQueueView.tsx','apps/web/src/lib/api-client.ts']


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--label',required=True)
    parser.add_argument('--scenario',choices=['legacy_automation','recovery_message_time','recovery_context','recovery_profile'],default='legacy_automation')
    args=parser.parse_args()
    if not args.label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    output=ROOT/'docs/launch/evidence'
    if list(output.glob(args.label+'*')):parser.error('Use a fresh label; retain prior artifacts')
    temp=Path(tempfile.mkdtemp(prefix='wefylabs-v6-ui-')).resolve()
    marker={'workspace':str(ROOT.resolve()),'run_id':uuid.uuid4().hex}
    (temp/'owner.json').write_text(json.dumps(marker),encoding='utf-8')
    destination=output/(args.label+'-invocation.json')
    metadata={'execution_status':'PREPARING','marker':marker,'temporary_workdir':str(temp),
        'scope':'Controlled UI preview, synthetic storage/mocked browser replies; no real API/auth/provider acceptance.'}
    destination.write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8')
    modules=temp/'source/apps/web/node_modules';installed=(ROOT/'apps/web/node_modules').resolve()
    owned=None;launched=False;successful=False
    try:
        source=temp/'source';web,modules,installed=snapshot_web(source)
        metadata['web_source_before_instrumentation']=source_identity(source)
        components=COMPONENTS if args.scenario=='legacy_automation' else [
            'apps/web/src/components/recovery/RecoveryWorkspace.tsx','apps/web/src/lib/api-client.ts',
            'apps/web/src/app/dashboard/recovery/recovery.css']
        if args.scenario=='recovery_context':components += [
            'apps/web/src/components/recovery/RecoveryWorkspaceAccess.tsx',
            'apps/web/src/components/recovery/PermissionedImport.tsx','apps/web/src/lib/recovery-context.ts',
            'apps/web/src/app/dashboard/recovery/layout.tsx']
        if args.scenario=='recovery_profile':
            components += ['apps/web/next.config.js','apps/web/src/middleware.ts','apps/web/src/app/layout.tsx',
                'apps/web/src/app/providers.tsx','apps/web/src/app/login/page.tsx',
                'apps/web/src/components/dashboard/DashboardLayoutClient.tsx','apps/web/src/app/api/contact/route.ts',
                'apps/web/src/components/shared/WefyLabsIcon.tsx','apps/web/src/components/shared/WefyLabsLogo.tsx']
            components += [name for name in ['apps/web/src/lib/frontend-profile.cjs',
                'apps/web/src/lib/frontend-profile.d.cts','apps/web/src/lib/application-profile.ts'] if (source/name).is_file()]
        metadata['scenario']=args.scenario
        metadata['component_sha256']={name:hashlib.sha256((source/name).read_bytes()).hexdigest() for name in components}
        if args.scenario!='recovery_profile':
            (web/'src/app/layout.tsx').write_text("import './globals.css';\nexport default function Layout({children}:{children:React.ReactNode}){return <html lang=\"en\"><body>{children}</body></html>;}\n",encoding='utf-8')
        preview=web/'src/app/v6-control-preview';preview.mkdir()
        preview.joinpath('page.tsx').write_text('''"use client";
import {useState} from 'react';
import {LeadAutomationPanel} from '@/components/follow-up/LeadAutomationPanel';
import FollowUpWorkQueueView from '@/components/dashboard/FollowUpWorkQueueView';
import {setOrganizationId,setToken} from '@/lib/api-client';
export default function Preview(){const [lead,setLead]=useState('11111111-1111-4111-8111-111111111111');return <main className="mx-auto max-w-4xl space-y-6 p-4">
<div className="flex flex-wrap gap-2"><button onClick={()=>setLead('22222222-2222-4222-8222-222222222222')}>Select preview B</button>
<button onClick={()=>setOrganizationId('44444444-4444-4444-8444-444444444444')}>Change preview organization</button>
<button onClick={()=>setToken('other-synthetic-ui-preview-token')}>Change preview session</button></div>
<LeadAutomationPanel leadId={lead} leadName="Synthetic preview contact"/><FollowUpWorkQueueView/></main>;}
''',encoding='utf-8')
        if args.scenario=='recovery_message_time':
            preview.joinpath('page.tsx').write_text('''"use client";
import '@/app/dashboard/recovery/recovery.css';
import {QueueScreen} from '@/components/recovery/RecoveryWorkspace';
export default function Preview(){return <QueueScreen/>;}
''',encoding='utf-8')
        if args.scenario=='recovery_context':
            preview.joinpath('page.tsx').write_text('''"use client";
import '@/app/dashboard/recovery/recovery.css';
import {QueueScreen,ResultsScreen} from '@/components/recovery/RecoveryWorkspace';
import RecoveryWorkspaceAccess from '@/components/recovery/RecoveryWorkspaceAccess';
import {api,setToken,setOrganizationId,removeToken,fetcher} from '@/lib/api-client';
import {recoveryRequest} from '@/lib/recovery-context';
import {useState} from 'react';
export default function Preview(){const [probe,setProbe]=useState('');const [view,setView]=useState('queue');return <><div className="flex flex-wrap gap-2">
<button onClick={()=>setToken('other-synthetic-ui-preview-token')}>Change preview session</button>
<button onClick={()=>setToken('third-synthetic-ui-preview-token')}>Change preview session again</button>
<button onClick={()=>setOrganizationId('55555555-5555-4555-8555-555555555555')}>Select missing workspace</button>
<button onClick={()=>{void fetcher('/recovery/queue?q=stale401').catch(()=>{});}}>Start stale request</button>
<button onClick={()=>{void recoveryRequest<{private:string}>('/recovery/queue?q=stale-success').then(value=>setProbe(value.private)).catch(()=>setProbe('Previous response rejected'));}}>Start stale success</button>
<button onClick={()=>removeToken()}>Clear preview session</button>
<button onClick={()=>{void api.auth.logout();}}>Start logout request</button>
<button onClick={()=>{void api.auth.login({email:'synthetic@example.invalid',password:'synthetic-controlled-password'});}}>Start legacy login</button>
<button onClick={()=>setView('results')}>Preview results</button><button onClick={()=>setView('queue')}>Preview queue</button>
<p role="status">{probe}</p></div><RecoveryWorkspaceAccess>{view==='results'?<ResultsScreen/>:<QueueScreen/>}</RecoveryWorkspaceAccess></>;}
''',encoding='utf-8')
        metadata['preview_instrumentation']=['Temporary bare root layout and dedicated component page; workspace files unchanged.']
        if args.scenario=='recovery_profile':
            preview.joinpath('page.tsx').unlink();preview.rmdir()
            metadata['preview_instrumentation']=['Actual frozen root layout/providers/pages preserved; no page substitution.']
        with socket.socket() as bound:
            bound.bind(('127.0.0.1',0));port=bound.getsockname()[1]
        driver=Path(__file__).with_name('check_legacy_automation_ui.mjs' if args.scenario=='legacy_automation'
            else 'check_recovery_message_time_ui.mjs')
        if args.scenario=='recovery_profile':driver=Path(__file__).with_name('check_recovery_profile_ui.mjs')
        metadata['driver_sha256']=hashlib.sha256(driver.read_bytes()).hexdigest()
        metadata['execution_status']='RUNNING';destination.write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8')
        env=dict(clean_environment(),NEXT_TELEMETRY_DISABLED='1',NEXT_PUBLIC_API_URL=f'http://127.0.0.1:{port}/api/v1',
            BACKEND_INTERNAL_URL='http://127.0.0.1:9/api/v1')
        if args.scenario=='recovery_profile':env.update(APPLICATION_PROFILE='recovery_preview',NEXT_PUBLIC_APPLICATION_PROFILE='recovery_preview')
        with (output/(args.label+'.log')).open('w',encoding='utf-8') as log:
            launched=True
            owned=run_owned([shutil.which('node'),str(driver),'--web',str(web),'--port',str(port),
                '--output',str(output),'--label',args.label,'--scenario',args.scenario],cwd=ROOT,env=env,stdout=log,timeout_seconds=240)
        metadata.update(owned)
        result=json.loads((output/(args.label+'.json')).read_text(encoding='utf-8')) if (output/(args.label+'.json')).exists() else {}
        metadata['component_source_unchanged']=all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==value
            and hashlib.sha256((source/name).read_bytes()).hexdigest()==value for name,value in metadata['component_sha256'].items())
        successful=owned['exit_code']==0 and owned['owned_process_cleanup_verified'] and result.get('successful') is True and metadata['component_source_unchanged']
    except Exception as error:
        metadata['exception_type']=type(error).__name__
    finally:
        users=processes_using(temp);metadata['source_users_after_checks']=users
        permitted=not users and ((owned is not None and owned['owned_process_cleanup_verified']) or not launched)
        try:
            if not permitted:raise RuntimeError('Uncertain process cleanup; preserve source')
            if temp.resolve()!=temp or temp.parent!=Path(tempfile.gettempdir()).resolve() or not temp.name.startswith('wefylabs-v6-ui-'):
                raise RuntimeError('Unexpected source cleanup target')
            if json.loads((temp/'owner.json').read_text(encoding='utf-8'))!=marker:raise RuntimeError('Source ownership changed')
            if os.path.lexists(modules):detach_modules(modules,installed)
            shutil.rmtree(temp)
            metadata['source_cleanup']='REMOVED' if not temp.exists() else 'RETAINED'
        except Exception as error:
            metadata['source_cleanup']='RETAINED';metadata['cleanup_exception_type']=type(error).__name__;successful=False
        metadata['execution_status']='COMPLETED' if successful else 'FAILED'
        metadata['successful']=successful;destination.write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'invocation':destination.name,'successful':successful,'source_cleanup':metadata['source_cleanup']}))
    return 0 if successful else 1


if __name__=='__main__':raise SystemExit(main())
