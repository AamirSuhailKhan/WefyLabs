// Actual QueueScreen with synthetic storage and controlled API replies.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const args=Object.fromEntries(Array.from({length:(process.argv.length-2)/2},(_,i)=>[process.argv[2+i*2],process.argv[3+i*2]]));
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../..');
const require=createRequire(path.join(root,'apps/web/package.json'));
const {chromium}=require('playwright-core');
const origin=`http://127.0.0.1:${args['--port']}`,web=args['--web'],output=args['--output'],label=args['--label'];
const org='33333333-3333-4333-8333-333333333333',recorded='2023-04-05T12:30:00Z';
const otherOrg='44444444-4444-4444-8444-444444444444',contextScenario=args['--scenario']==='recovery_context';
const checks=[],pageErrors=[],calls=[];
let browser,result,unexpected=0,blockedExternal=0;
let membershipMode='normal',queueMode='normal',releaseStale401,releaseStaleSuccess,releaseCsv,csvMode='defer',csvFulfilled=false;
let releaseLogout,logoutMode='defer';
const downloads=[],downloadPaths=[],csvBody='contacts,recorded_attempts\n2,0\n';
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const check=(name,condition)=>{assert.ok(condition,name);checks.push(name);console.log('PASS '+name);};
async function deadline(promise,label,ms=15000){let timer;try{return await Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error(label+' timed out')),ms);})]);}finally{clearTimeout(timer);}}
async function until(test,timeout=90000){const end=Date.now()+timeout;while(Date.now()<end){if(await test())return;await pause(100);}throw new Error('Controlled preview timed out');}
const server=spawn(process.execPath,[path.join(web,'node_modules/next/dist/bin/next'),'dev','--hostname','127.0.0.1','--port',args['--port']],{cwd:web,env:process.env,stdio:'inherit',windowsHide:true});
try{
  await until(async()=>{if(server.exitCode!==null)throw new Error('Owned preview exited');try{return(await fetch(origin+'/v6-control-preview',{signal:AbortSignal.timeout(5000)})).ok;}catch{return false;}});
  let installed;for(const candidate of ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','C:/Program Files/Microsoft/Edge/Application/msedge.exe']){try{await fs.access(candidate);installed=candidate;break;}catch{}}
  assert.ok(installed,'Existing browser executable unavailable');
  browser=await chromium.launch({headless:true,executablePath:installed,args:['--disable-background-networking','--disable-component-update','--no-first-run','--disable-sync']});
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  await context.addInitScript(({org})=>{localStorage.setItem('wefylabs_org_id',org);localStorage.setItem('wefylabs_token','synthetic-ui-preview-token');},{org});
  if(contextScenario)await context.addInitScript(()=>{
    window.__csvProbe={cancelled:0};const originalFetch=window.fetch;
    window.fetch=async(...args)=>{const response=await originalFetch(...args);
      if(new URL(response.url).pathname.endsWith('/recovery/results.csv')&&response.body){
        const cancel=response.body.cancel.bind(response.body);response.body.cancel=(reason)=>{window.__csvProbe.cancelled++;return cancel(reason);};
      }return response;};
  });
  await context.route('**/*',async route=>{
    const url=new URL(route.request().url());
    if(!['127.0.0.1','localhost'].includes(url.hostname)){blockedExternal++;return route.abort();}
    if(url.pathname.startsWith('/api/v1/')){
      if(contextScenario&&url.pathname==='/api/v1/auth/login')return route.fulfill({status:200,json:{
        access_token:'synthetic-ui-preview-token',token_type:'bearer',organization_id:org,
        broker:{id:'11111111-1111-4111-8111-111111111111',organization_id:org}}});
      if(contextScenario&&url.pathname==='/api/v1/auth/logout'){
        if(logoutMode==='defer')await new Promise(resolve=>{releaseLogout=resolve;});
        return route.fulfill({status:200,json:{success:true},headers:{'cache-control':'no-store'}});
      }
      if(contextScenario&&url.pathname==='/api/v1/recovery/results.csv'){
        console.log('STEP CSV request intercepted');
        if(csvMode==='defer')await new Promise(resolve=>{releaseCsv=resolve;});
        await route.fulfill({status:200,body:csvBody,headers:{'content-type':'text/csv','cache-control':'no-store'}});csvFulfilled=true;return;
      }
      if(contextScenario&&url.pathname==='/api/v1/recovery/results')return route.fulfill({status:200,json:{
        cohort_start:'2026-12-01',cohort_end:'2026-12-04',as_of:'2026-12-04T12:00:00Z',definitions:'Synthetic recorded cohort',
        contacts:2,messages_attempted:0,messages_accepted_only:0,messages_sent_or_better:0,messages_failed_or_suppressed:0,messages_unknown:0,
        contacts_with_confirmed_send:0,contacts_with_any_recorded_reply:0,booked_visits:0,buyer_confirmed_visits:null,
        independently_verified_attendance:null,provider_cost:null,roi:null,limitations:['Synthetic fixture only'],is_demo_workspace:false,
        simulation:{messages_accepted:0,buyer_fixture_replies:0,booked_visits:0}}});
      if(contextScenario&&url.pathname==='/api/v1/recovery/workspaces'){
        if(['unavailable','revoked'].includes(membershipMode))return route.fulfill({status:membershipMode==='revoked'?403:503,json:{detail:'Synthetic membership denial'}});
        const memberPage=Number(url.searchParams.get('page')||1);
        const memberships=[{id:org,name:'Synthetic first membership',role:'OWNER'},{id:otherOrg,name:'Synthetic second membership',role:'AGENT'}];
        return route.fulfill({status:200,headers:{'cache-control':'no-store'},json:{items:membershipMode==='empty'?[]:
          membershipMode==='paging'?[memberships[memberPage===1?0:1]]:memberships,page:memberPage,page_size:50,has_more:membershipMode==='paging'&&memberPage===1}});
      }
      if(url.pathname!=='/api/v1/recovery/queue'){unexpected++;return route.fulfill({status:503,json:{detail:'No backend in this controlled preview'}});}
      if(contextScenario&&url.searchParams.get('q')==='stale401'){
        await new Promise(resolve=>{releaseStale401=resolve;});
        return route.fulfill({status:401,headers:{'cache-control':'no-store'},json:{detail:'Synthetic expired previous session'}});
      }
      if(contextScenario&&url.searchParams.get('q')==='stale-success'){
        await new Promise(resolve=>{releaseStaleSuccess=resolve;});
        return route.fulfill({status:200,headers:{'cache-control':'no-store'},json:{private:'STALE_PRIVATE_RESPONSE_MUST_NOT_RENDER'}});
      }
      calls.push({method:route.request().method(),org:route.request().headers()['x-wefylabs-organization-id']});
      const contact={status:'NEW',pipeline_stage:null,owner_id:org,created_at:'2022-01-01T00:00:00Z',source:'Synthetic',budget_min:null,budget_max:null,currency:null,property_type:null,locations:[],pending_reviews:0,buyer_reply_evidence:'NOT_EVALUATED',last_buyer_reply_at:'2099-01-01T00:00:00Z'};
      return route.fulfill({status:200,headers:{'cache-control':'no-store'},json:{items:[
        {...contact,id:'11111111-1111-4111-8111-111111111111',name:'Synthetic unknown time',last_recorded_message_at:null},
        {...contact,id:'22222222-2222-4222-8222-222222222222',name:contextScenario&&route.request().headers()['x-wefylabs-organization-id']===otherOrg?'Synthetic second workspace contact':'Synthetic recorded time',last_recorded_message_at:recorded}],
        total:2,page:1,page_size:25,as_of:'2026-12-04T12:00:00Z',workspace:{id:queueMode==='mismatch'?org:route.request().headers()['x-wefylabs-organization-id'],
          name:contextScenario&&route.request().headers()['x-wefylabs-organization-id']===otherOrg?'Synthetic second membership':'Synthetic preview workspace',
          role:contextScenario&&route.request().headers()['x-wefylabs-organization-id']===otherOrg?'AGENT':'OWNER'},live_external_actions_enabled:false,local_simulation_enabled:false,quota_status:'NOT_VERIFIED'}});
    }
    return route.continue();
  });
  const page=await context.newPage();page.setDefaultTimeout(15000);page.on('pageerror',error=>pageErrors.push(error.message));page.on('download',download=>downloads.push(download));
  const reply=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/v1/recovery/queue');
  await page.goto(origin+'/v6-control-preview',{waitUntil:'networkidle',timeout:90000});await(await reply).finished();
  await page.getByRole('heading',{name:'Synthetic recorded time',exact:true}).waitFor();
  if(contextScenario){
    const beforeSessionChange=calls.length;
    await page.getByRole('button',{name:'Change preview session',exact:true}).click();
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    check('same_tab_session_change_removes_old_private_queue',await page.getByRole('heading',{name:'Synthetic recorded time',exact:true}).count()===0);
    await page.getByRole('combobox',{name:'Workspace',exact:true}).waitFor();
    check('new_session_does_not_inherit_workspace',await page.evaluate(()=>!localStorage.getItem('wefylabs_org_id')&&!localStorage.getItem('beetlelabs_org_id')));
    check('explicit_choice_before_new_queue',calls.length===beforeSessionChange&&await page.getByRole('button',{name:'Open workspace',exact:true}).isDisabled());
    await page.getByRole('combobox',{name:'Workspace',exact:true}).selectOption(otherOrg);
    await page.getByRole('button',{name:'Open workspace',exact:true}).click();
    await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).waitFor();
    check('chosen_current_membership_used',calls.at(-1).org===otherOrg);
    check('old_private_contact_absent',await page.getByRole('heading',{name:'Synthetic recorded time',exact:true}).count()===0);
    await page.getByRole('button',{name:'Refresh memberships',exact:true}).click();
    await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).waitFor();
    check('membership_refresh_retains_verified_workspace',await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).isVisible());
    await page.getByRole('button',{name:'Start stale success',exact:true}).click();
    await until(()=>Boolean(releaseStaleSuccess),15000);
    await page.getByRole('button',{name:'Select missing workspace',exact:true}).click();
    const oldSuccess=page.waitForResponse(response=>new URL(response.url()).searchParams.get('q')==='stale-success');
    releaseStaleSuccess();await(await oldSuccess).finished();
    await page.getByText('Previous response rejected',{exact:true}).waitFor();
    check('completed_previous_workspace_response_rejected',await page.getByText('STALE_PRIVATE_RESPONSE_MUST_NOT_RENDER',{exact:true}).count()===0);
    await page.getByRole('combobox',{name:'Workspace',exact:true}).selectOption(otherOrg);
    await page.getByRole('button',{name:'Open workspace',exact:true}).click();
    await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).waitFor();
    await page.getByRole('button',{name:'Start stale request',exact:true}).click();
    await until(()=>Boolean(releaseStale401),15000);
    await page.getByRole('button',{name:'Change preview session again',exact:true}).click();
    const staleReply=page.waitForResponse(response=>new URL(response.url()).searchParams.get('q')==='stale401');
    releaseStale401();await(await staleReply).finished();
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    check('late_401_cannot_clear_new_session',await page.evaluate(()=>localStorage.getItem('wefylabs_token')==='third-synthetic-ui-preview-token'));
    check('late_401_does_not_redirect_new_session',new URL(page.url()).pathname==='/v6-control-preview');
    await page.getByRole('combobox',{name:'Workspace',exact:true}).selectOption(otherOrg);
    await page.getByRole('button',{name:'Open workspace',exact:true}).click();
    await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).waitFor();
    const beforeUnknown=calls.length;
    await page.getByRole('button',{name:'Select missing workspace',exact:true}).click();
    await page.getByRole('combobox',{name:'Workspace',exact:true}).waitFor();
    check('unknown_cached_workspace_does_not_select_first_membership',await page.getByRole('button',{name:'Open workspace',exact:true}).isDisabled()&&calls.length===beforeUnknown);
    check('unknown_workspace_hides_previous_records',await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).count()===0);
    await page.getByRole('combobox',{name:'Workspace',exact:true}).selectOption(otherOrg);
    await page.getByRole('button',{name:'Open workspace',exact:true}).click();
    await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).waitFor();
    for(const [mode,text] of [['empty','No active memberships are available on this page. Ask your workspace owner to review your access.'],
      ['unavailable','Workspace lookup is unavailable. Reconnect and retry.'],['revoked','Your current account cannot access Recovery workspaces.']]){
      membershipMode=mode;await page.getByRole('button',{name:'Refresh memberships',exact:true}).click();
      await page.getByText(text,{exact:true}).waitFor();
      check(mode+'_membership_cannot_show_private_queue',await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).count()===0);
    }
    membershipMode='paging';await page.getByRole('button',{name:'Refresh memberships',exact:true}).click();
    await page.getByRole('button',{name:'More workspaces',exact:true}).click();
    await page.getByText('Workspace page 2',{exact:true}).waitFor();
    await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).waitFor();
    check('membership_pagination_reaches_current_workspace',await page.getByRole('combobox',{name:'Workspace',exact:true}).inputValue()===otherOrg);
    queueMode='mismatch';await page.getByRole('button',{name:'Refresh',exact:true}).click();
    await page.getByText('The workspace response could not be verified. Refresh current memberships.',{exact:true}).waitFor();
    check('mismatched_response_workspace_hides_queue',await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).count()===0);
    queueMode='normal';await page.getByRole('button',{name:'Refresh',exact:true}).click();
    await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).waitFor();
    check('matching_response_workspace_recovers',await page.getByText('Synthetic second membership · AGENT',{exact:true}).count()>=1);
    console.log('STEP open actual ResultsScreen');
    await page.getByRole('button',{name:'Preview results',exact:true}).click();
    console.log('STEP request old-context export');
    await page.getByRole('button',{name:'Export aggregate CSV',exact:true}).click();
    await until(()=>Boolean(releaseCsv),15000);
    console.log('STEP change context while export pending');
    membershipMode='normal';
    await page.getByRole('button',{name:'Select missing workspace',exact:true}).click();
    const staleCsv=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/v1/recovery/results.csv');
    releaseCsv();await staleCsv;await until(async()=>csvFulfilled&&await page.evaluate(()=>window.__csvProbe.cancelled>0),15000);
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    check('old_workspace_csv_body_cancelled_without_download',downloads.length===0);
    await page.getByRole('combobox',{name:'Workspace',exact:true}).selectOption(otherOrg);
    await page.getByRole('button',{name:'Open workspace',exact:true}).click();
    console.log('STEP request current-context export');
    csvMode='immediate';const actualDownload=page.waitForEvent('download');
    await page.getByRole('button',{name:'Export aggregate CSV',exact:true}).click();
    const currentDownload=await actualDownload;const downloadPath=await deadline(currentDownload.path(),'Current CSV download');downloadPaths.push(downloadPath);
    check('current_workspace_csv_still_downloads',currentDownload.suggestedFilename()==='recovery-cohort.csv'&&await fs.readFile(downloadPath,'utf8')===csvBody);
    await page.getByRole('button',{name:'Preview queue',exact:true}).click();
    await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).waitFor();
    await page.getByRole('combobox',{name:'Workspace',exact:true}).focus();
    check('keyboard_workspace_selection',await page.getByRole('combobox',{name:'Workspace',exact:true}).evaluate(element=>element===document.activeElement));
    await page.screenshot({path:path.join(output,label+'-desktop.png'),fullPage:true,animations:'disabled'});
    await page.setViewportSize({width:375,height:1000});check('mobile_no_horizontal_overflow',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await page.screenshot({path:path.join(output,label+'-mobile.png'),fullPage:true,animations:'disabled'});
    await page.getByRole('button',{name:'Start logout request',exact:true}).click();
    await until(()=>Boolean(releaseLogout),15000);
    await page.getByRole('button',{name:'Change preview session',exact:true}).click();
    const oldLogout=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/v1/auth/logout');
    releaseLogout();await(await oldLogout).finished();
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    check('late_logout_cannot_clear_new_session',await page.evaluate(()=>localStorage.getItem('wefylabs_token')==='other-synthetic-ui-preview-token'));
    await page.getByRole('combobox',{name:'Workspace',exact:true}).selectOption(otherOrg);
    await page.getByRole('button',{name:'Open workspace',exact:true}).click();
    await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).waitFor();
    logoutMode='immediate';await page.getByRole('button',{name:'Start logout request',exact:true}).click();
    await page.getByRole('heading',{name:'Sign in to Recovery',exact:true}).waitFor();
    check('current_session_logout_still_clears_credentials',await page.evaluate(()=>!localStorage.getItem('wefylabs_token')&&!localStorage.getItem('beetlelabs_token')));
    check('logout_removes_private_records_and_workspace',await page.getByRole('heading',{name:'Synthetic second workspace contact',exact:true}).count()===0&&await page.evaluate(()=>!localStorage.getItem('wefylabs_org_id')));
    await page.getByRole('button',{name:'Start legacy login',exact:true}).click();
    await until(()=>page.evaluate(({org})=>localStorage.getItem('wefylabs_token')==='synthetic-ui-preview-token'
      &&localStorage.getItem('wefylabs_org_id')===org&&localStorage.getItem('beetlelabs_org_id')===org,{org}),15000);
    check('legacy_login_retains_returned_workspace',await page.evaluate(({org})=>localStorage.getItem('wefylabs_org_id')===org,{org}));
    await until(()=>page.getByRole('article').count().then(count=>count>0),15000);
    check('legacy_login_restores_verified_queue',await page.getByRole('heading',{name:'Every contact has a next step.',exact:true}).isVisible());
  }else{
  const known=page.getByRole('article').filter({has:page.getByRole('heading',{name:'Synthetic recorded time',exact:true})});
  const unknown=page.getByRole('article').filter({has:page.getByRole('heading',{name:'Synthetic unknown time',exact:true})});
  check('generic_time_label',await known.getByText(/^Recorded message time:/).isVisible());
  check('recorded_time_used',await known.getByText(/^Recorded message time:/).textContent()==='Recorded message time: '+await page.evaluate(value=>new Date(value).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}),recorded));
  check('missing_time_not_invented',await unknown.getByText('Recorded message time: Not recorded',{exact:true}).isVisible());
  check('buyer_reply_label_removed',await page.getByText(/Last buyer reply:/).count()===0);
  check('contradictory_legacy_field_ignored',!(await page.locator('main, .rescue-workspace').first().textContent()).includes('2099'));
  check('provenance_and_permission_caveat',await page.getByText(/These times do not establish buyer replies or permission to contact\./).isVisible());
  check('current_workspace_header',calls.length===1&&calls[0].method==='GET'&&calls[0].org===org);
  await known.getByRole('link',{name:'Review contact'}).focus();check('keyboard_review_link',await known.getByRole('link',{name:'Review contact'}).evaluate(element=>element===document.activeElement));
  await page.screenshot({path:path.join(output,label+'-desktop.png'),fullPage:true,animations:'disabled'});
  await page.setViewportSize({width:375,height:1000});check('mobile_no_horizontal_overflow',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  check('mobile_recorded_time_visible',await known.getByText(/^Recorded message time:/).isVisible());
  await page.screenshot({path:path.join(output,label+'-mobile.png'),fullPage:true,animations:'disabled'});
  }
  check('no_unexpected_api_calls',unexpected===0);check('no_browser_runtime_errors',pageErrors.length===0);
  result={successful:true,checks,check_count:checks.length,unexpected_api_calls:unexpected,blocked_external_requests:blockedExternal,page_error_count:pageErrors.length,
    screenshots:[label+'-desktop.png',label+'-mobile.png'],scope:'Actual QueueScreen with synthetic browser storage and mocked queue response, including a contradictory legacy reply timestamp. No real API/auth/provider, manual accessibility or shipping acceptance.'};
}catch(error){result={successful:false,checks,check_count:checks.length,error:String(error.message).slice(0,500),page_error_count:pageErrors.length,queue_calls:calls,scope:'Incomplete controlled UI check.'};console.log('FAIL '+result.error);await fs.writeFile(path.join(output,label+'.json'),JSON.stringify(result,null,2)+'\n');}
finally{if(releaseStale401)releaseStale401();if(releaseStaleSuccess)releaseStaleSuccess();if(releaseCsv)releaseCsv();if(releaseLogout)releaseLogout();try{if(browser)await deadline(browser.close(),'Browser close',10000);}catch(error){result={...result,successful:false,error:String(error.message)};}finally{server.kill();}}
if(downloadPaths.length){let absent=true;for(const file of downloadPaths){try{await fs.access(file);absent=false;}catch(error){if(error.code!=='ENOENT')absent=false;}}result.browser_download_files_removed=absent;if(!absent){result.successful=false;result.error='Browser download cleanup unverified';}}
await fs.writeFile(path.join(output,label+'.json'),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({successful:result.successful,check_count:result.check_count}));process.exitCode=result.successful?0:1;
