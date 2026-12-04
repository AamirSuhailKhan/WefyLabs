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
const checks=[],pageErrors=[],calls=[];
let browser,result,unexpected=0,blockedExternal=0;
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const check=(name,condition)=>{assert.ok(condition,name);checks.push(name);console.log('PASS '+name);};
async function until(test,timeout=90000){const end=Date.now()+timeout;while(Date.now()<end){if(await test())return;await pause(100);}throw new Error('Controlled preview timed out');}
const server=spawn(process.execPath,[path.join(web,'node_modules/next/dist/bin/next'),'dev','--hostname','127.0.0.1','--port',args['--port']],{cwd:web,env:process.env,stdio:'inherit',windowsHide:true});
try{
  await until(async()=>{if(server.exitCode!==null)throw new Error('Owned preview exited');try{return(await fetch(origin+'/v6-control-preview',{signal:AbortSignal.timeout(5000)})).ok;}catch{return false;}});
  let installed;for(const candidate of ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','C:/Program Files/Microsoft/Edge/Application/msedge.exe']){try{await fs.access(candidate);installed=candidate;break;}catch{}}
  assert.ok(installed,'Existing browser executable unavailable');
  browser=await chromium.launch({headless:true,executablePath:installed,args:['--disable-background-networking','--disable-component-update','--no-first-run','--disable-sync']});
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  await context.addInitScript(({org})=>{localStorage.setItem('wefylabs_org_id',org);localStorage.setItem('wefylabs_token','synthetic-ui-preview-token');},{org});
  await context.route('**/*',async route=>{
    const url=new URL(route.request().url());
    if(!['127.0.0.1','localhost'].includes(url.hostname)){blockedExternal++;return route.abort();}
    if(url.pathname.startsWith('/api/v1/')){
      if(url.pathname!=='/api/v1/recovery/queue'){unexpected++;return route.fulfill({status:503,json:{detail:'No backend in this controlled preview'}});}
      calls.push({method:route.request().method(),org:route.request().headers()['x-wefylabs-organization-id']});
      const contact={status:'NEW',pipeline_stage:null,owner_id:org,created_at:'2022-01-01T00:00:00Z',source:'Synthetic',budget_min:null,budget_max:null,currency:null,property_type:null,locations:[],pending_reviews:0,buyer_reply_evidence:'NOT_EVALUATED',last_buyer_reply_at:'2099-01-01T00:00:00Z'};
      return route.fulfill({status:200,headers:{'cache-control':'no-store'},json:{items:[
        {...contact,id:'11111111-1111-4111-8111-111111111111',name:'Synthetic unknown time',last_recorded_message_at:null},
        {...contact,id:'22222222-2222-4222-8222-222222222222',name:'Synthetic recorded time',last_recorded_message_at:recorded}],
        total:2,page:1,page_size:25,as_of:'2026-12-04T12:00:00Z',workspace:{id:org,name:'Synthetic preview workspace',role:'OWNER'},live_external_actions_enabled:false,local_simulation_enabled:false,quota_status:'NOT_VERIFIED'}});
    }
    return route.continue();
  });
  const page=await context.newPage();page.setDefaultTimeout(15000);page.on('pageerror',error=>pageErrors.push(error.message));
  const reply=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/v1/recovery/queue');
  await page.goto(origin+'/v6-control-preview',{waitUntil:'networkidle',timeout:90000});await(await reply).finished();
  await page.getByRole('heading',{name:'Synthetic recorded time',exact:true}).waitFor();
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
  check('no_unexpected_api_calls',unexpected===0);check('no_browser_runtime_errors',pageErrors.length===0);
  result={successful:true,checks,check_count:checks.length,unexpected_api_calls:unexpected,blocked_external_requests:blockedExternal,page_error_count:pageErrors.length,
    screenshots:[label+'-desktop.png',label+'-mobile.png'],scope:'Actual QueueScreen with synthetic browser storage and mocked queue response, including a contradictory legacy reply timestamp. No real API/auth/provider, manual accessibility or shipping acceptance.'};
}catch(error){result={successful:false,checks,check_count:checks.length,error:String(error.message).slice(0,500),page_error_count:pageErrors.length,scope:'Incomplete controlled UI check.'};}
finally{if(browser)await browser.close();server.kill();}
await fs.writeFile(path.join(output,label+'.json'),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({successful:result.successful,check_count:result.check_count}));process.exitCode=result.successful?0:1;
