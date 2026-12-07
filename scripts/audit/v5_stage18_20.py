"""Competitor evidence and permission-first connector design."""
import json

from v5_competitor_data import competitors, complaints
from v5_reports import DATE, report, table, write

FEATURES = ['CRM','regional_lead_capture','portal_MLS_IDX','routing','AI_qualification','call_transcription',
            'messaging','verified_delivery','buyer_intent','unit_inventory','availability_provenance','syndication',
            'visit_scheduling','independent_attendance','offers_transactions','CP_commissions','causal_analytics',
            'mobile','migration','automation','export','security','tenancy','support_SLA','onboarding']
# Only capabilities explicitly described in the already-read official source summaries.
COVER = {'Sell.Do':['CRM','unit_inventory','CP_commissions','messaging'],
         'LeadSquared':['CRM','regional_lead_capture','routing','mobile','automation','messaging'],
         'Zoho CRM':['CRM','automation'], 'Buildesk':['CRM','regional_lead_capture','visit_scheduling','offers_transactions','CP_commissions','mobile'],
         'Farvision':['CRM','offers_transactions'], 'Follow Up Boss':['CRM','regional_lead_capture','routing','messaging','automation'],
         'Lofty':['CRM','AI_qualification','portal_MLS_IDX','messaging','automation','offers_transactions'],
         'BoldTrail':['CRM','portal_MLS_IDX'], 'CINC':['CRM','regional_lead_capture','routing','automation'],
         'Sierra Interactive':['CRM','portal_MLS_IDX','automation'], 'Propertybase':['CRM','unit_inventory','offers_transactions','CP_commissions'],
         'REsimpli':['CRM'], 'BoomTown':['CRM','regional_lead_capture','portal_MLS_IDX'], 'PropSpace':['CRM'],
         'Reapit':['CRM','visit_scheduling','offers_transactions'], 'Alto':['CRM'], 'HubSpot':['CRM','automation'],
         'Pipedrive':['CRM','mobile'], 'HighLevel':['CRM','automation','messaging'], 'Salesforce Sales':['CRM','automation'],
         'respond.io':['messaging','automation'], 'Wati':['messaging','automation'], 'Interakt':['CRM','messaging','automation'],
         'Gupshup':['messaging'], 'Twilio':['messaging'], 'Exotel':['messaging'], 'MyOperator':['messaging','automation'],
         'Zapier':['automation'], 'Make':['automation'], 'Google Sheets':[], 'Microsoft Dynamics 365 Sales':['CRM','automation'],
         'monday CRM':['CRM'], 'Freshsales':['CRM','automation']}


