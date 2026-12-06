// Production Next build/server and actual root providers; backend replies mocked.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const args=Object.fromEntries(Array.from({length:(process.argv.length-2)/2},(_,i)=>[process.argv[2+i*2],process.argv[3+i*2]]));
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../..');
const require=createRequire(path.join(root,'apps/web/package.json')),{chromium}=require('playwright-core');
const web=args['--web'],output=args['--output'],label=args['--label'],origin=`http://127.0.0.1:${args['--port']}`;
const actor='11111111-1111-4111-8111-111111111111',org='33333333-3333-4333-8333-333333333333';
const checks=[],pageErrors=[],apiPaths=[];let server,build,browser,result,unexpected=0,external=0;
let releaseLateLogin;
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const check=(name,value)=>{assert.ok(value,name);checks.push(name);console.log('PASS '+name);};
async function deadline(promise,label,ms=15000){let timer;try{return await Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error(label+' timed out')),ms);})]);}finally{clearTimeout(timer);}}
async function until(test){const end=Date.now()+30000;while(Date.now()<end){if(await test())return;await pause(100);}throw new Error('Production preview not ready');}
try{
  const next=path.join(web,'node_modules/next/dist/bin/next');
  build=spawn(process.execPath,[next,'build'],{cwd:web,env:process.env,stdio:'inherit',windowsHide:true});
  const exit=await deadline(new Promise((resolve,reject)=>{build.on('error',reject);build.on('exit',resolve);}), 'Production build',120000);
  check('production_build',exit===0);
  server=spawn(process.execPath,[next,'start','--hostname','127.0.0.1','--port',args['--port']],{cwd:web,env:process.env,stdio:'inherit',windowsHide:true});
  await until(async()=>{if(server.exitCode!==null)throw new Error('Owned production server exited');try{return(await fetch(origin+'/login',{signal:AbortSignal.timeout(3000)})).ok;}catch{return false;}});
  const entry=await fetch(origin+'/?synthetic_private_query=discard',{redirect:'manual'});
  check('root_enters_recovery_preview',[307,308].includes(entry.status)&&new URL(entry.headers.get('location'),origin).pathname==='/dashboard/recovery'
    &&!new URL(entry.headers.get('location'),origin).search);
  for(const [method,url] of [['GET','/register'],['GET','/auth/callback'],['GET','/dashboard/settings'],['GET','/dashboard/leads'],
    ['GET','/dashboard/recovery-extra'],['POST','/login'],['POST','/api/contact']]){
    const response=await fetch(origin+url,{method,redirect:'manual',...(method==='POST'?{body:'not-json',headers:{'content-type':'application/json'}}:{})});
    check('unavailable_'+method+'_'+url,response.status===503&&response.headers.get('cache-control')?.includes('no-store'));
  }
  const reserved=await fetch(origin+'/register',{redirect:'manual',headers:{'x-middleware-subrequest':'src/middleware:src/middleware:src/middleware:src/middleware:src/middleware'}});
  check('reserved_subrequest_header_cannot_skip_profile',reserved.status===503);
  const login=await fetch(origin+'/login');const loginHtml=await login.text();
  check('login_no_store',login.status===200&&login.headers.get('cache-control')?.includes('no-store'));
  check('no_remote_font_stylesheet',!loginHtml.includes('fonts.googleapis.com'));
  let installed;for(const item of ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','C:/Program Files/Microsoft/Edge/Application/msedge.exe']){try{await fs.access(item);installed=item;break;}catch{}}
  assert.ok(installed,'Existing browser executable unavailable');
  browser=await chromium.launch({headless:true,executablePath:installed,args:['--disable-background-networking','--no-first-run','--disable-sync']});
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  await context.route('**/*',async route=>{
    const url=new URL(route.request().url());if(!['127.0.0.1','localhost'].includes(url.hostname)){external++;return route.abort();}
    if(!url.pathname.startsWith('/api/v1/'))return route.continue();
    apiPaths.push(url.pathname);
    const broker={id:actor,name:'Synthetic preview operator',onboarding_status:'AUTHENTICATED_NOT_ONBOARDED'};
    const lead={id:actor,name:'Synthetic production-profile contact',owner_id:actor,status:'NEW',pipeline_stage:null,
      last_recorded_message_at:null,buyer_reply_evidence:'NOT_EVALUATED',created_at:'2026-12-01T00:00:00Z',source:'Synthetic',
      budget_min:null,budget_max:null,currency:null,property_type:null,locations:[],pending_reviews:0};
    if(url.pathname==='/api/v1/auth/login'){
      const email=route.request().postDataJSON().email;
      let token='synthetic-profile-ui-session';
      if(email==='late@example.invalid'){
        await new Promise(resolve=>{releaseLateLogin=resolve;});token='synthetic-profile-stale-response';
      }else if(email==='newer@example.invalid')token='synthetic-profile-newer-session';
      return route.fulfill({status:200,json:{access_token:token,token_type:'bearer',
        organization_id:org,broker:{...broker,organization_id:org}}});
    }
    if(url.pathname==='/api/v1/auth/me')return route.fulfill({status:200,json:broker});
    if(url.pathname==='/api/v1/auth/logout')return route.fulfill({status:200,json:{success:true}});
    if(url.pathname==='/api/v1/recovery/workspaces')return route.fulfill({status:200,json:{items:[{id:org,name:'Synthetic current workspace',role:'OWNER'}],page:1,page_size:50,has_more:false}});
    if(url.pathname==='/api/v1/recovery/queue')return route.fulfill({status:200,json:{items:[lead],total:1,page:1,page_size:25,as_of:'2026-12-04T12:00:00Z',workspace:{id:org,name:'Synthetic current workspace',role:'OWNER'},
      live_external_actions_enabled:false,local_simulation_enabled:false,quota_status:'NOT_VERIFIED'}});
    if(url.pathname===`/api/v1/recovery/leads/${actor}`)return route.fulfill({status:200,json:{lead:{...lead,phone:'+12025550123',email:'synthetic@example.invalid'},
      consent:Object.fromEntries(['EMAIL','WHATSAPP','WEB'].map(channel=>[channel,{permitted:false,status:'UNKNOWN',reason:'Synthetic permission not established'}])),
      messages:[],proposals:[],as_of:'2026-12-04T12:00:00Z',timeline_partial:false,live_external_actions_enabled:false,local_simulation_enabled:false}});
    if(url.pathname==='/api/v1/recovery/visits')return route.fulfill({status:200,json:{items:[],total:0,page:1,page_size:25}});
    if(url.pathname==='/api/v1/recovery/results')return route.fulfill({status:200,json:{cohort_start:'2026-12-01',cohort_end:'2026-12-04',as_of:'2026-12-04T12:00:00Z',definitions:'Synthetic recorded cohort',
      contacts:1,messages_attempted:0,messages_accepted_only:0,messages_sent_or_better:0,messages_failed_or_suppressed:0,messages_unknown:0,contacts_with_confirmed_send:0,
      contacts_with_any_recorded_reply:0,booked_visits:0,buyer_confirmed_visits:null,independently_verified_attendance:null,provider_cost:null,roi:null,limitations:['Synthetic fixture only'],
      is_demo_workspace:false,simulation:{messages_accepted:0,buyer_fixture_replies:0,booked_visits:0}}});
    unexpected++;return route.fulfill({status:503,json:{detail:'Unlisted mocked API request'}});
  });
  const page=await context.newPage();page.setDefaultTimeout(15000);page.on('pageerror',error=>pageErrors.push(error.message));
  await page.goto(origin+'/login',{waitUntil:'networkidle'});
  await until(async()=>page.locator('img').evaluateAll(images=>images.length>0&&images.every(image=>image.complete&&image.naturalWidth>0)));
  check('login_brand_image_loaded',await page.locator('img').first().getAttribute('src')==='/branding/wefylabs-mark.png');
  check('provisioned_login_only',await page.getByRole('button',{name:/Google/}).count()===0&&await page.getByRole('link',{name:/sign up|create account/i}).count()===0);
  await page.getByLabel('Email',{exact:true}).fill('synthetic@example.invalid');await page.getByLabel('Password',{exact:true}).fill('synthetic-preview-password');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await page.getByRole('combobox',{name:'Workspace',exact:true}).waitFor();
  check('provisioned_member_reaches_picker',new URL(page.url()).pathname==='/dashboard/recovery');
  check('no_implicit_workspace_choice',await page.getByRole('button',{name:'Open workspace',exact:true}).isDisabled());
  check('no_private_queue_before_workspace_choice',apiPaths.filter(value=>value==='/api/v1/recovery/queue').length===0
    &&await page.getByRole('heading',{name:'Synthetic production-profile contact',exact:true}).count()===0);
  await page.getByRole('combobox',{name:'Workspace',exact:true}).selectOption(org);await page.getByRole('button',{name:'Open workspace',exact:true}).click();
  await page.getByRole('heading',{name:'Synthetic production-profile contact',exact:true}).waitFor();
  check('actual_root_recovery_queue',await page.getByRole('navigation',{name:'Recovery workspace',exact:true}).isVisible());
  check('unsupported_settings_link_hidden',await page.getByRole('link',{name:'Workspace settings',exact:true}).count()===0);
  const queueCalls=apiPaths.filter(value=>value==='/api/v1/recovery/queue').length;
  await page.goto(origin+'/login',{waitUntil:'networkidle'});
  await page.getByLabel('Email',{exact:true}).fill('synthetic@example.invalid');
  await page.getByLabel('Password',{exact:true}).fill('synthetic-preview-password');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await page.getByRole('combobox',{name:'Workspace',exact:true}).waitFor();
  check('same_token_relogin_requires_explicit_choice',await page.getByRole('button',{name:'Open workspace',exact:true}).isDisabled()
    &&await page.evaluate(()=>!localStorage.getItem('wefylabs_org_id')&&!localStorage.getItem('beetlelabs_org_id'))
    &&apiPaths.filter(value=>value==='/api/v1/recovery/queue').length===queueCalls
    &&await page.getByRole('heading',{name:'Synthetic production-profile contact',exact:true}).count()===0);
  check('same_token_relogin_preserves_session',await page.evaluate(()=>localStorage.getItem('wefylabs_token')==='synthetic-profile-ui-session'));
  await page.getByRole('combobox',{name:'Workspace',exact:true}).selectOption(org);
  await page.getByRole('button',{name:'Open workspace',exact:true}).click();
  await page.getByRole('heading',{name:'Synthetic production-profile contact',exact:true}).waitFor();
  await page.getByRole('link',{name:'Review contact',exact:true}).click();
  await page.getByRole('heading',{name:'Review the next message',exact:true}).waitFor();
  check('dynamic_contact_page_and_chunks_load',new URL(page.url()).pathname===`/dashboard/recovery/leads/${actor}`);
  await page.getByRole('link',{name:'Visits & evidence',exact:true}).click();
  await page.getByRole('heading',{name:'0 recorded visits',exact:true}).waitFor();check('visits_navigation_works',new URL(page.url()).pathname==='/dashboard/recovery/visits');
  await page.getByRole('link',{name:'Results & trust',exact:true}).click();
  await page.getByRole('heading',{name:'Contacts in cohort',exact:true}).waitFor();check('results_navigation_works',new URL(page.url()).pathname==='/dashboard/recovery/results');
  await page.getByRole('link',{name:'Recovery queue',exact:true}).click();
  await page.getByRole('heading',{name:'Synthetic production-profile contact',exact:true}).waitFor();check('queue_navigation_recovers',new URL(page.url()).pathname==='/dashboard/recovery');
  await page.screenshot({path:path.join(output,label+'-desktop.png'),fullPage:true,animations:'disabled'});
  await page.setViewportSize({width:375,height:1000});check('mobile_fits',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.screenshot({path:path.join(output,label+'-mobile.png'),fullPage:true,animations:'disabled'});
  await page.goto(origin+'/login',{waitUntil:'networkidle'});
  await page.getByLabel('Email',{exact:true}).fill('late@example.invalid');
  await page.getByLabel('Password',{exact:true}).fill('synthetic-preview-password');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await until(()=>Boolean(releaseLateLogin));
  const newer=await context.newPage();newer.on('pageerror',error=>pageErrors.push(String(error)));
  await newer.goto(origin+'/login',{waitUntil:'networkidle'});
  await newer.getByLabel('Email',{exact:true}).fill('newer@example.invalid');
  await newer.getByLabel('Password',{exact:true}).fill('synthetic-preview-password');
  await newer.getByRole('button',{name:'Sign in',exact:true}).click();
  await newer.getByRole('combobox',{name:'Workspace',exact:true}).waitFor();
  await newer.getByRole('combobox',{name:'Workspace',exact:true}).selectOption(org);
  await newer.getByRole('button',{name:'Open workspace',exact:true}).click();
  await newer.getByRole('heading',{name:'Synthetic production-profile contact',exact:true}).waitFor();
  const lateResponse=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/v1/auth/login');
  releaseLateLogin();await(await lateResponse).finished();
  const changedSessionAlert=page.getByRole('alert').filter({hasText:'Your sign-in session changed. Please sign in again.'});
  await until(async()=>await changedSessionAlert.count()>0
    ||await page.evaluate(()=>localStorage.getItem('wefylabs_token')!=='synthetic-profile-newer-session'));
  check('late_login_cannot_replace_newer_session',await page.evaluate(({org})=>
    localStorage.getItem('wefylabs_token')==='synthetic-profile-newer-session'
    &&localStorage.getItem('wefylabs_org_id')===org,{org}));
  check('late_login_reports_changed_session',await changedSessionAlert.isVisible());
  check('newer_tab_keeps_current_records',await newer.getByRole('heading',{name:'Synthetic production-profile contact',exact:true}).isVisible());
  await newer.close();await page.goto(origin+'/dashboard/recovery',{waitUntil:'networkidle'});
  await page.getByRole('heading',{name:'Synthetic production-profile contact',exact:true}).waitFor();
  await page.getByRole('button',{name:'Sign out',exact:true}).click();
  await page.getByRole('button',{name:'Sign in',exact:true}).waitFor();
  check('preview_signout_clears_session',new URL(page.url()).pathname==='/login'&&await page.evaluate(()=>!localStorage.getItem('wefylabs_token')&&!localStorage.getItem('wefylabs_org_id')));
  await until(async()=>page.locator('img').evaluateAll(images=>images.length>0&&images.every(image=>image.complete&&image.naturalWidth>0)));
  check('post_logout_brand_image_loaded',await page.locator('img').first().getAttribute('src')==='/branding/wefylabs-mark.png');
  await page.screenshot({path:path.join(output,label+'-login-mobile.png'),fullPage:true,animations:'disabled'});
  check('no_unlisted_background_api',unexpected===0);check('no_external_browser_requests',external===0);check('no_browser_runtime_errors',pageErrors.length===0);
  result={successful:true,checks,check_count:checks.length,api_paths:apiPaths,unexpected_api_calls:unexpected,external_browser_requests:external,page_error_count:pageErrors.length,
    screenshots:[label+'-desktop.png',label+'-mobile.png',label+'-login-mobile.png'],scope:'Production Next build/server with actual root/layout/providers/login/membership/queue/detail/visits/results/logout. All API replies mocked and synthetic; no real auth/API/provider, shipping image, operator or manual accessibility acceptance.'};
}catch(error){result={successful:false,checks,check_count:checks.length,error:String(error.message).slice(0,500),page_error_count:pageErrors.length,scope:'Incomplete production frontend profile check; API replies mocked.'};console.log('FAIL '+result.error);}
finally{try{if(browser)await deadline(browser.close(),'Browser close',10000);}catch(error){result={...result,successful:false,error:String(error.message)};}if(server)server.kill();if(build&&build.exitCode===null)build.kill();}
await fs.writeFile(path.join(output,label+'.json'),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({successful:result.successful,check_count:result.check_count}));process.exitCode=result.successful?0:1;
