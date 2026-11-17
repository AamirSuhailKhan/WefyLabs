// Rendered Edge with real synthetic API/JWT; no API/auth response mocks.
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash,randomUUID} from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const require=createRequire(path.join(root,'apps/web/package.json'));
const {chromium}=require('playwright-core');
const axePath=require.resolve('axe-core/axe.min.js');
const state=JSON.parse(await fs.readFile(path.join(root,'docs/launch/demo.runtime.local.json'),'utf8'));
assert.ok(state.production_build&&!state.stopped,'A running owned production demo is required');
assert.ok(Number.isInteger(state.web_port)&&state.web_port>0&&state.web_port<65536);
const origin=`http://127.0.0.1:${state.web_port}`;
const output=path.join(root,'docs/launch/evidence');
const screenshots=path.join(output,'bi-browser');await fs.mkdir(screenshots,{recursive:true});
const checks=[];const scans=[];const errors=[];const captures=[];let browser;let failure;
const started=performance.now();
const tags=['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice'];
function check(name,condition=true){assert.ok(condition,name);checks.push(name);console.log('PASS '+name);}
async function api(route,token=state.owner_token,org=state.organization_id){
  return fetch(origin+'/api/v1'+route,{headers:{Authorization:`Bearer ${token}`,
    'X-WefyLabs-Organization-Id':org},signal:AbortSignal.timeout(15000),redirect:'error'});
}
async function scan(page,name){
  await page.addScriptTag({path:axePath});
  const result=await page.evaluate(async tags=>window.axe.run(document,{runOnly:{type:'tag',values:tags}}),tags);
  const compact=rows=>rows.map(row=>({id:row.id,impact:row.impact,help:row.help,help_url:row.helpUrl,
    nodes:row.nodes.map(node=>({target:node.target,failure_summary:node.failureSummary}))}));
  const mobile=[];
  for(const width of [375,320,768,1024]){
    await page.setViewportSize({width,height:812});
    mobile.push({width,document_width:await page.evaluate(()=>document.documentElement.scrollWidth),
      no_horizontal_overflow:await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)});
  }
  scans.push({name,violations:compact(result.violations),incomplete:compact(result.incomplete),mobile});
  check(name+' has no automated accessibility violations',result.violations.length===0);
  check(name+' fits320/375/768/1024px',mobile.every(probe=>probe.no_horizontal_overflow));
  await page.setViewportSize({width:1440,height:1000});
}
async function context(token){
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  await context.route('**/*',route=>['127.0.0.1','localhost'].includes(new URL(route.request().url()).hostname)?route.continue():route.abort());
  await context.addInitScript(({token,org})=>{localStorage.setItem('wefylabs_token',token);
    localStorage.setItem('wefylabs_org_id',org);},{token,org:state.organization_id});
  return context;
}
async function screenshot(page,name){
  try{
    await page.screenshot({path:path.join(screenshots,name+'.png'),fullPage:false,animations:'disabled',timeout:10000});
    captures.push({name,available:true});
  }catch(error){captures.push({name,available:false,error_type:error.name});console.log('Screenshot unavailable: '+name);}
}
try{
  const response=await api('/bi/executive-summary');check('Real owner JWT and BI API succeed',response.ok);
  const data=await response.json();
  check('Financial values are actual JSON nulls',['revenue_ytd','pipeline_total_value',
    'avg_customer_acquisition_cost','marketing_campaign_roi_pct','conversion_rate_overall_pct'].every(key=>data[key]===null));
  check('Summary is scoped and noncacheable',data.organization_id===state.organization_id&&response.headers.get('cache-control')==='no-store');
  browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  const owner=await context(state.owner_token);const page=await owner.newPage();page.setDefaultTimeout(45000);
  page.on('pageerror',error=>errors.push(error.message));
  await page.goto(origin+'/dashboard/analytics/executive');
  await page.getByRole('heading',{name:'Recorded workspace analytics',exact:true}).waitFor();
  await page.getByRole('status').filter({hasText:'Selected workspace contacts.'}).waitFor();
  const total=page.getByRole('heading',{name:'Recorded contacts',exact:true}).locator('..').locator('p').first();
  check('Rendered count equals the actual scoped API count',await total.innerText()===data.lead_counts.total.toLocaleString('en-US'));
  const financial=page.getByRole('region',{name:'Financial evidence'});
  check('All four financial cards preserve Unknown',await financial.getByText('Unknown',{exact:true}).count()===4);
  check('No invented commission or fixed CAC/ROI appears',!(/Est\. Commission|\b420\b|\b348\b/).test(await financial.innerText()));
  const snapshotResponse=page.waitForResponse(response=>response.url().endsWith('/api/v1/bi/ask-nl-query'));
  await page.getByRole('button',{name:'Load recorded counts',exact:true}).click();
  const snapshot=await snapshotResponse;check('Snapshot button uses the actual permissioned API',snapshot.ok());
  const counts=await snapshot.json();
  await page.getByText(counts.explanation_markdown,{exact:true}).waitFor();
  check('Snapshot is labelled not generated',counts.analysis_status==='NOT_GENERATED');
  check('Snapshot count matches current recorded view',counts.data_points.find(point=>point.category==='Total Leads').count===data.lead_counts.total);
  await scan(page,'Recorded BI and snapshot');
  await screenshot(page,'01-recorded');
  await page.setViewportSize({width:375,height:812});
  await screenshot(page,'02-mobile');
  await page.setViewportSize({width:1440,height:1000});
  const denied=page.waitForResponse(response=>response.url().endsWith('/api/v1/bi/executive-summary')&&response.status()===403);
  await page.evaluate(org=>{localStorage.setItem('wefylabs_org_id',org);
    window.dispatchEvent(new CustomEvent('wefylabs:org_changed'));},randomUUID());
  await denied;await page.getByRole('alert').filter({hasText:'You do not belong to the selected organization.'}).waitFor();
  check('Forbidden workspace shows unavailable instead of stale count',await total.innerText()==='Unavailable');
  check('Prior workspace snapshot clears on selection change',await page.getByText(counts.explanation_markdown,{exact:true}).count()===0);
  await scan(page,'Denied BI workspace');
  await screenshot(page,'03-denied');
  const restored=page.waitForResponse(response=>response.url().endsWith('/api/v1/bi/executive-summary')&&response.ok());
  await page.evaluate(org=>{localStorage.setItem('wefylabs_org_id',org);
    window.dispatchEvent(new CustomEvent('wefylabs:org_changed'));},state.organization_id);
  await restored;await page.getByRole('status').filter({hasText:'Selected workspace contacts.'}).waitFor();
  check('Valid workspace recovers after actual403',await total.innerText()===data.lead_counts.total.toLocaleString('en-US'));
  const agentResponse=await api('/bi/executive-summary',state.agent_token);check('Current agent can read assigned-only BI',agentResponse.ok);
  const agentData=await agentResponse.json();
  check('Agent scope is explicit',agentData.statistics_scope==='ASSIGNED_CONTACTS');
  const agent=await context(state.agent_token);const agentPage=await agent.newPage();agentPage.setDefaultTimeout(45000);
  agentPage.on('pageerror',error=>errors.push(error.message));
  await agentPage.goto(origin+'/dashboard/analytics/executive');
  await agentPage.getByRole('status').filter({hasText:'Your assigned contacts.'}).waitFor();
  check('Agent screen shows actual assigned count',await agentPage.getByRole('heading',{name:'Recorded contacts',exact:true})
    .locator('..').locator('p').first().innerText()===agentData.lead_counts.total.toLocaleString('en-US'));
  check('Desktop and mobile rendered artifacts are available',captures.filter(row=>row.available&&['01-recorded','02-mobile'].includes(row.name)).length===2);
  check('No browser runtime errors',errors.length===0);
}catch(error){
  failure=String(error?.stack||error);
  for(const [key,value] of Object.entries(state))if(key.endsWith('_token')&&typeof value==='string')failure=failure.replaceAll(value,'[REDACTED_SYNTHETIC_JWT]');
}finally{if(browser)await browser.close();}
const result={successful:!failure,run_at_utc:new Date().toISOString(),duration_seconds:+((performance.now()-started)/1000).toFixed(2),
  checks,scans,captures,error:failure||null,browser_runtime_errors:errors,source_identity:state.source_identity,
  harness_sha256:createHash('sha256').update(await fs.readFile(fileURLToPath(import.meta.url))).digest('hex'),
  frontend_mode:'production',axe_version:require('axe-core/package.json').version,
  scope:'Headless Edge; actual synthetic JWT/API/PostgreSQL; external browser requests blocked; no API/auth response mocking',
  limits:['No live provider or actual financial outcome.','Automated axe and width probes do not establish full accessibility conformance.',
    'Full keyboard/screen-reader/zoom and broader application checks remain open.']};
await fs.writeFile(path.join(output,'bi-browser.json'),JSON.stringify(result,null,2));
console.log(JSON.stringify({successful:result.successful,checks:checks.length,error:result.error},null,2));
process.exitCode=result.successful?0:1;