def stage18():
    rows=[]
    cards=[]
    chosen={'Sell.Do','LeadSquared','Zoho CRM','Buildesk','Farvision','Follow Up Boss','Lofty','BoldTrail','CINC',
            'Sierra Interactive','Propertybase','PropSpace','Reapit','Alto','HighLevel'}
    for c in competitors():
        name=c['Competitor']
        rows.append({'competitor':name,'geographic_applicability':c['ICP_and_country_context'],
                     **{f:'VENDOR_CLAIMED' if f in COVER[name] else 'UNKNOWN' for f in FEATURES},
                     'evidence_url':c['source_url'],'access_date':DATE,'price_constraints':c['price_observed'],
                     'native_vs_integration':'UNKNOWN per capability; do not infer native from package claim',
                     'contract_API_release_notes':'Exact SLA, API limits, export and current contract require account/quote/docs review',
                     'verification_limit':'No paid trial, security audit, workflow timing or provider test'})
        if name in chosen:
            reports=[r for r in complaints() if r['Competitor']==name]
            complaint='; '.join(r['Complaint']+' [report]('+r['Source URL']+')' for r in reports) or 'No verified specific grievance in this sample; public evidence insufficient.'
            cards.append(f"## {name}\n\nBuyer/strongest published capability: {c['ICP_and_country_context']}; {c['positioning_and_features']}. [Official offer]({c['source_url']}), accessed {DATE}, VENDOR_CLAIMED. Commercial observation: {c['price_observed']}.\n\nWhy it can win: existing package breadth and incumbent data/workflow habit; actual customer-specific advantage must be observed. Complaint evidence: {complaint} Identity/version and prevalence unverified; counterevidence in complaints.csv.\n\nHonest WefyLabs angle: only a documented, repeated visit-follow-up exception not solved by this buyer's configured workflow. Test: 50 identical permissioned/synthetic leads including STOP, stale unit, mixed tenant IDs, failed receipt and reschedule; randomized tasks, equal setup assistance, both total cost and human effort; zero unsafe actions and independently recorded outcomes required. No result measured.\n\nAvoid selling against it now: WefyLabs tenant/trust failures, absent verified integration/export rights and no paid outcome advantage. Migration cannot discard its valuable history or specialist functions. 90-day countermove (INFERRED): bundle the workflow, improve setup support, lower effective price or constrain third-party APIs. If bundled workflow meets evidence/safety and total-cost criteria, recommend staying; generic AI prompts provide no defense. API fees, onboarding, support SLA and contract termination remain UNKNOWN until written quote/account access.")
    table('competitor_feature_matrix.csv',rows)
    write('battlecards.md','# 15 rival battlecards — no trial superiority claimed\n\n'+'\n\n'.join(cards))
    comparison=[]
    for option,sub,setup,support in [('Current CRM + coordinator',0,2,12),('Current CRM + Make/Zapier + BSP',2500,8,6),('WefyLabs companion hypothesis',4999,5,4)]:
        comparison.append({'option':option,'currency':'INR','incremental_subscription_assumption':sub,'setup_hours_assumption':setup,
                           'support_or_coordination_hours_assumption':support,'labor_INR_per_hour_assumption':300,
                           'incremental_recurring_before_transport_infra':sub+support*300,
                           'setup_labor':setup*300,'excluded_unknowns':'Existing CRM cost; actual BSP/Meta/API fees; infra; tax; retries; refunds; reliability and privacy burden',
                           'status':'HYPOTHETICAL not quotes; alternatives not equivalent capabilities'})
    table('build_vs_buy_scenarios.csv',comparison)
    report(18,'18_global_competitor_benchmark.md','''# Incumbents are credible alternatives

**Nateeja:** 33 relevant offers/substitutes aur 15 named battlecards compiled hain. Matrix mein published claims VENDOR_CLAIMED hain; independently verified feature absence/superiority nahin. UNKNOWN ko NO nahin banaya gaya.

[Feature matrix](competitor_feature_matrix.csv), [15 battlecards](battlecards.md), [pricing/dossiers](competitors.csv), [build-versus-buy arithmetic](build_vs_buy_scenarios.csv). Each matrix row covers 25 capability dimensions with source/date. Detailed semantics, country entitlements, API limits, migration/export quality, contract, release notes and SLA need paid account/quote access; no competitor system was accessed. Marketing inventory claims do not establish authoritative per-unit freshness; unknown attendance verification does not prove competitors lack it.

Brand controls: BoldTrail and BoomTown are in the Inside Real Estate context; their offers are not independent company-count evidence. Propertybase's current site redirects to Lone Wolf; old ownership assumptions are superseded. Reapit and Alto are separate relevant offers without assuming economic independence. Do not add vendor offers to a market-size company total.

Five incumbent advantages supported by offer breadth or observed positive reports: integrated website/lead platform (Lofty/CINC/Sierra/BoomTown); configured routing/mobile work (LeadSquared); project/CP/back-office breadth (Sell.Do/Buildesk/Farvision); established agent habit/training/support praised in some FUB reports; configurable low-cost incumbent automation such as Zoho/HighLevel. Actual superiority remains task-specific, not measured here.

Adversarial cost model includes incremental current-stack coordinator and automation alternatives at explicitly assumed INR300/hour. Existing CRM subscription is common but still disclose it to buyer; include BSP, provider, integration maintenance, retries, infrastructure, taxes and support responsibility before any full-cost comparison. Published Twilio transport is separate from Meta fees; a flat BSP subscription cannot erase per-message costs. No actual TCO winner is established. Buy incumbent configuration/help if it meets the job cheaper and safely.

If a rival bundles this recovery workflow free, WefyLabs must show lower measured exception-handling effort or superior authorized evidence at positive contribution. If API access disappears, fall back to permitted read-only CSV or stop; do not bypass terms. None of generic prompts, dashboards or a large module count is a moat.
''',['No competitor trial; feature-level capability remains vendor claimed/unknown','Full API/contract/onboarding and reliability quality not independently verified'])


