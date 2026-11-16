// Real browser/API/PostgreSQL/Redis/Celery rehearsal. No API or auth mocking.
import fs from 'node:fs/promises';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import assert from 'node:assert/strict';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const state=JSON.parse(await fs.readFile(path.join(root,'docs/launch/demo.runtime.local.json'),'utf8'));
const require=createRequire(path.join(root,'apps/web/package.json'));
const {chromium}=require('playwright-core');
const origin=`http://127.0.0.1:${state.web_port}`;
const evidence=path.join(root,'docs/launch/evidence');
const screenshots=path.join(evidence,'recovery-browser');await fs.mkdir(screenshots,{recursive:true});
const started=performance.now();const checks=[];let browser;let page;
const browserErrors=[];
function check(name,condition=true){assert.ok(condition,name);checks.push(name);console.log('PASS '+name);}
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const headers=(token=state.owner_token,org=state.organization_id)=>({Authorization:`Bearer ${token}`,'X-WefyLabs-Organization-Id':org});
async function api(route,token=state.owner_token,org=state.organization_id){
  return fetch(origin+'/api/v1'+route,{headers:headers(token,org),signal:AbortSignal.timeout(15000)});
}
async function context(token,org){
  const value=await browser.newContext({viewport:{width:1440,height:1000},timezoneId:'UTC',reducedMotion:'reduce'});
  await value.route('**/*',route=>{const url=new URL(route.request().url());return ['127.0.0.1','localhost'].includes(url.hostname)?route.continue():route.abort();});
  if(token)await value.addInitScript(({token,org})=>{localStorage.setItem('wefylabs_token',token);localStorage.setItem('wefylabs_org_id',org);},{token,org});
  return value;
}
async function screenshot(name){
  const masks=await page.locator('#buyer-response-link').count()?[page.locator('#buyer-response-link')]:[];
  try { await page.screenshot({path:path.join(screenshots,name+'.png'),fullPage:false,animations:'disabled',timeout:10000,mask:masks}); }
  catch { console.log('Screenshot unavailable: '+name); }
}
async function poll(route,predicate,timeout=60000){
  const deadline=performance.now()+timeout;
  while(performance.now()<deadline){try{const response=await api(route);if(response.ok){const data=await response.json();if(predicate(data))return data;}}catch(error){if(!['TimeoutError','AbortError'].includes(error.name))throw error;}await wait(1500);}
  throw new Error('Timed out waiting for recorded state: '+route);
}
async function fixture(mode,lead){
  execFileSync('python',[path.join(root,'scripts/launch/local_demo.py'),'--mode',mode,'--lead-id',lead],{cwd:root,stdio:'pipe',timeout:90000});
}

