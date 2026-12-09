// Additional controls against the same actual local API; never fulfills API replies.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
const require=createRequire(new URL('../../../apps/web/package.json',import.meta.url));

export async function auditRecoveryControls({page,context,origin,fixture,headers,check,output,label,workflowRecords,observePage=()=>{},routeGuard}) {
  const observations={accessibility:[],responsive:[],diagnostic_timings:[],controls:[]};
  const axePath=require.resolve('axe-core/axe.min.js');
  observations.axe_version=require('axe-core/package.json').version;
  async function inspect(name) {
    await page.addScriptTag({path:axePath});
    const result=await page.evaluate(async()=>window.axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}}));
    observations.accessibility.push({screen:name,violations:result.violations.map(r=>({id:r.id,impact:r.impact,targets:r.nodes.map(n=>n.target)})),
      incomplete:result.incomplete.map(r=>r.id),passed_rules:result.passes.length});
    if(result.violations.length)console.log('AXE '+JSON.stringify(observations.accessibility.at(-1)));
    check(name+'_axe_no_detected_violations',result.violations.length===0);
    for(const width of [320,375,768,1440]) {
      await page.setViewportSize({width,height:1000});
      const fits=await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1);
      observations.responsive.push({screen:name,width,fits});check(name+'_fits_'+width,fits);
    }
  }
  async function open(route,name,heading) {
    const started=performance.now();await page.goto(origin+route,{waitUntil:'networkidle'});
    if(heading)await page.getByRole('heading',{name:heading,exact:true}).waitFor();
    observations.diagnostic_timings.push({screen:name,elapsed_ms:Math.round(performance.now()-started),basis:'Local navigation only; not production capacity'});
  }
  await open('/dashboard/recovery','queue','Every contact has a next step.');
  await inspect('queue');
  const emptyQuery='No matching synthetic contact';
  await page.getByLabel('Find a contact',{exact:true}).fill(emptyQuery);
  const emptySearchReply=page.waitForResponse(response=>{
    const url=new URL(response.url());
    return url.pathname==='/api/v1/recovery/queue'&&url.searchParams.get('q')===emptyQuery
      &&response.request().method()==='GET';
  });
  await page.getByRole('button',{name:'Search',exact:true}).click();
  const emptyResponse=await emptySearchReply;
  const emptyData=await emptyResponse.json();
  check('queue_actual_empty_search_api',emptyResponse.status()===200&&emptyData.items.length===0);
  await page.getByRole('heading',{name:'No matching contacts',exact:true}).waitFor();check('queue_actual_empty_search',true);
  await page.getByLabel('Find a contact',{exact:true}).fill('');
  await page.getByRole('button',{name:'Search',exact:true}).click();
  await page.getByRole('heading',{name:fixture.lead_names[0],exact:true}).waitFor();
  check('queue_pagination_bounds',await page.getByRole('button',{name:'Previous',exact:true}).isDisabled()
    &&await page.getByRole('button',{name:'Next',exact:true}).isDisabled());
  await page.getByRole('button',{name:'Refresh memberships',exact:true}).click();
  await page.getByRole('heading',{name:fixture.lead_names[0],exact:true}).waitFor();
  check('refresh_memberships_preserves_verified_namespace',true);
  await page.getByLabel('Find a contact',{exact:true}).focus();await page.keyboard.press('Tab');
  check('keyboard_search_focus_visible',await page.getByRole('button',{name:'Search',exact:true}).evaluate(el=>{
    const s=getComputedStyle(el);return document.activeElement===el&&s.outlineStyle!=='none'&&parseFloat(s.outlineWidth)>0;
  }));
  await context.setOffline(true);await page.getByRole('button',{name:'Refresh',exact:true}).click();
  await page.getByRole('alert').filter({hasText:'You are offline'}).waitFor();check('queue_offline_error_visible',true);
  await context.setOffline(false);await page.getByRole('button',{name:'Refresh',exact:true}).click();
  await page.getByRole('heading',{name:fixture.lead_names[0],exact:true}).waitFor();check('queue_reconnect_restores_real_rows',true);
  await page.getByRole('button',{name:'Import permissioned CSV',exact:true}).click();
  await page.getByLabel('CSV content',{exact:true}).fill('name,phone\nSynthetic invalid,not-a-phone\n');
  await page.getByRole('button',{name:'Preview & reconcile CSV',exact:true}).click();
  await page.getByText('1 invalid',{exact:true}).waitFor();
  check('invalid_import_commit_disabled',await page.getByRole('button',{name:'Commit permissioned batch',exact:true}).isDisabled());
  await page.getByLabel('Choose CSV (optional)',{exact:true}).setInputFiles({name:'oversized.csv',mimeType:'text/csv',buffer:Buffer.alloc(2*1024*1024+1,32)});
  await page.getByRole('alert').filter({hasText:'no larger than 2 MB'}).waitFor();check('oversized_file_rejected_in_ui',true);
  await open('/dashboard/recovery/leads/'+fixture.lead_ids[0],'detail',fixture.lead_names[0]);
  await inspect('detail');
  const evaluate=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/sales-actions/evaluate')&&r.request().method()==='POST');
  await page.getByRole('button',{name:'Generate current draft',exact:true}).click();
  const evaluated=await evaluate;
  const decision=await evaluated.json();
  check('actual_internal_draft_requires_human_review',evaluated.status()===200
    &&decision.status==='HUMAN_REVIEW'&&decision.recommended_channel==='IN_APP'
    &&decision.automation_allowed===false&&decision.human_approval_required===true);
  workflowRecords.draft_action_id=decision.action_id;
  const reviewed=await context.request.get(origin+'/api/v1/recovery/leads/'+fixture.lead_ids[0],{headers});
  const reviewedBody=await reviewed.json();
  check('draft_does_not_grant_external_consent',reviewed.status()===200
    &&['EMAIL','WHATSAPP'].every(channel=>reviewedBody.consent[channel].permitted===false)
    &&reviewedBody.live_external_actions_enabled===false&&reviewedBody.messages.length===0
    &&reviewedBody.proposals.some(item=>item.id===decision.action_id&&item.status==='PENDING'
      &&item.reviewed_by===null));
  const pause=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/follow-up/pause')&&r.request().method()==='POST');
  await page.getByRole('button',{name:'Pause follow-up',exact:true}).click();
  check('actual_pause_accepted',(await pause).status()===200);
  await page.getByRole('button',{name:'Refresh receipts',exact:true}).click();
  await page.getByRole('heading',{name:fixture.lead_names[0],exact:true}).waitFor();
  const matching=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/recommendations/generate')&&r.request().method()==='POST');
  await page.getByRole('button',{name:'Check eligible matches',exact:true}).click();
  const matched=await matching;check('actual_empty_inventory_matches',matched.status()===200&&(await matched.json()).items.length===0);
  const queueButton=page.getByRole('button',{name:'Queue approved message',exact:true});
  check('no_unapproved_execution_control',await queueButton.count()===0||await queueButton.isDisabled());
  await page.reload({waitUntil:'networkidle'});await page.getByRole('heading',{name:fixture.lead_names[0],exact:true}).waitFor();check('detail_reload_persists_session_scope',true);
  await open('/dashboard/recovery/visits','visits','A booking is the beginning.');
  await page.getByRole('heading',{name:'1 recorded visits',exact:true}).waitFor();await inspect('visits');
  await page.getByRole('button',{name:'Refresh visits',exact:true}).click();
  await page.getByRole('heading',{name:'1 recorded visits',exact:true}).waitFor();check('visits_refresh_actual_record',true);
  const endedConfirmation=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/response-links')&&r.request().method()==='POST');
  await page.getByRole('button',{name:'Buyer confirmation link',exact:true}).click();
  check('past_visit_confirmation_link_rejected',(await endedConfirmation).status()===409);
  await page.getByRole('alert').filter({hasText:'This appointment has ended'}).waitFor();
  check('past_visit_confirmation_error_visible',await page.locator('#buyer-response-link').count()===0);
  workflowRecords.past_confirmation_rejected=true;
  const guest=await context.browser().newContext({viewport:{width:375,height:1000},serviceWorkers:'block'});
  await guest.route('**/*',routeGuard|| (route=>new URL(route.request().url()).origin===origin?route.continue():route.abort()));
  try {
    const guestPage=await guest.newPage();observePage(guestPage);
    for(const [button,answer] of [['Buyer attendance link','No, I did not attend']]) {
      const before=await page.locator('#buyer-response-link').count()?await page.locator('#buyer-response-link').inputValue():'';
      const issue=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/response-links')&&r.request().method()==='POST');
      await page.getByRole('button',{name:button,exact:true}).click();
      const issued=await issue;const issuedBody=await issued.json();
      check('attendance_link_created_without_delivery',issued.status()===200&&issuedBody.delivery_status==='NOT_SENT'&&issuedBody.is_simulated===true);
      await page.waitForFunction(previous=>{const field=document.querySelector('#buyer-response-link');return !!field?.value&&field.value!==previous;},before);
      const link=await page.locator('#buyer-response-link').inputValue();
      await guestPage.goto(link,{waitUntil:'networkidle'});
      const responded=guestPage.waitForResponse(r=>new URL(r.url()).pathname==='/api/v1/visit-response');
      await guestPage.getByRole('button',{name:answer,exact:true}).click();
      check('actual_guest_'+button.replaceAll(' ','_')+'_accepted',(await responded).status()===200);
      await guestPage.getByRole('heading',{name:'Thank you. Your response is recorded.',exact:true}).waitFor();
      const replay=await guest.request.post(origin+'/api/v1/visit-response',{data:{token:new URL(link).hash.slice(1),answer:'YES'}});
      check('guest_one_use_'+button.replaceAll(' ','_'),replay.status()===404);
      await guestPage.reload({waitUntil:'networkidle'});await guestPage.getByRole('main').getByRole('alert').waitFor();
      check('used_guest_link_reload_fails_closed_'+button.replaceAll(' ','_'),await guestPage.getByRole('button',{name:answer,exact:true}).count()===0);
    }
    const evidence=await(await context.request.get(origin+'/api/v1/calendar/bookings/'+workflowRecords.meeting_id+'/evidence',{headers})).json();
    const buyer=evidence.items.filter(row=>row.source==='BUYER_LINK_SELF_REPORT');
    check('guest_reports_remain_simulated_self_reports',buyer.length===1&&evidence.independently_verified===false
      &&evidence.attendance_status==='BUYER_SELF_REPORTED_NOT_ATTENDED');
    workflowRecords.buyer_evidence_ids=buyer.map(row=>row.id);
  } finally {await guest.close();}
  await open('/dashboard/recovery/results','results','Numbers you can explain.');
  await page.getByRole('heading',{name:'Contacts in cohort',exact:true}).waitFor();await inspect('results');
  const date=new Date().toISOString().slice(0,10);
  await page.getByLabel('Cohort start (UTC)',{exact:true}).fill(date);await page.getByLabel('Cohort end (UTC)',{exact:true}).fill(date);
  const report=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/v1/recovery/results');
  await page.getByRole('button',{name:'Apply cohort',exact:true}).click();check('cohort_apply_actual_api',(await report).status()===200);
  await page.getByRole('button',{name:'Export aggregate CSV',exact:true}).waitFor();
  for(let i=0;i<3;i++) {
    const download=page.waitForEvent('download');await page.getByRole('button',{name:'Export aggregate CSV',exact:true}).click();
    const file=await download;const target=path.join(output,label+'-aggregate-'+i+'.csv');await file.saveAs(target);
    const csv=await fs.readFile(target,'utf8');check('aggregate_export_'+i+'_truth_and_no_contact_pii',csv.includes('SIMULATED_LOCAL_ONLY')
      &&csv.includes('independently_verified_attendance,UNKNOWN')&&!csv.includes('@example.com')&&!csv.includes('+120255501'));
  }
  await page.getByRole('button',{name:'Export aggregate CSV',exact:true}).click();
  await page.getByRole('alert').filter({hasText:/allowance|limit|exhausted/i}).waitFor();check('export_limit_error_visible',true);
  const invalid=await context.request.get(origin+'/api/v1/recovery/results?start=2026-12-07&end=2026-12-06',{headers});
  check('reversed_cohort_422',invalid.status()===422);
  const maxDate=await context.request.get(origin+'/api/v1/recovery/results?start=9999-12-31&end=9999-12-31',{headers});
  check('maximum_valid_cohort_date_no_overflow',maxDate.status()===200&&(await maxDate.json()).contacts===0);
  for(const route of ['/register','/dashboard/leads','/settings','/operations']) {
    const response=await page.goto(origin+route);check('preview_gates_'+route,response.status()===503);
  }
  await page.goto(origin+'/');await page.waitForURL(origin+'/dashboard/recovery');check('root_redirects_to_preview',true);
  await page.goto(origin+'/visit-response');await page.getByRole('main').getByRole('alert').waitFor();
  check('incomplete_buyer_link_fails_closed',await page.getByRole('button',{name:'Yes, I plan to attend',exact:true}).count()===0);
  await inspect('invalid_guest_link');
  await open('/dashboard/recovery/visits','return_visits','A booking is the beginning.');
  await page.getByRole('heading',{name:'1 recorded visits',exact:true}).waitFor();
  await open('/dashboard/recovery/results','history_results','Numbers you can explain.');
  await page.goBack({waitUntil:'networkidle'});
  await page.getByRole('heading',{name:'A booking is the beginning.',exact:true}).waitFor();check('browser_back_restores_visits',true);
  await page.goForward({waitUntil:'networkidle'});
  await page.getByRole('heading',{name:'Numbers you can explain.',exact:true}).waitFor();check('browser_forward_restores_results',true);
  await open('/dashboard/recovery/visits','final_visits','A booking is the beginning.');
  observations.limitations=['Automated axe and one keyboard focus path are not complete manual WCAG/assistive-device acceptance.',
    'Network failure is browser offline mode; API success replies are never mocked.',
    'Guest responses use a seeded past SIMULATED visit; this proves no real booking or independent physical attendance.'];
  return observations;
}