def stage19():
    topics=['support/implementation delay','setup complexity','opaque add-on cost','unfinished/buggy features','annual exit friction',
            'manual entry','opaque delivery','stale inventory','personal WhatsApp bypass','false first-response success',
            'no-show evidence','price-version mismatch','post-visit handoff','CP commission dispute','mobile friction','automation conflict',
            'duplicate identity','ads attribution','portal lock-in','unbounded voice/AI cost','overpromised autonomy','history export',
            'consent provenance','local language','false revenue metrics','low adoption','cross-currency confusion','family decision support',
            'financing/booking readiness','franchise governance','slow owner reporting','inaccessible UX','local compliance']
    mapping={0:[0,3,6],1:[2],2:[5],3:[0],4:[1],5:[7]}
    actual=complaints();rows=[]
    for i,topic in enumerate(topics):
        linked=[actual[j] for j in mapping.get(i,[])]
        rows.append({'hypothesis_id':f'GAP-{i+1:02}','hypothesis':topic,
                     'classification':'SOME_REPORTED_GAP' if linked else 'PUBLIC_EVIDENCE_INSUFFICIENT',
                     'report_ids':';'.join(r['id'] for r in linked) or 'NONE',
                     'source_urls':';'.join(r['Source URL'] for r in linked) or 'UNKNOWN',
                     'dates':';'.join(r['Date'] for r in linked) or 'UNKNOWN',
                     'reviewer_context':'See complaints.csv; role/country/version unverified',
                     'firsthand':'Self-reported; identity not independently confirmed' if linked else 'NO OBSERVATION',
                     'independent_corroboration':'NOT ESTABLISHED; topic links can reuse same report; never sum as independent customers',
                     'frequency':'UNKNOWN','severity':'UNKNOWN economic magnitude','vendor_response':'UNKNOWN; no support ticket inspected',
                     'counterevidence':'Incumbent configuration/training may solve it; some reports praise workflow/support; see linked report counter_evidence',
                     'who_pays':'Brokerage budget owner, hypothesis','impact_metric':'Correct task rate, minutes, actual support cost and independently verified outcome',
                     'first_experiment':'Observe 5 relevant users; compare 50 identical authorized cases with current stack and matched rival',
                     'repo_assets':'feature_truth_matrix.csv; source function mapping, no blanket working claim',
                     'safe_claim':'We are testing this workflow gap; no proven competitive absence or uniqueness',
                     'date_accessed':DATE,'bias':'Convenience/negative-search selection; obsolete versions, duplicated authors and unknown geography possible'})
    table('complaint_register.csv',rows)
    write('top10_gap_experiments.md', '# Proposed controlled gap tests\n\n'+'\n\n'.join(
        f"## {r['hypothesis_id']} — {r['hypothesis']}\nBuyer: budget owner and actual coordinator. Observe 5 users with recent records, then 50 same-input cases per configured alternative in the same region/plan. Randomize order and match setup help. Measure success, unsafe action count, latency, human minutes, support requests and full marginal cost. Proposed gate: >=90% correct tasks, zero unsafe/unauthorized actions; at least 20% lower median handling time without increased errors; 2/3 budget owners accept a paid scoped offer. Failure or incumbent parity rejects differentiation. No test run, confidence intervals or demand evidence claimed. Sample is for usability/reliability screening, not powered attendance uplift. Rights/account access and source/date for linked reports: complaint_register.csv."
        for r in rows[:10]))
    report(19,'19_competitor_claims_and_reviews.md','''# Complaints identify questions, not a market gap by themselves

**Nateeja:** 33 gap hypotheses mein sirf selected support/setup/cost/feature/exit/manual-entry themes ko sparse public reports support karte hain. Eight actual observed reports remain separate; repeated prevalence, country fit and WefyLabs superiority are unproven.

[Complaint hypotheses](complaint_register.csv), [actual eight reports](complaints.csv), [top ten experiments](top10_gap_experiments.md), [battlecards](battlecards.md). The same anecdote can inform several hypotheses; do not sum rows as customers. Counts of independently verified identities are UNKNOWN. Exact date unknown is retained rather than invented from changing relative timestamps. No security failure attributed to a competitor from WefyLabs tests.

Five strongest report-backed themes in this limited sample: Lofty feature/support frustration; Lofty annual-exit frustration; LeadSquared setup complexity; LeadSquared onboarding/service allegation; Follow Up Boss added-cost or support complaint. “Strongest” is relative to this sparse sample, not representative prevalence. Same sources include positive workflow/support experiences; LeadSquared configuration flexibility is also praised. FUB official pricing discloses calling add-ons, so perceived complexity is not proof of deceptive billing. Sell.Do/Zoho/Buildesk complaint absence in this capture does not establish satisfaction or feature completeness.

Customers rationally stay for integrations, trained staff, history, embedded websites/lead flow, existing terms, support relationships, network inventory and adequate automation. Their switching loss can exceed a narrow operational improvement. Proposed proof standard is same-input/time, same segment/region/plan, matched implementation assistance, observable errors/effort/cost and actual paid switching willingness. No “world first/only,” absence or guaranteed uplift claim is justified.
''',['Sparse convenience sample; no prevalence or independent reviewer identity proof','No head-to-head test conducted'])


