// Actual production frontend + API/DB journey. No API replies are mocked.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const args=Object.fromEntries(Array.from({length:(process.argv.length-2)/2},(_,i)=>[process.argv[2+i*2],process.argv[3+i*2]]));
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../..');
const require=createRequire(path.join(root,'apps/web/package.json')),{chromium}=require('playwright-core');
const fixture=JSON.parse(await fs.readFile(args['--fixture'],'utf8'));
const origin=`http://127.0.0.1:${args['--port']}`,output=args['--output'],label=args['--label'];
const checks=[],apiCalls=[],pageErrors=[];let server,context,result,external=0;
const check=(name,value)=>{assert.ok(value,name);checks.push(name);console.log('PASS '+name);};
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function deadline(promise,name,ms=20000){let timer;try{return await Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error(name+' timed out')),ms);})]);}finally{clearTimeout(timer);}}
async function until(test,ms=30000){const end=Date.now()+ms;while(Date.now()<end){if(await test())return;await pause(100);}throw new Error('Actual journey condition timed out');}
try{
  server=spawn(process.execPath,[path.join(args['--web'],'node_modules/next/dist/bin/next'),'start','--hostname','127.0.0.1','--port',args['--port']],
    {cwd:args['--web'],env:process.env,stdio:'inherit',windowsHide:true});
  await until(async()=>{if(server.exitCode!==null)throw new Error('Owned frontend exited');try{return(await fetch(origin+'/login',{signal:AbortSignal.timeout(3000)})).ok;}catch{return false;}},60000);
  let installed;for(const value of ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','C:/Program Files/Microsoft/Edge/Application/msedge.exe']){try{await fs.access(value);installed=value;break;}catch{}}
  assert.ok(installed,'Existing browser executable unavailable');
  context=await chromium.launchPersistentContext(args['--profile'],{headless:true,executablePath:installed,
    viewport:{width:1440,height:1000},reducedMotion:'reduce',serviceWorkers:'block',
    args:['--disable-background-networking','--disable-component-update','--no-first-run','--disable-sync']});
  await context.route('**/*',route=>{const url=new URL(route.request().url());if(url.origin!==origin){external++;return route.abort();}return route.continue();});
  const page=await context.newPage();page.on('pageerror',error=>pageErrors.push(String(error)));
  page.on('response',response=>{const url=new URL(response.url());if(url.pathname.startsWith('/api/v1/'))apiCalls.push({path:url.pathname,method:response.request().method(),status:response.status()});});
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
  await page.getByRole('link',{name:'Review contact',exact:true}).click();
  await page.getByRole('heading',{name:'Review the next message',exact:true}).waitFor();
  check('actual_contact_detail_loads',new URL(page.url()).pathname.endsWith(fixture.lead_ids[0]));
  check('actual_outreach_remains_paused',await page.getByText(/Live outreach is paused\./).isVisible());
  await page.getByRole('link',{name:'Visits & evidence',exact:true}).click();
  await page.getByRole('heading',{name:'0 recorded visits',exact:true}).waitFor();check('actual_empty_visits_load',true);
  const resultsReply=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/v1/recovery/results');
  await page.getByRole('link',{name:'Results & trust',exact:true}).click();
  await page.getByRole('heading',{name:'Contacts in cohort',exact:true}).waitFor();
  const resultsResponse=await resultsReply;check('actual_results_status',resultsResponse.status()===200);
  const data=await resultsResponse.json();
  check('actual_results_scope_and_unknown_cost',data.contacts===1&&data.is_demo_workspace===true&&data.provider_cost===null&&data.roi===null);
  await page.getByRole('link',{name:'Recovery queue',exact:true}).click();
  await page.getByRole('heading',{name:fixture.lead_names[0],exact:true}).waitFor();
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
  await page.screenshot({path:path.join(output,label+'-logout.png'),fullPage:true,animations:'disabled'});
  check('no_external_browser_page_requests',external===0);check('no_browser_runtime_errors',pageErrors.length===0);
  result={successful:true,checks,check_count:checks.length,api_calls:apiCalls,api_mocking_used:false,
    external_browser_page_requests:external,page_error_count:pageErrors.length,
    screenshots:[label+'-desktop.png',label+'-mobile.png',label+'-logout.png'],
    scope:'Actual frozen production frontend, default image API and existing synthetic PG/Redis; real password/JWT/membership/data/denials/logout revocation. No API response mocks, worker task/provider/operator/business or release acceptance.'};
}catch(error){result={successful:false,checks,check_count:checks.length,error:String(error.message).slice(0,500),api_calls:apiCalls,
  api_mocking_used:false,external_browser_page_requests:external,page_error_count:pageErrors.length,
  scope:'Incomplete actual local synthetic auth/API/browser journey; no final acceptance inferred.'};console.log('FAIL '+result.error);}
finally{try{if(context)await deadline(context.close(),'Browser close',10000);}catch(error){result={...result,successful:false,error:'Browser close failed'};}if(server)server.kill();}
await fs.writeFile(path.join(output,label+'.json'),JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({successful:result.successful,check_count:result.check_count}));process.exitCode=result.successful?0:1;
