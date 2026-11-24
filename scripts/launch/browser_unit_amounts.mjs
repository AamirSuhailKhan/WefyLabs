// Actual rendered unit form and exact recorded amounts; no API/auth response mocks.
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash,randomUUID} from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const require=createRequire(path.join(root,'apps/web/package.json'));
const {chromium}=require('playwright-core');
const state=JSON.parse(await fs.readFile(path.join(root,'docs/launch/demo.runtime.local.json'),'utf8'));
assert.ok(state.production_build&&!state.stopped,'A running owned production demo is required');
assert.ok(Number.isInteger(state.web_port)&&state.web_port>0&&state.web_port<65536);
const origin=`http://127.0.0.1:${state.web_port}`;
const output=path.join(root,'docs/launch/evidence');
const label=process.argv[2]||'unit-amounts-browser';assert.match(label,/^[a-zA-Z0-9_-]+$/);
const screenshotDir=path.join(output,label);await fs.mkdir(screenshotDir,{recursive:true});
const checks=[];const errors=[];const captures=[];const widths=[];let failure;let browser;
const started=performance.now();
function check(name,condition=true){assert.ok(condition,name);checks.push(name);console.log('PASS '+name);}
async function api(route,body){
  return fetch(origin+'/api/v1'+route,{headers:{Authorization:`Bearer ${state.owner_token}`,
    'X-WefyLabs-Organization-Id':state.organization_id,'Content-Type':'application/json'},
    method:body?'POST':'GET',body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(20000),redirect:'error'});
}
try{
  for(let i=0;i<60;i++){
    try{if((await api('/openapi.json')).ok)break;}catch{}
    await new Promise(resolve=>setTimeout(resolve,1000));
  }
  const projectResponse=await api('/inventory/projects',{project_name:'Synthetic exact amounts '+randomUUID(),city:'Synthetic City'});
  check('Synthetic project created through actual authenticated API',projectResponse.status===201);
  const project=await projectResponse.json();
  browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  await context.route('**/*',route=>['127.0.0.1','localhost'].includes(new URL(route.request().url()).hostname)?route.continue():route.abort());
  await context.addInitScript(({token,org})=>{
    localStorage.setItem('wefylabs_token',token);localStorage.setItem('wefylabs_org_id',org);
  },{token:state.owner_token,org:state.organization_id});
  const page=await context.newPage();page.setDefaultTimeout(45000);page.setDefaultNavigationTimeout(120000);
  page.on('pageerror',error=>errors.push(error.message));
  await page.goto(origin+'/dashboard/inventory');
  await page.getByRole('button',{name:'Add Unit',exact:true}).waitFor();
  await page.getByRole('button',{name:'Add Unit',exact:true}).click();
  const dialog=page.getByRole('dialog',{name:'Add Inventory Unit'});
  await dialog.waitFor();
  for(const label of ['Unit Number','Floor No.','Carpet (sqft)','Facing','Recorded base amount','Recorded total amount','Recorded currency code']){
    check(label+' starts without fabricated data',await dialog.getByLabel(label,{exact:true}).inputValue()==='');
  }
  check('Unit type requires an explicit choice',await dialog.getByLabel('Unit Type / BHK',{exact:true}).inputValue()==='');
  check('Amount fields preserve decimal strings',await dialog.getByLabel('Recorded total amount',{exact:true}).getAttribute('type')==='text');
  for(const width of [320,375,768,1440]){
    await page.setViewportSize({width,height:900});
    const fits=await dialog.evaluate(element=>element.scrollWidth<=element.clientWidth);
    widths.push({width,dialog_has_no_horizontal_overflow:fits});check('Unit dialog fits '+width+'px',fits);
  }
  await page.setViewportSize({width:1440,height:1000});
  await page.screenshot({path:path.join(screenshotDir,'01-blank-form.png'),fullPage:false});captures.push('01-blank-form.png');
  await dialog.getByLabel('Unit Number',{exact:true}).fill('Synthetic exact unit');
  await dialog.getByLabel('Unit Type / BHK',{exact:true}).selectOption('2 BHK');
  await dialog.getByLabel('Recorded total amount',{exact:true}).fill('9007199254740993.12');
  await dialog.getByLabel('Recorded base amount',{exact:true}).fill('0');
  await dialog.getByLabel('Recorded currency code',{exact:true}).fill('XYZ');
  let responseWait=page.waitForResponse(response=>response.url().includes(`/inventory/projects/${project.id}/units`)
    &&response.request().method()==='POST');
  await dialog.getByRole('button',{name:'Save Unit',exact:true}).click();
  let response=await responseWait;
  check('Unsupported currency is rejected by actual API',response.status()===422);
  const afterDenied=await (await api(`/inventory/projects/${project.id}/units`)).json();
  check('Rejected form creates no unit',afterDenied.total===0);
  await dialog.getByLabel('Recorded currency code',{exact:true}).fill('USD');
  responseWait=page.waitForResponse(response=>response.url().includes(`/inventory/projects/${project.id}/units`)
    &&response.request().method()==='POST');
  await dialog.getByRole('button',{name:'Save Unit',exact:true}).click();response=await responseWait;
  check('Explicit exact amount is accepted by actual API',response.status()===201);
  const payload=response.request().postDataJSON();const receipt=await response.json();
  check('Browser sends exact decimal strings and explicit currency',payload.total_price==='9007199254740993.12'&&payload.base_price==='0'&&payload.currency==='USD');
  check('API returns exact recorded amount and unverified provenance',receipt.total_price==='9007199254740993.1200'&&receipt.price_evidence_status==='RECORDED_UNVERIFIED');
  await dialog.waitFor({state:'hidden'});
  const row=page.getByRole('row').filter({hasText:'Synthetic exact unit'});
  await row.getByText('USD 9,007,199,254,740,993.1200',{exact:true}).waitFor();
  check('Table preserves all large decimal digits and currency');
  await row.getByText('Base: USD 0.0000',{exact:true}).waitFor();check('Explicit zero remains visible');
  await row.click();await page.getByText('Recorded amounts',{exact:true}).waitFor();
  await page.getByText('Floor — · Not recorded',{exact:true}).waitFor();
  check('Missing floor and facing are not invented');
  await page.getByText('Stored amounts and currency labels have unverified sources. These records do not establish a current offer or revenue.',{exact:true}).waitFor();
  check('Detail makes the price evidence limitation visible');
  check('No authoritative price or committed revenue claims',await page.getByText(/Authoritative Price Sheet|Total Published Price|Committed revenue/).count()===0);
  await page.screenshot({path:path.join(screenshotDir,'02-exact-record.png'),fullPage:false});captures.push('02-exact-record.png');
  await page.reload();await page.getByRole('button',{name:'Add Unit',exact:true}).click();
  await dialog.waitFor();
  check('Next create starts with blank prices and currency',await dialog.getByLabel('Recorded total amount',{exact:true}).inputValue()===''&&await dialog.getByLabel('Recorded currency code',{exact:true}).inputValue()==='');
  await dialog.getByRole('button',{name:'Close add unit dialog'}).click();
  check('No browser runtime errors',errors.length===0);
}catch(error){
  failure=String(error?.stack||error);
  for(const [key,value] of Object.entries(state))if(key.endsWith('_token')&&typeof value==='string')failure=failure.replaceAll(value,'[REDACTED_SYNTHETIC_JWT]');
}finally{if(browser)await browser.close();}
const result={successful:!failure,run_at_utc:new Date().toISOString(),duration_seconds:+((performance.now()-started)/1000).toFixed(2),
  checks,widths,captures,error:failure||null,browser_runtime_errors:errors,source_identity:state.source_identity,
  harness_sha256:createHash('sha256').update(await fs.readFile(fileURLToPath(import.meta.url))).digest('hex'),
  frontend_mode:'production',scope:'Headless Edge; actual synthetic JWT/API/PostgreSQL; external browser requests blocked; no API/auth response mocks',
  limits:['No real listing rights, provider calls, quote, FX or revenue proof.','Width checks are not full accessibility acceptance.']};
await fs.writeFile(path.join(output,label+'.json'),JSON.stringify(result,null,2));
console.log(JSON.stringify({successful:result.successful,checks:checks.length,error:result.error},null,2));
process.exitCode=result.successful?0:1;
