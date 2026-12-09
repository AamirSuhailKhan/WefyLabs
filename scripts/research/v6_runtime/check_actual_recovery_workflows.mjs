// Actual production frontend + API/DB journey. No API replies are mocked.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {auditRecoveryControls} from './audit_recovery_controls.mjs';
const args=Object.fromEntries(Array.from({length:(process.argv.length-2)/2},(_,i)=>[process.argv[2+i*2],process.argv[3+i*2]]));
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../..');
const require=createRequire(path.join(root,'apps/web/package.json')),{chromium}=require('playwright-core');
const fixture=JSON.parse(await fs.readFile(args['--fixture'],'utf8'));
const origin=args['--web-origin']||`http://127.0.0.1:${args['--port']}`,output=args['--output'],label=args['--label'];
const browserOrigin=new URL(origin);
assert.ok(['localhost','127.0.0.1'].includes(browserOrigin.hostname)&&browserOrigin.protocol==='http:'
  &&browserOrigin.port===args['--port']&&browserOrigin.origin===origin,'Owned loopback browser origin required');
const workflowRecords={};const checks=[],apiCalls=[],pageErrors=[],consoleEvents=[],networkFailures=[];let server,context,result,external=0,browserIdentity,extended,siblingPage;
const channel=args['--browser-channel']||'chrome';
assert.ok(['chrome','msedge'].includes(channel),'Only explicitly named branded browsers are supported');
const check=(name,value)=>{assert.ok(value,name);checks.push(name);console.log('PASS '+name);};
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const routeGuard=route=>{if(new URL(route.request().url()).origin!==origin){external++;return route.abort();}return route.continue();};
function safeConsoleSummary(text){
  return text.replace(/\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b/g,'[JWT_REDACTED]')
    .replace(/Bearer\s+\S+/gi,'Bearer [REDACTED]')
    .replace(/\b(?:access_token|password|secret|token)\s*[:=]\s*["']?[^\s,"']+/gi,'credential=[REDACTED]')
    .replace(/https?:\/\/[^\s)]+/g,value=>{try{const url=new URL(value);return url.origin+url.pathname;}catch{return '[URL_REDACTED]';}})
    .replace(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g,'[EMAIL_REDACTED]').slice(0,500);
}
function observePage(page,{expectedAuthExpiry=false}={}){
  page.on('pageerror',error=>pageErrors.push(String(error)));
  page.on('console',message=>{
    if(!['error','warning'].includes(message.type()))return;
    const text=message.text();
    const expiry=expectedAuthExpiry&&text.startsWith('Auth verification failed Error: Authentication token has expired.');
    const expected=expiry||message.type()==='warning'||/status of (401|403|404|409|422|429|503)|ERR_INTERNET_DISCONNECTED|ERR_NETWORK_CHANGED|ERR_ABORTED/.test(text);
    consoleEvents.push({level:message.type(),expected_negative_or_warning:expected,
      ...(expiry?{expected_probe:'SIGNED_EXPIRED_SESSION'}:{}),
      message_sha256:createHash('sha256').update(text).digest('hex'),
      ...(!expected?{diagnostic:safeConsoleSummary(text)}:{})});
  });
  page.on('requestfailed',request=>networkFailures.push({path:new URL(request.url()).pathname,
    method:request.method(),error_code:request.failure()?.errorText}));
  page.on('response',response=>{const url=new URL(response.url());if(url.pathname.startsWith('/api/v1/'))apiCalls.push({path:url.pathname,method:response.request().method(),status:response.status()});});
}
async function deadline(promise,name,ms=20000){let timer;try{return await Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error(name+' timed out')),ms);})]);}finally{clearTimeout(timer);}}
async function until(test,ms=30000){const end=Date.now()+ms;while(Date.now()<end){if(await test())return;await pause(100);}throw new Error('Actual journey condition timed out');}
try{
  server=spawn(process.execPath,[path.join(args['--web'],'node_modules/next/dist/bin/next'),'start','--hostname','127.0.0.1','--port',args['--port']],
    {cwd:args['--web'],env:process.env,stdio:'inherit',windowsHide:true});
  await until(async()=>{if(server.exitCode!==null)throw new Error('Owned frontend exited');try{return(await fetch(origin+'/login',{signal:AbortSignal.timeout(3000)})).ok;}catch{return false;}},60000);
  context=await chromium.launchPersistentContext(args['--profile'],{headless:!args['--headed'],channel,
    viewport:{width:1440,height:1000},reducedMotion:'reduce',serviceWorkers:'block',
    args:['--disable-background-networking','--disable-component-update','--no-first-run','--disable-sync']});
  await context.route('**/*',routeGuard);
  const page=await context.newPage();observePage(page);
  const cdp=await context.newCDPSession(page);const version=await cdp.send('Browser.getVersion');await cdp.detach();
  browserIdentity={channel,product:version.product,user_agent:version.userAgent,headless:!args['--headed'],platform:process.platform};
  check('branded_browser_identity_recorded',channel!=='chrome'||(/Chrome\//.test(version.product)&&!version.userAgent.includes('Edg/')));
  await page.goto(origin+'/login',{waitUntil:'networkidle'});
  await page.getByLabel('Email',{exact:true}).fill(fixture.emails[0]);
  await page.getByLabel('Password',{exact:true}).fill(fixture.password);
  const loginReply=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/v1/auth/login');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  const login=await loginReply;check('actual_password_login_accepted',login.status()===200);
  const credentials=await login.json();const token=credentials.access_token;
  check('actual_bearer_token_issued',typeof token==='string'&&token.split('.').length===3);
  await page.getByRole('combobox',{name:'Workspace',exact:true}).waitFor();
  check('real_login_hint_not_selected',await page.getByRole('button',{name:'Open workspace',exact:true}).isDisabled()
    &&await page.evaluate(()=>!localStorage.getItem('wefylabs_org_id')&&!localStorage.getItem('beetlelabs_org_id')));
  check('no_private_queue_before_explicit_choice',apiCalls.filter(row=>row.path==='/api/v1/recovery/queue').length===0);
  const options=await page.getByRole('combobox',{name:'Workspace',exact:true}).locator('option').evaluateAll(items=>items.map(item=>item.value).filter(Boolean));
  check('only_current_memberships_listed',options.length===2&&fixture.org_ids.slice(0,2).every(id=>options.includes(id))&&!options.includes(fixture.org_ids[2]));
  await page.getByRole('combobox',{name:'Workspace',exact:true}).selectOption(fixture.org_ids[1]);
  const agentReply=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/v1/recovery/queue');
  await page.getByRole('button',{name:'Open workspace',exact:true}).click();
  const agentResponse=await agentReply;check('agent_workspace_real_queue_status',agentResponse.status()===200);
  const agent=await agentResponse.json();
  check('agent_response_is_current_scoped_record',agent.workspace.id===fixture.org_ids[1]&&agent.workspace.role==='AGENT'
    &&agent.items.length===1&&agent.items[0].id===fixture.lead_ids[1]);
  await page.getByRole('heading',{name:fixture.lead_names[1],exact:true}).waitFor();
  check('agent_has_no_other_workspace_records',await page.getByRole('heading',{name:fixture.lead_names[0],exact:true}).count()===0
    &&await page.getByRole('heading',{name:fixture.lead_names[2],exact:true}).count()===0);
  check('actual_agent_import_control_disabled',await page.getByRole('button',{name:'Import permissioned CSV',exact:true}).isDisabled());
  await page.getByRole('combobox',{name:'Workspace',exact:true}).selectOption(fixture.org_ids[0]);
  const ownerReply=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/v1/recovery/queue');
  await page.getByRole('button',{name:'Open workspace',exact:true}).click();
  const ownerResponse=await ownerReply;check('owner_workspace_real_queue_status',ownerResponse.status()===200);
  const owner=await ownerResponse.json();
  check('owner_response_is_current_scoped_record',owner.workspace.id===fixture.org_ids[0]&&owner.workspace.role==='OWNER'
    &&owner.items.length===1&&owner.items[0].id===fixture.lead_ids[0]);
  await page.getByRole('heading',{name:fixture.lead_names[0],exact:true}).waitFor();
  check('owner_switch_removes_previous_records',await page.getByRole('heading',{name:fixture.lead_names[1],exact:true}).count()===0);
  const auth={Authorization:'Bearer '+token};const orgHeader='X-WefyLabs-Organization-Id';
  const missing=await context.request.get(origin+'/api/v1/recovery/queue',{headers:auth});
  check('real_multi_membership_requires_namespace',missing.status()===409&&missing.headers()['cache-control']?.includes('no-store'));
  const foreign=await context.request.get(origin+'/api/v1/recovery/queue',{headers:{...auth,[orgHeader]:fixture.org_ids[2]}});
  check('real_foreign_workspace_denied',foreign.status()===403&&foreign.headers()['cache-control']?.includes('no-store'));
  const hidden=await context.request.get(origin+'/api/v1/recovery/leads/'+fixture.lead_ids[2],{headers:{...auth,[orgHeader]:fixture.org_ids[0]}});
  check('real_foreign_contact_denied',[403,404].includes(hidden.status())&&!(await hidden.text()).includes(fixture.lead_names[2]));
  // Only reserved fictional phone numbers and generated synthetic fixture identities are used.
  const headers={...auth,[orgHeader]:fixture.org_ids[0]};
  const key=crypto.randomUUID();
  const csv='name,phone,email,currency,budget_max,consent\nSynthetic import new,+12025550191,synthetic-'+key+'@example.com,,,true\nSynthetic existing,+12025550101,,,,true\n';
  const payload={raw_csv:csv,filename:'synthetic-owned.csv',authorized_source:true,
    permission_note:'Synthetic local fixture owned by this automated verification; no customer data or outreach authorization.',idempotency_key:key};
  const denied=await context.request.post(origin+'/api/v1/recovery/imports',{headers:{...auth,[orgHeader]:fixture.org_ids[1]},data:payload});
  check('actual_agent_import_denied',denied.status()===403);
  const unauthorized=await context.request.post(origin+'/api/v1/recovery/imports',{headers,data:{...payload,authorized_source:false}});
  check('actual_unattested_import_rejected',unauthorized.status()===422);
  await page.getByRole('button',{name:'Import permissioned CSV',exact:true}).click();
  await page.getByLabel('CSV content',{exact:true}).fill(csv);
  const previewReply=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/v1/onboarding/import/preview');
  await page.getByRole('button',{name:'Preview & reconcile CSV',exact:true}).click();
  const previewResponse=await previewReply;check('actual_csv_preview_accepted',previewResponse.status()===200);
  const preview=await previewResponse.json();
  check('actual_csv_preview_balances',preview.total_rows===2&&preview.valid_rows_count===1&&preview.duplicate_rows_count===1&&preview.invalid_rows_count===0);
  check('actual_unattested_ui_commit_disabled',await page.getByRole('button',{name:'Commit permissioned batch',exact:true}).isDisabled());
  await page.getByLabel('I have permission to import these records into this workspace.',{exact:true}).check();
  await page.getByLabel('Source and permission basis',{exact:true}).fill(payload.permission_note);
  const commitReply=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/v1/recovery/imports'&&r.request().method()==='POST');
  await page.getByRole('button',{name:'Commit permissioned batch',exact:true}).click();
  const committed=await commitReply;check('actual_csv_commit_accepted',committed.status()===200);
  const receipt=await committed.json();workflowRecords.batch_id=receipt.batch_id;workflowRecords.imported_ids=receipt.imported_ids;
  check('actual_csv_commit_balances_without_consent',receipt.total_rows===2&&receipt.imported_count===1&&receipt.duplicate_count===1&&receipt.invalid_count===0&&receipt.outreach_consent==='NOT_GRANTED_BY_IMPORT');
  await page.getByRole('heading',{name:'Synthetic import new',exact:true}).waitFor();
  await page.getByRole('heading',{name:'Import reconciled',exact:true}).waitFor();
  check('actual_import_receipt_survives_queue_refresh',true);
  const submitted=committed.request().postDataJSON();
  const replay=await context.request.post(origin+'/api/v1/recovery/imports',{headers,data:submitted});
  const replayed=await replay.json();
  check('actual_identical_import_replay_no_new_ids',replay.status()===200&&replayed.replayed===true&&replayed.batch_id===receipt.batch_id&&JSON.stringify(replayed.imported_ids)===JSON.stringify(receipt.imported_ids));
  const conflict=await context.request.post(origin+'/api/v1/recovery/imports',{headers,data:{...submitted,permission_note:'Changed permission statement for conflicting replay'}});
  check('actual_changed_import_replay_conflicts',conflict.status()===409);
  const invalid=await context.request.post(origin+'/api/v1/recovery/imports',{headers,data:{...payload,idempotency_key:crypto.randomUUID(),raw_csv:'name,phone\nSynthetic invalid,not-a-phone\n'}});
  check('actual_invalid_import_rejected',invalid.status()===422);
  const after=await context.request.get(origin+'/api/v1/recovery/queue',{headers});const queue=await after.json();
  check('actual_import_exactly_one_contact_added',queue.total===2&&queue.items.some(row=>row.id===receipt.imported_ids[0])&&queue.items.every(row=>![fixture.lead_ids[1],fixture.lead_ids[2]].includes(row.id)));
  const lineage=await context.request.get(origin+'/api/v1/recovery/imports/'+receipt.batch_id+'/reversal-preview',{headers});
  const assessment=await lineage.json();workflowRecords.reversal_assessment=assessment;
  check('actual_import_reversal_stays_unavailable',lineage.status()===200&&assessment.reversal_status==='UNAVAILABLE');
  await page.goto(origin+'/dashboard/recovery/visits?lead='+fixture.lead_ids[0],{waitUntil:'networkidle'});
  await page.getByRole('heading',{name:'Appointment booking unavailable',exact:true}).waitFor();
  check('actual_preview_booking_control_unavailable',await page.getByRole('button',{name:'Book 45-minute appointment',exact:true}).count()===0);
  const booked=await context.request.post(origin+'/api/v1/calendar/book',{headers,data:{lead_id:fixture.lead_ids[0],slot_start_utc:new Date(Date.now()+48*3600*1000).toISOString()}});
  check('actual_preview_booking_explicit_503',booked.status()===503&&(await booked.json()).detail?.code==='RECOVERY_BOOKING_UNAVAILABLE'&&booked.headers()['cache-control']?.includes('no-store'));
  const visit={id:fixture.past_visit_ids[0]};workflowRecords.meeting_id=visit.id;workflowRecords.visit_basis='SEEDED_PAST_SIMULATED_VISIT_NOT_BOOKING_EXECUTION';
  await page.getByRole('heading',{name:'1 recorded visits',exact:true}).waitFor();
  await page.getByRole('button',{name:'Evidence & corrections',exact:true}).click();
  await page.getByRole('heading',{name:'Evidence history & correction',exact:true}).waitFor();
  await page.getByLabel('What evidence supports this report?',{exact:true}).fill('Synthetic agent report for local workflow verification only.');
  const evidenceReply=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/evidence')&&r.request().method()==='POST');
  await page.getByRole('button',{name:'Record agent evidence',exact:true}).click();
  check('actual_agent_evidence_recorded',(await evidenceReply).status()===200);
  await page.getByText('AGENT REPORTED ATTENDED',{exact:true}).waitFor();
  const historyResponse=await context.request.get(origin+'/api/v1/calendar/bookings/'+visit.id+'/evidence',{headers});
  const history=await historyResponse.json();workflowRecords.evidence_ids=history.items.map(row=>row.id);
  check('actual_agent_evidence_not_independent',history.independently_verified===false&&history.attendance_status==='AGENT_REPORTED_ATTENDED'&&history.buyer_confirmation_status==='NOT_RECORDED');
  workflowRecords.agent_evidence_label_text=await page.locator('label[for="agent-evidence-kind"]').innerText();
  await page.getByLabel(/^Agent evidence type/).selectOption('AGENT_NOT_ATTENDED');
  await page.getByLabel(/^Correct an earlier agent report/).selectOption(history.items[0].id);
  await page.getByLabel('What evidence supports this report?',{exact:true}).fill('Synthetic correction; original report remains in evidence history.');
  const correctionReply=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/evidence')&&r.request().method()==='POST');
  await page.getByRole('button',{name:'Record agent evidence',exact:true}).click();
  check('actual_agent_correction_recorded',(await correctionReply).status()===200);
  await page.getByText('AGENT REPORTED NOT ATTENDED',{exact:true}).waitFor();
  const corrected=await(await context.request.get(origin+'/api/v1/calendar/bookings/'+visit.id+'/evidence',{headers})).json();
  check('actual_correction_retains_original',corrected.items.length===2&&corrected.items.some(row=>row.id===history.items[0].id)&&corrected.items.some(row=>row.supersedes_id===history.items[0].id)&&corrected.independently_verified===false);
  workflowRecords.evidence_ids=corrected.items.map(row=>row.id);
  const forbidden=await context.request.get(origin+'/api/v1/calendar/bookings/'+visit.id+'/evidence',{headers:{...auth,[orgHeader]:fixture.org_ids[1]}});
  check('actual_foreign_visit_evidence_denied',forbidden.status()===404);
  const date=new Date().toISOString().slice(0,10);
  const report=await context.request.get(origin+'/api/v1/recovery/results?start='+date+'&end='+date,{headers});
  const metrics=await report.json();
  check('actual_seeded_visits_not_real_attendance',report.status()===200&&metrics.booked_visits===0&&metrics.simulation.booked_visits===1&&metrics.buyer_self_reported_attended_visits===0&&metrics.independently_verified_attendance===null&&metrics.provider_cost===null&&metrics.roi===null);
  if(args['--extended']){
    extended=await auditRecoveryControls({page,context,origin,fixture,headers,check,output,label,workflowRecords,observePage,routeGuard});
    assert.ok(fixture.expired_bearer,'Private expired synthetic session required');
    const expiredContext=await context.browser().newContext({serviceWorkers:'block'});
    await expiredContext.route('**/*',routeGuard);
    try{
      const expiredPage=await expiredContext.newPage();observePage(expiredPage,{expectedAuthExpiry:true});
      await expiredPage.goto(origin+'/visit-response',{waitUntil:'networkidle'});
      await expiredPage.evaluate(({token,org})=>{
        localStorage.setItem('wefylabs_token',token);localStorage.setItem('wefylabs_org_id',org);
      },{token:fixture.expired_bearer,org:fixture.org_ids[0]});
      const rejected=expiredPage.waitForResponse(response=>new URL(response.url()).pathname.startsWith('/api/v1/')&&response.status()===401);
      await expiredPage.goto(origin+'/dashboard/recovery',{waitUntil:'networkidle'});
      check('signed_expired_session_rejected_by_actual_api',(await rejected).status()===401);
      await expiredPage.waitForFunction(()=>!localStorage.getItem('wefylabs_token')&&!localStorage.getItem('beetlelabs_token'));
      check('expired_session_clears_private_state',await expiredPage.getByRole('heading',{name:fixture.lead_names[0],exact:true}).count()===0);
      check('other_session_survives_expired_session_test',(await context.request.get(origin+'/api/v1/auth/me',{headers:auth})).status()===200);
    }finally{await expiredContext.close();}
    siblingPage=await context.newPage();observePage(siblingPage);
    await siblingPage.goto(origin+'/dashboard/recovery',{waitUntil:'networkidle'});
    await siblingPage.getByRole('heading',{name:fixture.lead_names[0],exact:true}).waitFor();
    check('second_tab_preserves_current_workspace',await siblingPage.evaluate(id=>localStorage.getItem('wefylabs_org_id')===id,fixture.org_ids[0]));
  }
  await page.screenshot({path:path.join(output,label+'-desktop.png'),fullPage:true,animations:'disabled'});
  await page.setViewportSize({width:375,height:1000});check('actual_mobile_fits',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.screenshot({path:path.join(output,label+'-mobile.png'),fullPage:true,animations:'disabled'});
  const logoutReply=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/v1/auth/logout');
  await page.getByRole('button',{name:'Sign out',exact:true}).click();
  check('actual_logout_accepted',(await logoutReply).status()===200);
  await page.getByRole('button',{name:'Sign in',exact:true}).waitFor();
  check('actual_logout_clears_private_context',await page.evaluate(()=>!localStorage.getItem('wefylabs_token')&&!localStorage.getItem('beetlelabs_token')
    &&!localStorage.getItem('wefylabs_org_id')&&!localStorage.getItem('beetlelabs_org_id')));
  const revoked=await context.request.get(origin+'/api/v1/auth/me',{headers:auth});
  check('actual_server_rejects_revoked_bearer',revoked.status()===401);
  if(siblingPage){
    await siblingPage.reload({waitUntil:'networkidle'});
    check('logout_removes_other_tab_private_records',await siblingPage.getByRole('heading',{name:fixture.lead_names[0],exact:true}).count()===0
      &&await siblingPage.evaluate(()=>!localStorage.getItem('wefylabs_token')&&!localStorage.getItem('wefylabs_org_id')));
    await siblingPage.close();
  }
  await page.screenshot({path:path.join(output,label+'-logout.png'),fullPage:true,animations:'disabled'});
  check('no_external_browser_page_requests',external===0);check('no_browser_runtime_errors',pageErrors.length===0);
  check('no_unclassified_console_errors',consoleEvents.every(event=>event.expected_negative_or_warning));
  result={successful:true,browser_identity:browserIdentity,extended,workflow_records:workflowRecords,checks,check_count:checks.length,api_calls:apiCalls,api_mocking_used:false,
    console_events:consoleEvents,network_failures:networkFailures,
    external_browser_page_requests:external,page_error_count:pageErrors.length,
    screenshots:[label+'-desktop.png',label+'-mobile.png',label+'-logout.png'],
    scope:'Actual frozen production frontend, default image API and existing synthetic PG/Redis; real password/JWT, permissioned synthetic import/reconciliation/replay, explicit booking unavailability and agent evidence/corrections on a seeded past simulated visit. No API response mocks, worker task/provider/operator/business or release acceptance.'};
}catch(error){result={successful:false,browser_identity:browserIdentity,extended,workflow_records:workflowRecords,checks,check_count:checks.length,error:String(error.message).slice(0,500),api_calls:apiCalls,
  console_events:consoleEvents,network_failures:networkFailures,
  api_mocking_used:false,external_browser_page_requests:external,page_error_count:pageErrors.length,
  scope:'Incomplete actual local synthetic import/evidence/API/browser journey; no final acceptance inferred.'};console.log('FAIL '+result.error);}
finally{try{if(context)await deadline(context.close(),'Browser close',10000);}catch(error){result={...result,successful:false,error:'Browser close failed'};}if(server)server.kill();}
await fs.writeFile(path.join(output,label+'.json'),JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({successful:result.successful,check_count:result.check_count}));process.exitCode=result.successful?0:1;
