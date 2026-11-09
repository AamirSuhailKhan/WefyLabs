// Actual rendered recovery pages, installed axe-core, real synthetic JWT/API.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const require=createRequire(path.join(root,'apps/web/package.json'));
const {chromium}=require('playwright-core');
const axePath=require.resolve('axe-core/axe.min.js');
const axeVersion=require('axe-core/package.json').version;
const state=JSON.parse(await fs.readFile(path.join(root,'docs/launch/demo.runtime.local.json'),'utf8'));
const origin=`http://127.0.0.1:${state.web_port}`;
const headers={Authorization:`Bearer ${state.owner_token}`,'X-WefyLabs-Organization-Id':state.organization_id};
const tags=['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice'];
let browser;const pages=[];let error;
try{
  const response=await fetch(origin+'/api/v1/recovery/queue',{headers,signal:AbortSignal.timeout(15000)});
  if(!response.ok)throw new Error('Actual queue API unavailable: '+response.status);
  const queue=await response.json();
  if(!queue.items.length)throw new Error('Run the full synthetic browser scenario first; a real imported contact is required.');
  browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  await context.route('**/*',route=>{const url=new URL(route.request().url());return ['127.0.0.1','localhost'].includes(url.hostname)?route.continue():route.abort();});
  await context.addInitScript(({token,org})=>{localStorage.setItem('wefylabs_token',token);localStorage.setItem('wefylabs_org_id',org);},
    {token:state.owner_token,org:state.organization_id});
  const page=await context.newPage();page.setDefaultTimeout(45000);
  async function scan(name,route,title,expand){
    await page.goto(origin+route);await page.getByRole('heading',{name:title,exact:true}).waitFor();
    await page.locator('[role="status"]').filter({hasText:'Loading current workspace records'}).waitFor({state:'hidden'});
    if(expand)await expand();
    await page.addScriptTag({path:axePath});
    const result=await page.evaluate(async tags=>window.axe.run(document,{runOnly:{type:'tag',values:tags}}),tags);
    await page.keyboard.press('Tab');
    const keyboard=await page.evaluate(()=>{const active=document.activeElement;const style=getComputedStyle(active);return {
      focused_tag:active.tagName,focus_outline_style:style.outlineStyle,focus_outline_width:style.outlineWidth,
      focused_target_visible:active.getBoundingClientRect().height>0};});
    const mobile=[];
    for(const width of [375,320]){
      await page.setViewportSize({width,height:812});
      mobile.push({width,document_width:await page.evaluate(()=>document.documentElement.scrollWidth),
        no_horizontal_overflow:await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)});
    }
    await page.setViewportSize({width:1440,height:1000});
    const compact=rows=>rows.map(row=>({id:row.id,impact:row.impact,help:row.help,help_url:row.helpUrl,
      tags:row.tags,nodes:row.nodes.map(node=>({targets:node.target,summary:node.failureSummary}))}));
    pages.push({name,route,violations:compact(result.violations),incomplete:compact(result.incomplete),
      passed_rules:result.passes.length,inapplicable_rules:result.inapplicable.length,keyboard,mobile});
    console.log(`${name}: ${result.violations.length} violations; ${result.incomplete.length} manual checks`);
  }
  await scan('Recovery queue','/dashboard/recovery','Every contact has a next step.');
  await scan('Permissioned import','/dashboard/recovery','Every contact has a next step.',
    ()=>page.getByRole('button',{name:'Import permissioned CSV',exact:true}).click());
  await scan('Lead review',`/dashboard/recovery/leads/${queue.items[0].id}`,queue.items[0].name);
  await scan('Visits and evidence','/dashboard/recovery/visits','A booking is the beginning.');
  await scan('Results and trust','/dashboard/recovery/results','Numbers you can explain.');
  await scan('Guest invalid link','/visit-response','Will you attend this visit?');
}catch(value){error=String(value?.stack||value).replaceAll(state.owner_token,'[REDACTED_SYNTHETIC_JWT]');}
finally{if(browser)await browser.close();}
const result={successful:!error&&pages.length===6&&pages.every(page=>page.violations.length===0&&page.mobile.every(probe=>probe.no_horizontal_overflow)),
  source_identity:state.source_identity,frontend_mode:state.production_build?'production':'development',axe_version:axeVersion,tags,
  harness_sha256:createHash('sha256').update(await fs.readFile(fileURLToPath(import.meta.url))).digest('hex'),
  run_at_utc:new Date().toISOString(),pages,error,
  scope:'Rendered headless Edge; real synthetic API/JWT; installed axe rules plus first-tab focus and320/375px overflow probes; no suppressed axe rules',
  limits:['Automated scan is not full WCAG conformance. Incomplete findings require human review.',
    'Complete keyboard workflows, screen-reader output, zoom/reflow, semantic translation and assistive-device testing remain open.'],
  sources:['https://github.com/dequelabs/axe-core/blob/develop/doc/API.md']};
await fs.writeFile(path.join(root,'docs/launch/evidence/recovery-accessibility.json'),JSON.stringify(result,null,2));
console.log(JSON.stringify({successful:result.successful,pages:pages.length,error},null,2));process.exitCode=result.successful?0:1;