def stage20():
    items=[
        ('CSV/CRM export','IN first','EMAIL_OR_CSV_IMPORT_ONLY','Customer-authorized data export; consent/authority separate','LOCAL CONTRACT; no external source','None for synthetic dry-run; customer hours UNKNOWN'),
        ('Meta WhatsApp','IN first','AUTHORIZED_CUSTOMER_TOKEN','Approved business/number/template and contact permission; 24h policy','https://business.whatsapp.com/policy','Account/template approval and country/category fees UNKNOWN'),
        ('Google Calendar','Multi-market','AUTHORIZED_CUSTOMER_TOKEN','Least-privilege OAuth and consent-screen verification where required','https://developers.google.com/workspace/calendar/api/auth','Verification/account availability UNKNOWN'),
        ('Google lead forms','Multi-market','UNKNOWN','Exact developer eligibility, lawful purpose, scopes and lead retention require primary verification','UNKNOWN','UNKNOWN'),
        ('Meta lead ads','Multi-market','UNKNOWN','Official incubator setup checker located; production app review/current access unverified','https://github.com/facebookincubator/catalogue-of-api-solutions/blob/main/solutions/leads/leads-retrieval-set-up-checker.md','UNKNOWN'),
        ('MLS/RESO/IDX/VOW','US/CA','PAID_PARTNER_APPROVAL_REQUIRED','RESO is a standard, not data license; exact MLS broker/data agreement required','https://www.reso.org/reso-web-api/','MLS-specific fees/approval UNKNOWN'),
        ('Zillow','US','PAID_PARTNER_APPROVAL_REQUIRED','Only approved components under data/API terms; no universal read/store right','https://www.zillowgroup.com/developers/terms/','UNKNOWN'),
        ('Realtor.com lead API','US','AUTHORIZED_CUSTOMER_TOKEN','Official lead-delivery instructions; exact account/product and CRM approval required','https://support.realtor.com/s/lead-api-quick-start','UNKNOWN'),
        ('Rightmove feed','GB','PAID_PARTNER_APPROVAL_REQUIRED','Published datafeed is scoped integration; do not equate listing upload to listing read rights','https://www.rightmove.co.uk/adf.html','Commercial partner terms UNKNOWN'),
        ('Zoopla listings','GB','API_NOT_PUBLIC','Official developer page states public listings API withdrawn; commercial enquiry only','https://developers.zoopla.co.uk/','Quote/approval UNKNOWN'),
        ('realestate.com.au','AU','PAID_PARTNER_APPROVAL_REQUIRED','Customer/listing uploader and API partner setup required; not open listing data','https://help.realestate.com.au/hc/en-us/articles/115002481503-Set-up-or-change-my-listing-uploader-CRM-or-API-partner','Partner setup/fees UNKNOWN'),
        ('Domain','AU','PAID_PARTNER_APPROVAL_REQUIRED','Official developer docs exist; selected read/agent scope and commercial rights not obtained','https://developer.domain.com.au/docs/latest/apis/','UNKNOWN'),
        ('Bayut','AE','AUTHORIZED_CUSTOMER_TOKEN','Official CRM lead integration help; account/all-lead rights still verify','https://support.bayut.com/hc/en-us/articles/16704796429330-How-can-I-ensure-the-integration-of-all-types-of-leads-into-my-CRM-system','UNKNOWN'),
        ('Property Finder/myCRM','AE','UNKNOWN','No primary access contract verified in this capture','UNKNOWN','UNKNOWN'),
        ('DLD permit/status','Dubai','UNKNOWN','Madmoun verification service does not confer a commercial bulk-data API license','https://dubailand.gov.ae/en/news-media/dubai-land-department-provides-madmoun-service-to-verify-validity-of-real-estate-ads-via-qr-codes','UNKNOWN'),
        ('99acres','IN','UNKNOWN','Permissioned customer export if contract permits; no portal scraping or inferred API right','UNKNOWN','UNKNOWN'),
        ('MagicBricks','IN','UNKNOWN','Exact customer lead-delivery/CRM terms unverified','UNKNOWN','UNKNOWN'),
        ('Housing','IN','UNKNOWN','Exact customer lead-delivery/CRM terms unverified','UNKNOWN','UNKNOWN'),
        ('PropertyGuru/99.co','SG/MY','UNKNOWN','Public commercial access not verified','UNKNOWN','UNKNOWN'),
        ('GCC regional portals','SA/QA/BH/OM/KW','UNKNOWN','Each portal/country separately; no blanket GCC feed','UNKNOWN','UNKNOWN'),
        ('SEA/LATAM/Africa portals','Other','UNKNOWN','Prioritize only after buyer/rights evidence; coverage not claimed','UNKNOWN','UNKNOWN'),
        ('Twilio WhatsApp','Supported account/route only','AUTHORIZED_CUSTOMER_TOKEN','Transport fee separate from Meta; business and recipient-country restrictions','https://www.twilio.com/en-us/whatsapp/pricing','USD.005 in/out transport + Meta template fees on captured page; account/region verify'),
        ('US A2P10DLC','US SMS','PAID_PARTNER_APPROVAL_REQUIRED','Brand/campaign registration and permission; not all SMS/WhatsApp routes','https://www.twilio.com/docs/messaging/compliance/a2p-10dlc/quickstart','Provider lists review up to5 business days for standard use; not guaranteed'),
        ('SMTP/SMS/voice','Country-specific','UNKNOWN','Sender/domain registration, lawful basis and call/recording rules; voice deferred','UNKNOWN','UNKNOWN'),
        ('Existing CRM API','Buyer-specific','UNKNOWN','Customer token alone may not grant vendor/third-party commercial use or export rights','UNKNOWN','UNKNOWN'),
    ]
    rows=[dict(zip(('connector','market','access_label','permissions_constraints','source_url','approval_and_fees'),x,strict=True),access_date=DATE,
               current_live_status='NOT TESTED; no token/account/partnership activated', fallback='Customer-permitted CSV shadow import or stop; never unauthorized scraping') for x in items]
    table('connector_matrix.csv',rows)
    write('connector_contract_proposed.json',json.dumps({'status':'PROPOSED NOT IMPLEMENTED',
          'ingest':['tenant+connector identity','signed webhook or scoped token','source object/version+event time','inbox idempotency','transactional canonical write+outbox','async reconcile'],
          'constraints':{'unique':['organization_id','connector_id','source_object_id','source_version'],
          'duplicates':'Human-reviewed collision queue; phone alone cannot merge households/tenants',
          'ordering':'Compare source version; late event cannot overwrite newer authoritative state',
          'deletion':'Versioned tombstone propagates through downstream receipts; retention/hold policy applies',
          'cursor_expiry':'Mark partial sync, backfill permitted interval, reconcile before healthy',
          'failure':'Bounded exponential retries+jitter, 429 Retry-After, poison DLQ, visible stale state',
          'offline':'Version/ETag conflict; never silently overwrite authority or regrant consent'},
          'tests':['duplicate delivery one effect','replay/cross-account signature rejected','out-of-order no regression','expired token no fabricated success','backfill counts reconcile','revoke before execution blocks send']},indent=2))
    report(20,'20_global_integrations_feasibility.md','''# Two connectors only, subject to permission

**Nateeja:** first workflow ke liye (1) customer-authorized CSV import aur (2) approved WhatsApp delivery path choose karein. Dono permission contracts ke bina live nahin. Google Calendar optional scheduling enhancement hai, first two connectors mein extra dependency nahin. Read-only fallback mein outbound/booking success claim disabled rahega.

[25 connector decisions](connector_matrix.csv), [proposed ingestion contract](connector_contract_proposed.json). No account/token partnership was obtained, no provider call or outreach performed. UNKNOWN is retained for India portals, Property Finder, regional/SEA/LATAM/Africa feeds; an email forward is permitted only under customer/provider terms and privacy authority. These are explicit feasibility gaps, not supported integrations.

[RESO](https://www.reso.org/reso-web-api/) supplies standards, not MLS data. [Zillow terms](https://www.zillowgroup.com/developers/terms/) require approved use/components. [Zoopla](https://developers.zoopla.co.uk/) explicitly says its listings API is no longer public. [Rightmove](https://www.rightmove.co.uk/adf.html) has feed specifications; uploading listings is not a general read license. [REA partner setup](https://help.realestate.com.au/hc/en-us/articles/115002481503-Set-up-or-change-my-listing-uploader-CRM-or-API-partner) and [Domain docs](https://developer.domain.com.au/docs/latest/apis/) do not establish WefyLabs commercial approval. Accessed 7 November 2026; current written terms must be checked at integration time.

Ingest: tenant-bound inbox → validate signature/token, source ID/version and permission → atomic canonical write/outbox → bounded worker retries → source reconciliation. Keep provider event time and ingestion time distinct. Show partial sync/expired token/DLQ; no “healthy” on empty fetched result. Polling/webhook/SFTP/CSV differ in latency, ordering and deletion guarantees; choose actual supported transport only. Two-way writes require field authority, ETags and reversible conflict resolution. No source can reactivate revoked consent.

Messaging gates: [WhatsApp policy](https://business.whatsapp.com/policy) permission, business setup and template/session eligibility; approved template is not customer consent. [Google scopes](https://developers.google.com/workspace/calendar/api/auth) must be minimal; appointment API success is not attendance. [Twilio A2P](https://www.twilio.com/docs/messaging/compliance/a2p-10dlc/quickstart) is route-specific registration, not a universal legal permission. Voice/call recording deferred until country rules, disclosures, handoff and full per-minute cost verified.

Execute only after scoped approval and test credentials/customer rights: synthetic callback signature+account binding, duplicate/out-of-order receipt, expired OAuth, outage/reconciliation, zero sends after STOP, stale-unit dispatch block and reversible export/import. None of these provider-live cases was run in the audit.
''',['Many region-specific portal terms/access remain unknown','No connector/provider live test or commercial approval'])


if __name__=='__main__':
    stage18()
    stage19()
    stage20()
