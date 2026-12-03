// Controlled component browser checks; not backend/auth/provider acceptance.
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
const origin=`http://127.0.0.1:${args['--port']}`;
const web=args['--web'],output=args['--output'],label=args['--label'];
const ids={a:'11111111-1111-4111-8111-111111111111',b:'22222222-2222-4222-8222-222222222222',org:'33333333-3333-4333-8333-333333333333'};
const checks=[],gates=[],calls=[],pageErrors=[];
let unexpected=0,blockedExternal=0,browser,closed=false,mode='defer',result;
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const check=(name,condition)=>{assert.ok(condition,name);checks.push(name);console.log('PASS '+name);};
async function delivered(page,gate){const answer=page.waitForResponse(response=>response.url()===gate.url);gate.release();const response=await answer;await response.finished();await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));}
async function until(test,timeout=15000){const end=Date.now()+timeout;while(Date.now()<end){if(await test())return;await pause(50);}throw new Error('Controlled UI condition timed out');}
const server=spawn(process.execPath,[path.join(web,'node_modules/next/dist/bin/next'),'dev','--hostname','127.0.0.1','--port',args['--port']],{cwd:web,env:process.env,stdio:'inherit',windowsHide:true});
try{
  await until(async()=>{if(server.exitCode!==null)throw new Error('Owned preview server exited');try{return(await fetch(origin+'/v6-control-preview',{signal:AbortSignal.timeout(5000)})).ok;}catch{return false;}},90000);
  let installed;for(const item of ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','C:/Program Files/Microsoft/Edge/Application/msedge.exe']){try{await fs.access(item);installed=item;break;}catch{}}
  assert.ok(installed,'Existing browser executable unavailable');
  browser=await chromium.launch({headless:true,executablePath:installed,args:['--disable-background-networking','--disable-component-update','--no-first-run','--disable-sync']});
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  await context.addInitScript(({org})=>{localStorage.setItem('wefylabs_org_id',org);localStorage.setItem('wefylabs_token','synthetic-ui-preview-token');},{org:ids.org});
  await context.route('**/*',async route=>{
    const url=new URL(route.request().url());
    if(!['127.0.0.1','localhost'].includes(url.hostname)){blockedExternal++;return route.abort();}
    if(url.pathname.startsWith('/api/v1/')){
      if(!url.pathname.endsWith('/reengage')){unexpected++;return route.fulfill({status:503,json:{detail:{message:'Controlled preview has no backend'}}});}
      const lead=url.pathname.split('/').at(-2),org=route.request().headers()['x-wefylabs-organization-id'];calls.push({lead,org});
      const selectedMode=mode;
      if(selectedMode==='defer')await new Promise(resolve=>gates.push({release:resolve,lead,org,url:route.request().url()}));
      if(closed)return route.abort();
      if(selectedMode==='deny')return route.fulfill({status:503,json:{detail:{message:'Synthetic UI denial'}},headers:{'cache-control':'no-store'}});
      const responseLead=selectedMode==='mismatch'?ids.a:lead;
      return route.fulfill({status:200,headers:{'cache-control':'no-store'},json:{lead_id:responseLead,message_subject:'Synthetic recorded requirements',message_body:`Synthetic draft ${responseLead===ids.a?'A':'B'}`,draft_basis:'RECORDED_PROFILE_ONLY',send_permission:'NOT_ESTABLISHED_BY_DRAFT',ai_generated:false}});
    }
    return route.continue();
  });
  const page=await context.newPage();page.setDefaultTimeout(15000);page.on('pageerror',error=>pageErrors.push(error.message));
  await page.goto(origin+'/v6-control-preview',{waitUntil:'networkidle',timeout:90000});
  check('explicit_automation_unavailable',await page.getByRole('heading',{name:'Automation state unavailable',exact:true}).isVisible());
  check('legacy_view_unavailable',await page.getByRole('heading',{name:'Legacy automation unavailable',exact:true}).isVisible());
  check('no_legacy_mutation_controls',await page.getByRole('button',{name:/^(Pause|Resume|Stop|Approve|Evaluate)/i}).count()===0);
  const links=page.getByRole('link',{name:'Open supervised Recovery',exact:true});
  check('recovery_links',await links.count()===2&&await links.first().getAttribute('href')==='/dashboard/recovery');
  check('no_mount_api_calls',calls.length===0&&unexpected===0);
  await page.getByRole('button',{name:'Generate profile draft',exact:true}).click();await until(()=>gates.length===1);const first=gates.shift();
  await page.getByRole('button',{name:'Select preview B',exact:true}).click();
  await page.getByRole('button',{name:'Generate profile draft',exact:true}).click();await until(()=>gates.length===1);const second=gates.shift();await delivered(page,second);
  await page.getByText('Synthetic draft B',{exact:true}).waitFor();await delivered(page,first);
  check('late_other_lead_response_ignored',await page.getByText('Synthetic draft A',{exact:true}).count()===0&&await page.getByText('Synthetic draft B',{exact:true}).isVisible());
  await page.getByRole('button',{name:'Generate profile draft',exact:true}).click();await until(()=>gates.length===1);const orgGate=gates.shift();
  await page.getByRole('button',{name:'Change preview organization',exact:true}).click();await delivered(page,orgGate);
  check('organization_change_clears_and_rejects_late_draft',await page.getByText('Synthetic draft B',{exact:true}).count()===0);
  await page.getByRole('button',{name:'Generate profile draft',exact:true}).click();await until(()=>gates.length===1);const tokenGate=gates.shift();
  await page.getByRole('button',{name:'Change preview session',exact:true}).click();await delivered(page,tokenGate);
  check('session_change_rejects_late_draft',await page.getByText('Synthetic draft B',{exact:true}).count()===0);
  mode='deny';await page.getByRole('button',{name:'Generate profile draft',exact:true}).click();await page.getByText('Synthetic UI denial',{exact:true}).waitFor();
  check('denial_visible_without_active_fallback',await page.getByText('Synthetic UI denial',{exact:true}).getAttribute('role')==='alert'&&await page.getByText('ACTIVE',{exact:true}).count()===0);
  mode='mismatch';await page.getByRole('button',{name:'Generate profile draft',exact:true}).click();await page.getByText('Recorded-profile draft unavailable.',{exact:true}).waitFor();
  check('mismatched_record_not_rendered',await page.getByText('Synthetic draft A',{exact:true}).count()===0);
  mode='immediate';await page.getByRole('button',{name:'Generate profile draft',exact:true}).click();await page.getByText('Synthetic draft B',{exact:true}).waitFor();
  check('scoped_profile_draft_rendered',await page.getByText('Synthetic draft B',{exact:true}).isVisible());
  check('outreach_permission_caveat_visible',await page.getByText('Review this draft and confirm current contact permission before any outreach.',{exact:true}).isVisible());
  await links.first().focus();check('keyboard_link_focus',await links.first().evaluate(element=>element===document.activeElement));
  const desktop=path.join(output,label+'-desktop.png');await page.screenshot({path:desktop,fullPage:true,animations:'disabled'});
  await page.setViewportSize({width:375,height:1000});
  check('mobile_no_horizontal_overflow',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  check('task_text_at_least_16px',await page.getByRole('button',{name:'Generate profile draft',exact:true}).evaluate(element=>parseFloat(getComputedStyle(element).fontSize)>=16));
  const mobile=path.join(output,label+'-mobile.png');await page.screenshot({path:mobile,fullPage:true,animations:'disabled'});
  await page.getByRole('button',{name:'Dismiss profile draft',exact:true}).click();check('draft_dismissed',await page.getByText('Synthetic draft B',{exact:true}).count()===0);
  check('no_unexpected_api_calls',unexpected===0);check('no_browser_runtime_errors',pageErrors.length===0);
  result={successful:true,checks,check_count:checks.length,profile_request_count:calls.length,unexpected_api_calls:unexpected,blocked_external_requests:blockedExternal,page_error_count:pageErrors.length,screenshots:[path.basename(desktop),path.basename(mobile)],scope:'Controlled component page with mocked API replies and synthetic browser storage. Not real authentication, API integration, provider, operator or manual accessibility acceptance.'};
}catch(error){result={successful:false,checks,check_count:checks.length,error:String(error.message).slice(0,500),page_error_count:pageErrors.length,scope:'Incomplete controlled UI check; no backend/auth/provider acceptance.'};}
finally{closed=true;for(const gate of gates)gate.release();if(browser)await browser.close();server.kill();}
await fs.writeFile(path.join(output,label+'.json'),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({successful:result.successful,check_count:result.check_count}));process.exitCode=result.successful?0:1;