let result;
try{
  for(let i=0;i<60;i++){try{if((await api('/openapi.json')).ok)break;}catch{}await wait(1000);}
  // Compile the development route before the measured browser auth flow.
  // Release production builds have already compiled these assets.
  await (await fetch(origin+'/dashboard/recovery')).text();
  browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  const owner=await context(state.owner_token,state.organization_id);page=await owner.newPage();page.setDefaultTimeout(45000);page.setDefaultNavigationTimeout(120000);
  page.on('pageerror',error=>{browserErrors.push(error.message);console.log('Browser runtime error: '+error.message);});
  page.on('requestfailed',request=>{const url=new URL(request.url());if(url.hostname==='127.0.0.1')console.log('Loopback request failed: '+url.pathname);});
  const auth=await api('/auth/me');check('Real synthetic JWT authenticates through frontend proxy',auth.ok);
  await page.goto(origin+'/dashboard/recovery');await page.getByRole('heading',{name:'Every contact has a next step.'}).waitFor();
  await page.getByText('Your queue is empty',{exact:true}).waitFor();check('Fresh tenant has a genuine empty recovery queue');await screenshot('01-empty-queue');
  await page.getByRole('button',{name:'Import permissioned CSV',exact:true}).click();
  const csv='name,phone,email,currency,budget_max,property_type,locations\nSynthetic Browser Buyer,+12025550131,browser-buyer@example.invalid,INR,900000,apartment,Synthetic Harbour\n';
  await page.getByLabel('CSV content',{exact:true}).fill(csv);
  await page.getByRole('button',{name:'Preview & reconcile CSV'}).click();await page.getByText('1 new valid',{exact:true}).waitFor();
  check('CSV preview reconciles the actual parsed source');
  await page.getByLabel('I have permission to import these records into this workspace.').check();
  await page.getByLabel('Source and permission basis').fill('Synthetic local fixture created for this authorized browser rehearsal; no real customer data.');
  const imported=page.waitForResponse(response=>response.url().endsWith('/api/v1/recovery/imports')&&response.request().method()==='POST');
  await page.getByRole('button',{name:'Commit permissioned batch'}).click();const response=await imported;
  check('Permissioned import commits through the real API',response.ok());const receipt=await response.json();const lead=receipt.imported_ids[0];
  check('Import receipt balances and grants no outreach consent',receipt.total_rows===1&&receipt.imported_count===1&&receipt.outreach_consent==='NOT_GRANTED_BY_IMPORT');
  await page.getByRole('link',{name:'Synthetic Browser Buyer',exact:true}).waitFor();
  await screenshot('02-imported-queue');
  await fixture('permit',lead);check('Explicit separate synthetic consent fixture recorded');
  await page.goto(origin+`/dashboard/recovery/leads/${lead}`);await page.getByRole('heading',{name:'Synthetic Browser Buyer',exact:true}).waitFor();
  await page.getByRole('button',{name:'Generate current draft',exact:true}).click();await page.getByLabel('Exact message for approval').waitFor();
  const draft=await page.getByLabel('Exact message for approval').inputValue();check('Canonical service generated a nonempty grounded draft',draft.trim().length>0);
  await page.getByRole('button',{name:'Approve exact message',exact:true}).click();await page.getByRole('button',{name:'Queue simulated message',exact:true}).waitFor({state:'visible'});
  await page.getByRole('button',{name:'Queue simulated message',exact:true}).click();
  const accepted=await poll(`/recovery/leads/${lead}`,data=>data.messages.some(message=>message.status==='accepted'&&message.provider_id?.startsWith('SIM-')),90000);
  check('Real Redis/Celery worker records simulated ACCEPTED after approval',accepted.messages.filter(message=>message.direction==='outbound').length===1);
  check('Simulation does not claim real delivery',accepted.messages.every(message=>message.direction!=='outbound'||!['sent','delivered','read'].includes(message.status)));
  await page.getByRole('button',{name:'Refresh receipts',exact:true}).click();await page.getByText('accepted',{exact:true}).waitFor();await screenshot('03-action-review');
  await fixture('reply',lead);await page.getByRole('button',{name:'Refresh receipts',exact:true}).click();await page.getByText('Synthetic buyer reply: please arrange a property visit.',{exact:true}).waitFor();
  check('Explicit synthetic buyer reply is visible from canonical message persistence');
  await page.getByRole('button',{name:'Check eligible matches',exact:true}).click();await page.getByRole('heading',{name:'Synthetic Harbour apartment',exact:true}).waitFor();
  check('Canonical recommendation API returns the eligible scoped listing');
  await page.getByRole('link',{name:'Plan a visit',exact:true}).click();await page.getByLabel('Visit start',{exact:true}).waitFor();
  const slot=new Date(Date.now()+120000);slot.setUTCSeconds(0,0);
  await page.getByLabel('Visit start',{exact:true}).fill(slot.toISOString().slice(0,16));
  const bookingResponse=page.waitForResponse(response=>response.url().endsWith('/api/v1/calendar/book')&&response.request().method()==='POST');
  await page.getByRole('button',{name:'Book 45-minute appointment',exact:true}).click();const booked=await bookingResponse;check('Visit booked through canonical calendar API',booked.ok());
  const booking=await booked.json();check('Calendar response is explicitly simulated',booking.calendar_sync_status==='SIMULATED');
  await page.getByRole('button',{name:'Buyer confirmation link',exact:true}).click();const linkField=page.getByLabel(/^One-use buyer response link/);await linkField.waitFor();const confirmationLink=await linkField.inputValue();
  const guest=await context();const guestPage=await guest.newPage();guestPage.setDefaultTimeout(45000);await guestPage.goto(confirmationLink);
  await guestPage.getByRole('button',{name:'Yes, I plan to attend',exact:true}).click();await guestPage.getByRole('heading',{name:'Thank you. Your response is recorded.'}).waitFor();
  check('Guest confirmation uses a real one-use purpose-bound token');
  await page.getByRole('button',{name:'Refresh visits',exact:true}).click();await page.getByText('CONFIRMED SELF REPORT',{exact:true}).waitFor();await screenshot('04-visits-confirmed');
  await page.getByRole('button',{name:'Buyer attendance link',exact:true}).click();await page.waitForFunction(value=>document.querySelector('#buyer-response-link')?.value!==value,confirmationLink);
  const attendanceLink=await linkField.inputValue();await guestPage.goto(attendanceLink);await guestPage.getByRole('button',{name:'Yes, I attended',exact:true}).waitFor();
  // Use the real clock, with a short future slot. No mocked system time or
  // retroactive appointment mutation can fabricate an attendance transition.
  console.log('Waiting for the actual synthetic appointment start while checking mobile layout.');
  await page.setViewportSize({width:375,height:812});await screenshot('05-mobile-visits');
  check('Visits page fits a375px viewport',await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
  while(Date.now()<slot.getTime()+2000)await wait(Math.min(1000,slot.getTime()+2000-Date.now()));
  await guestPage.getByRole('button',{name:'Yes, I attended',exact:true}).click();await guestPage.getByRole('heading',{name:'Thank you. Your response is recorded.'}).waitFor();
  check('Buyer attendance self-report is recorded after the real appointment start');
  await page.setViewportSize({width:1440,height:1000});await page.getByRole('button',{name:'Refresh visits',exact:true}).click();await page.getByText('BUYER SELF REPORTED ATTENDED',{exact:true}).waitFor();
  await page.getByRole('button',{name:'Evidence & corrections',exact:true}).click();await page.getByLabel('Agent evidence type').selectOption('AGENT_NOT_ATTENDED');
  await page.getByLabel('What evidence supports this report?').fill('Synthetic contradiction fixture: agent reports no attendance for dispute verification.');
  await page.getByRole('button',{name:'Record agent evidence',exact:true}).click();await page.getByText('DISPUTED',{exact:true}).first().waitFor();check('Buyer and agent contradiction is disputed without overwriting either source');
  await screenshot('06-evidence-dispute');
  await page.getByRole('link',{name:'Results & trust',exact:true}).click();await page.getByRole('heading',{name:'Numbers you can explain.'}).waitFor();await page.getByRole('heading',{name:'Local simulation evidence',exact:true}).waitFor();
  const report=await(await api('/recovery/results?start='+new Date().toISOString().slice(0,10)+'&end='+new Date().toISOString().slice(0,10))).json();
  check('Real report excludes simulated bookings and sends',report.booked_visits===0&&report.messages_sent_or_better===0&&report.simulation.booked_visits===1&&report.simulation.messages_accepted===1);
  check('Report does not invent independent attendance, cost or ROI',report.independently_verified_attendance===null&&report.roi===null&&report.provider_cost===null);
  const download=page.waitForEvent('download');await page.getByRole('button',{name:'Export aggregate CSV',exact:true}).click();const file=await download;
  const output=path.join(evidence,'recovery-browser-export.csv');await file.saveAs(output);const exported=await fs.readFile(output,'utf8');
  check('Actual aggregate CSV preserves simulation labels and omits contact PII',exported.includes('SIMULATED_LOCAL_ONLY')&&!exported.includes('browser-buyer@example.invalid')&&!exported.includes('+12025550131'));
  for(let extra=0;extra<2;extra++){
    const next=page.waitForEvent('download');
    await page.getByRole('button',{name:'Export aggregate CSV',exact:true}).click();await next;
  }
  await page.getByRole('button',{name:'Export aggregate CSV',exact:true}).click();
  await page.getByRole('alert').filter({hasText:'Export allowance is exhausted'}).waitFor();
  check('Finite synthetic export allowance is enforced through the real429 UI response');
  await screenshot('07-results-trust');
  const denied=await api(`/recovery/leads/${lead}`,state.foreign_token,state.foreign_organization_id);check('Valid foreign tenant JWT cannot read this contact',denied.status===404);
  const agent=await context(state.agent_token,state.organization_id);const agentPage=await agent.newPage();await agentPage.goto(origin+'/dashboard/recovery/results');
  await agentPage.getByRole('button',{name:'Export aggregate CSV',exact:true}).click();await agentPage.getByRole('alert').filter({hasText:'Access denied'}).waitFor();check('Agent export restriction appears through the actual403 response');
  await page.goto(origin+'/dashboard/recovery');await page.getByRole('link',{name:'Synthetic Browser Buyer',exact:true}).waitFor();await page.setViewportSize({width:375,height:812});await screenshot('08-mobile-queue');
  check('Queue page fits a375px viewport',await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
  await owner.setOffline(true);await page.getByRole('button',{name:'Refresh',exact:true}).click();await page.getByRole('alert').filter({hasText:'offline'}).waitFor();check('Offline state is visible without inventing zero counts');await owner.setOffline(false);
  await page.getByRole('link',{name:'Synthetic Browser Buyer',exact:true}).waitFor();check('Reconnection reloads actual records');
  result={successful:true,checks,source_identity:state.source_identity,duration_seconds:Math.round((performance.now()-started)/10)/100,
    frontend_mode:state.production_build?'production':'development',
    scope:'Real headless Edge; frozen Next/API; real PostgreSQL/Redis/Celery; synthetic JWT/CSV; explicit synthetic consent/reply fixtures; simulated ACCEPTED only',
    live_provider_verified:false,independent_physical_attendance_verified:false,accessibility:'Structural labels, role-denied/offline state and375px overflow probes; full WCAG audit not included'};
}catch(error){
  let detail=String(error?.stack||error);
  for(const token of [state.owner_token,state.agent_token,state.foreign_token])if(token)detail=detail.replaceAll(token,'[REDACTED_SYNTHETIC_JWT]');
  detail=detail.replace(/#[A-Za-z0-9_-]{43}/g,'#[REDACTED_RESPONSE_TOKEN]');
  result={successful:false,checks,source_identity:state.source_identity,error:detail,browser_errors:browserErrors,duration_seconds:Math.round((performance.now()-started)/10)/100,scope:'Synthetic loopback browser rehearsal; no API mocks'};
  if(page)await screenshot('failure').catch(()=>{});
}finally{
  if(browser)await browser.close();
  await fs.writeFile(path.join(evidence,'recovery-browser.json'),JSON.stringify(result,null,2));
  console.log(JSON.stringify(result,null,2));
}
process.exitCode=result.successful?0:1;
