// Real synthetic session against the owned frozen local production demo.
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../..');
const require=createRequire(path.join(root,'apps/web/package.json'));
const {chromium}=require('playwright-core');
const state=JSON.parse(await fs.readFile(path.join(root,'docs/launch/demo.runtime.local.json'),'utf8'));
assert.ok(state.production_build&&!state.stopped,'An owned running frozen production demo is required');
assert.ok(Number.isInteger(state.web_port)&&state.web_port>0&&state.web_port<65536);
const origin=`http://127.0.0.1:${state.web_port}`;
const out=path.join(root,'docs/launch/evidence');
const checks=[], requests=[], errors=[], scans=[], widths=[];
let browser, failure;
const started=performance.now();
function check(name,condition){assert.ok(condition,name);checks.push(name);console.log('PASS '+name);}
try {
  browser=await chromium.launch({channel:'msedge',headless:true});
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  await context.route('**/*',route=>['127.0.0.1','localhost'].includes(new URL(route.request().url()).hostname)?route.continue():route.abort());
  await context.addInitScript(({token,org})=>{localStorage.setItem('wefylabs_token',token);localStorage.setItem('wefylabs_org_id',org);},
    {token:state.owner_token,org:state.organization_id});
  const page=await context.newPage();
  page.on('pageerror',error=>errors.push({name:error.name,message:error.message.slice(0,300)}));
  page.on('request',request=>{const url=new URL(request.url());if(url.pathname.startsWith('/api/'))requests.push(url.pathname);});
  const auth=page.waitForResponse(response=>new URL(response.url()).pathname.endsWith('/auth/me'));
  const response=await page.goto(origin+'/dashboard/revenue-intelligence',{waitUntil:'domcontentloaded',timeout:60000});
  check('Production page responds 200',response.status()===200);
  check('Actual synthetic session verifies', (await auth).status()===200);
  const region=page.getByRole('region',{name:'Revenue and conversion evidence is unavailable'});
  await region.waitFor({state:'visible',timeout:30000});
  check('Availability explanation is visible',await region.isVisible());
  check('Revenue cannot fall back to zero or healthy',!/[\u20b9]|100%|confirmed revenue:|overall win rate:/i.test(await region.innerText()));
  const link=region.getByRole('link',{name:'Open recorded recovery results'});
  check('Recovery link targets recorded results',await link.getAttribute('href')==='/dashboard/recovery/results');
  check('No recompute control exists',await page.getByRole('button',{name:/recompute/i}).count()===0);
  for(const width of [320,375,768,1440]){
    await page.setViewportSize({width,height:1000});
    const fits=await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth);
    widths.push({width,no_horizontal_overflow:fits});check('Page fits '+width+'px',fits);
  }
  await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
  const result=await page.evaluate(async()=>window.axe.run(document.querySelector('section[aria-labelledby="revenue-availability"]'),
    {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}}));
  scans.push({scope:'Changed availability section only',violations:result.violations.map(x=>({id:x.id,impact:x.impact,help:x.help,nodes:x.nodes.map(node=>({target:node.target,failure_summary:node.failureSummary}))})),
    incomplete:result.incomplete.map(x=>({id:x.id,impact:x.impact,help:x.help,nodes:x.nodes.map(node=>({target:node.target,failure_summary:node.failureSummary}))}))});
  check('Changed availability section has no automated accessibility violations',result.violations.length===0);
  check('Page does not request legacy revenue reports',!requests.some(url=>url.startsWith('/api/v1/revenue-intelligence')));
  await page.screenshot({path:path.join(out,'revenue-availability-desktop-verified-20261201.png'),fullPage:true,animations:'disabled'});
  await page.setViewportSize({width:320,height:1000});
  await page.screenshot({path:path.join(out,'revenue-availability-mobile-verified-20261201.png'),fullPage:true,animations:'disabled'});
  await link.focus();await page.keyboard.press('Enter');
  await page.waitForURL('**/dashboard/recovery/results',{timeout:30000});
  check('Keyboard activation opens recorded Recovery results',new URL(page.url()).pathname==='/dashboard/recovery/results');
  await page.setViewportSize({width:1440,height:1000});
  await page.goto(origin+'/dashboard',{waitUntil:'domcontentloaded',timeout:60000});
  const statusRegion=page.getByRole('region',{name:'Recorded Contact Statuses'});
  await statusRegion.waitFor({state:'visible',timeout:30000});
  const money=page.getByRole('group',{name:'Revenue evidence'});
  check('Main dashboard withholds unsupported amounts', (await money.innerText()).split('Unavailable').length>=4);
  check('Main dashboard never labels estimates verified income',!/Verified Realized Income|INR 0|\u20b9 0/.test(await money.innerText()));
  check('Status cards contain no invented transition rates',!/%|Advancement:|Goal/.test(await statusRegion.innerText()));
  await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
  for(const [locator,name] of [[money,'Revenue evidence widgets'],[statusRegion,'Recorded status widgets']]){
    const id=name.startsWith('Revenue')?'revenue-widget-probe':'status-widget-probe';
    await locator.evaluate((node,id)=>node.id=id,id);
    const scan=await page.evaluate(async id=>window.axe.run(document.getElementById(id),
      {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}}),id);
    scans.push({scope:name,violations:scan.violations.map(x=>({id:x.id,impact:x.impact,help:x.help,nodes:x.nodes.map(node=>({target:node.target,failure_summary:node.failureSummary}))})),
      incomplete:scan.incomplete.map(x=>({id:x.id,impact:x.impact,help:x.help,nodes:x.nodes.map(node=>({target:node.target,failure_summary:node.failureSummary}))}))});
    check(name+' has no automated accessibility violations',scan.violations.length===0);
  }
  for(const width of [320,375,768,1440]){
    await page.setViewportSize({width,height:1000});
    const fit=await page.evaluate(()=>['revenue-widget-probe','status-widget-probe'].every(id=>{
      const node=document.getElementById(id),rect=node.getBoundingClientRect();
      return rect.left>=0&&rect.right<=window.innerWidth&&node.scrollWidth<=node.clientWidth;
    }));
    widths.push({scope:'Changed main dashboard widgets',width,no_horizontal_overflow:fit});
    check('Changed main widgets fit '+width+'px',fit);
  }
  await page.setViewportSize({width:1440,height:1000});
  await money.screenshot({path:path.join(out,'revenue-availability-command-center-verified-20261201.png'),animations:'disabled'});
  await statusRegion.screenshot({path:path.join(out,'revenue-availability-status-counts-verified-20261201.png'),animations:'disabled'});
  check('No uncaught browser exceptions',errors.length===0);
} catch(error) {failure={name:error.name,message:error.message.slice(0,500)};console.error('Browser check failed: '+error.name);}
finally {
  if(browser)await browser.close();
  const evidence={source_identity:state.source_identity,production_build:true,checks,request_paths:[...new Set(requests)],errors,scans,widths,
    failure:failure??null,successful:!failure,duration_seconds:Math.round((performance.now()-started)/10)/100,
    scope:'Owned frozen local production UI; real synthetic auth/session, no API/auth response mocks. Loopback-only browser routing. Availability section automated accessibility and responsive checks; no physical outcome/payment/manual accessibility/shipping acceptance.'};
  await fs.writeFile(path.join(out,'revenue-availability-browser-verified-20261201.json'),JSON.stringify(evidence,null,2));
}
if(failure)process.exitCode=1;
