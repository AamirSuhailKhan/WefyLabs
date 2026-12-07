"""UX, geo-commercial scenarios and fail-closed legal readiness design."""
import json
import math

from v5_global_data import profiles
from v5_reports import DATE, ROOT, report, table, write


def stage24():
    screens=[('Daily queue','/dashboard','KEEP','P0','Owner/manager','At-risk count + next reviewed action + blockers, no invented money'),
             ('Lead and action review','/dashboard/leads','MERGE','P0','Coordinator/agent','LeadDrawer with fact/consent sources, editable draft, approve/cancel'),
             ('Visits','/dashboard/calendar','KEEP','P0','Agent/coordinator','Slot versions, buyer confirmation, independent attendance evidence'),
             ('Evidence and results','/dashboard/revenue-intelligence','MERGE','P0','Owner/finance','Eligible/attended cohorts; cash ledger separate from estimates'),
             ('Inventory','/dashboard/inventory','KEEP','P1','Inventory admin','Authority, version, freshness and conflicts'),
             ('Inbox','/dashboard/inbox','MERGE','P1','Coordinator','Approved action receipts and human takeover; no second source of message truth'),
             ('Import','/dashboard/lead-capture/import','KEEP','P1','Data admin','P0 onboarding modal in Lead screen first; later dedicated route'),
             ('Integrations and privacy','/dashboard/settings','MERGE','P1','Admin','Health, scope, permission, export, deletion and usage meter'),
             ('Partner evidence','/dashboard/partners','HIDE','P2','Partner/manager','No buyer data disclosure beyond mandate'),
             ('Deals and cash','/dashboard/deals','HIDE','P2','Finance','Contract/booking/invoice/cash distinctions'),
             ('Tasks','/dashboard/tasks','MERGE','P1','Agent','Merge into daily queue; avoid duplicate task entry'),
             ('Source provenance','/dashboard/lead-capture/sources','HIDE','P2','Admin','Customer-approved sources only'),
             ('Performance','/dashboard/performance','HIDE','P2','Manager','Aggregate operations; no intrusive agent surveillance'),
             ('Buyer evidence room','PROPOSED /buyer/evidence','BUILD','P2','Buyer/co-buyer','No such current route asserted; explicit per-person sharing'),
             ('Autopilot','/dashboard/autopilot','HIDE','P3','Admin','No autonomous activation in MVP')]
    rows=[]
    for name,route,action,tier,roles,contract in screens:
        path='PROPOSED' if route.startswith('PROPOSED') else 'apps/web/src/app'+route+'/page.tsx'
        if path!='PROPOSED' and not (ROOT/path).exists():
            raise ValueError(path)
        rows.append({'screen': name,'route': route,'path': path,'action': action,'tier': tier,'roles': roles,'contract': contract,
                         'status': 'Route file existence verified; proposed binding/states not implemented or user-tested'})
    table('screen_inventory.csv',rows)
    tasks=['import10records','findoverduelead','reviewandapprove','matchhardbudget','confirmvisit','recordattendanceevidence','reconcilereferral','verifycash','exportrecords']
    table('ux_task_test_plan.csv',[{'task': t,'participants': '5–10 per relevant role segment, proposal',
          'comparator': 'Configured incumbent/current stack, equal setup help, randomized order',
          'measures': 'Time; success; errors; steps/taps; assistance; comprehension; mobile; keyboard',
          'target': '>=90% correct completion; zero unsafe/foreign action; median effort <=80% baseline, ASSUMPTION',
          'current_result': 'NOT RUN', 'evidence': 'Screen recording only with permission, redacted event receipts and observer notes'} for t in tasks])
    report(24,'24_world_class_product_ux.md','''# Four screens, visible evidence and recoverable errors

**Nateeja:** 15-screen future budget mein four P0 surfaces choose kiye. Route files verified hain; proposed UX contracts shipped/user-tested nahin. [Screen inventory](screen_inventory.csv), [task study](ux_task_test_plan.csv), [existing UI build evidence](../v5_stage0/runtime_checks.json). Build/typecheck success does not prove usable task flows.

Eight role journeys: owner sees queue→assign→review verified result; manager reviews blocked draft→handoff→audit; agent opens mobile task→checks current fact→records confirmed slot/outcome; ISA verifies contact/requirements→draft→approval; developer admin reconciles unit/price conflict→authorizes facts; CP sees own referral evidence→raises dispute with scoped fields; buyer/co-buyer receives specifically shared facts→confirms preference/visit, no household-wide inferred consent; finance/support reconciles invoice/cash or incident without unrestricted buyer history. P0 supports first four through shared surfaces; buyer/CP external portals deferred, not silently exposed to staff roles.

Text wireframe, Daily: [tenant/health + stop control] [today's eligible exceptions | needs evidence | blocked] [lead, last attempted/delivered, visit state, next action, owner] [open record]. Sort/filter use defined backend parameters and explicit loading; no decorative KPI cards. Lead: [identity+requirements+permission] [inventory source/status/expiry] [timeline receipts] [draft editor + claim links] [approve/cancel/handoff], reason required for override; approval cannot bypass legal/tenant gates. Visits: [timezone/week/list] [buyer confirmation ≠ booked] [slot/version] [attendance evidence upload/review]; separate self report from independently verified outcome. Results: [cohort/window/denominator] [attended counts + missingness] [effort/cost] [bookings/commission/cash tabs with evidence], unknown values displayed “not verified,” not zero.

P0 import is a guided modal inside Lead surface: account/org→staff role→authorized CSV→mapping preview→row/consent errors→approved eligible cohort→first task→first supervised action→receipt→verified outcome. Import route remains future dedicated navigation. Synthetic ideal15min is a target with prerequisites; real customer time and provider approvals unknown. Inaccessible setup or unsupported desktop can use a guided coordinator session with written permissions; no secret sharing or unattended production access.

State contracts on every actionable surface: loading shows actual request progress; empty distinguishes no eligible rows from failed sync; denied returns generic scoped error; integration failure has last-success/affected action and retry policy; partial sync blocks completeness claims; offline permits reading previously authorized minimal cache, queues drafts only (no offline sends/approval); consent denied disables action with reason; expired inventory blocks claim; optimistic local edit rolls back on409/failure with original input preserved. Double-click/retry uses command key and shows pending receipt. No success toast before persisted/provider-appropriate state.

Visual proposal: system/Inter-compatible type, 16px body, restrained neutral palette, explicit source/age badges and text error labels, focus ring and semantic controls. [WCAG2.2](https://www.w3.org/WAI/WCAG22/quickref/) AA target; contrast >=4.5:1 normal text, keyboard order, live-region status and error associations; comfortable44px touch target design. 320px→ultrawide layout, no hidden critical action by hover. RTL Arabic must mirror navigation deliberately without reversing currency/ID tokens; screen-reader/locale tests, timezone/DST and lakh/crore formatting cases required. These checks were not run. No copied competitor visual design or image-only mockup claims.

Observe5–10 relevant users/role where feasible, benchmark nine named tasks on mobile/keyboard against equal-help current stack. Record failures and support requests as well as time; no pre/post improvement reported before data. Portal separation, role DTOs, export/deletion receipts, integration health and usage limits are product trust requirements, not public certification claims.
''',['Proposed UX not implemented or observed','Accessibility/mobile/RTL task checks not run'])


GEO=[('IN','INR',4999,90,300),('AE','AED',399,3.67,60),('SG','SGD',149,1.35,30),('GB','GBP',99,.8,20),
     ('US','USD',129,1,25),('CA','CAD',179,1.4,30),('AU','AUD',199,1.5,35),('NZ','NZD',219,1.6,35),
     ('DE','EUR',119,.95,25),('SA','SAR',399,3.75,50)]


def stage25():
    rows=[]
    for iso,cur,price,fx,wage in GEO:
        for demand,ai,templates,retry,hours,setup in [('low',100,100,1.05,1,2),('base',600,500,1.2,4,5),('peak',4000,4000,1.5,12,10)]:
            ai_usd=ai*(2000*.75+400*3.75)/1_000_000*retry
            # Explicit hypothetical route rate; not an actual country tariff.
            channel_usd=templates*.01*retry
            nonlabor=(28+ai_usd+channel_usd)*fx+price*.03
            direct=nonlabor+hours*wage
            for accounts in [10,100,1000]:
                rows.append({'country_iso': iso,'currency': cur,'demand': demand,'accounts': accounts,'pilot14day_price_test': price,
                                 'monthly_team_price_test': price,'price_status': 'ASSUMPTION; no local WTP or tax/provider quote',
                                 'USD_local_FX_assumption': fx,'labor_hour_rate_assumption': wage,'AI_cost_local': round(ai_usd*fx,2),
                                 'channel_cost_local': round(channel_usd*fx,2),'infra_storage_connector_local_assumption': 28*fx,
                                 'payment_refund_reserve_assumption': price*.03,'support_hours_per_account': hours,
                                 'onboarding_hours_per_new_account': setup,'recurring_direct_COGS_per_account': round(direct,2),
                                 'recurring_gross_contribution_per_account': round(price-direct,2),'contribution_margin_pct': round((price-direct)/price*100,2),
                                 'first_period_after_setup': round(price-direct-setup*wage,2),
                                 'portfolio_revenue_scenario': price*accounts,'portfolio_direct_COGS_scenario': round(direct*accounts,2),
                                 'support_FTE_at_120h_per_month_assumption': math.ceil(hours*accounts/120),
                                 'CAC_payback': 'UNKNOWN actual CAC; contribution may be negative','NRR_GRR_LTV': 'UNKNOWN actual cohorts',
                                 'taxes': 'NOT ESTIMATED; accountant quote/registration needed',
                                 'exclusions': 'Voice/SMS/transcription disabled; actual BSP/API/residency/partner fees unknown; no scale-capacity proof',
                                 'price_sources': 'Stage12 Google rate date-bound; Meta USD.01/template, FX, labor, infra and3% combined reserve all hypotheses','access_date': DATE})
    table('geo_unit_economics.csv',rows)
    report(25,'25_localized_monetization.md','''# Price experiments need local costs and actual renewal

**Nateeja:** ten-market offers and 90 cost scenarios explicit assumptions hain. Actual margin, WTP, tax and payment eligibility verified nahin. Peak/support-heavy usage can lose money; plan caps and support scope mandatory. [Geo economics](geo_unit_economics.csv), [catalog reconciliation](12_pricing_and_unit_economics.md). These scenarios are not currency conversions of a validated India price.

Offers: fixed14-day pilot for one cohort/3users/200eligible leads, shadow default; direct usage cap and approved transport fee specified before payment. Team subscription test at same nominal amount per month is a separate renewal offer, not a pilot entitlement. Per-seat only if actual active users justify it; base+metering needs a visible tenant cap and rate version; reseller/enterprise tiers deferred until procurement and support economics verified. No outcome-based fee until attribution, contract, collection and local law support it. Preserve executed customer prices; seed is not proof of active production catalog or customer contracts.

Model costs: actual dated Gemini benchmark from Stage12; hypothetical USD.01/template across countries is deliberately NOT a country Meta rate; hypothetical USD28 infra/storage/connector allocation; retry1.05/1.2/1.5; local support1/4/12h, setup2/5/10h; combined payment/refund3% assumption. Scenario FX and wages are assumptions, not current exchange/payroll quotes. Voice/SMS/embeddings/transcription disabled, not universally free. Provider/account, residency, calendar/CRM APIs, partner commission, taxes and acquisition cost unknown. At100/1000 accounts allocation arithmetic is not a load result; support FTE at120productiveh/month reveals staffing burden and excludes engineering. Seasonality+abuse move the account to peak; throttle, require explicit overage acceptance or stop, never silently exceed cap.

Gross contribution here = subscription excluding tax minus allocated direct infra/transport/model/connector/support/refund reserve. Service onboarding margin separately subtracts setup labor. Operating/net margin also subtract payroll, legal, sales and overhead; avoid double-counting support already allocated. CAC payback only when actual CAC and positive contribution exist; magic number, NRR/GRR, LTV and breakeven month UNKNOWN without cohorts and sales spend. Cash deposit is not monthly recognized revenue; LOI is not cash. Stage30 provides transparent hypothetical cash tables.

Payment availability is merchant-entity-specific, not determined by buyer country. [Stripe global](https://stripe.com/global) lists supported business locations; [Stripe India support](https://support.stripe.com/questions/stripe-accounts-are-invite-only-in-india?locale=en-GB) says new Indian accounts are invite-only. A foreign buyer does not give an Indian merchant a foreign Stripe account. [Razorpay international docs](https://razorpay.com/docs/payments/international-payments/) require account/product eligibility; no worldwide settlement promise. Verify actual seller entity, activation, settlement currency, export purpose/FEMA where applicable, recurring mandate, cancellation, chargeback and tax-invoice obligations. No payment account activated or collection attempted.

Enterprise invoice/PO/bank transfer versus card/local rails depends on verified merchant/provider agreements; ACH/SEPA availability not assumed worldwide. Accountant/counsel must determine GST/VAT/sales-tax registration, place of supply, refunds and cross-border treatment. No zero-tax assumption. Price-to-value uses observed hours saved and independently verified incremental visits only; property value and influenced pipeline cannot justify price. Three qualified paid offers, two deposits, activated use and renewal at target price replace speculation; no perpetual discount or hidden usage fee.
''',['All geo offers/FX/labor/most costs hypothetical','Actual merchant rails/taxes/account fees not verified'])


def stage26():
    overrides={
        'IN':('https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf','DPDP phased rules; TRAI2026 and state RERA separately','13Nov2025 Gazette; rule groups immediate/1year/18months; publication/Act alignment counsel review'),
        'AE':('https://dubailand.gov.ae/en/news-media/dubai-land-department-provides-madmoun-service-to-verify-validity-of-real-estate-ads-via-qr-codes','Dubai permit/QR; UAE PDPL/telemarketing and other emirates separate','Service announcement2023; current applicable permit/PDPL/call effective clauses UNVERIFIED'),
        'US':('https://docs.fcc.gov/public/attachments/DA-26-12A1.pdf','TCPA revocation narrow waiver; state privacy/Fair Housing/carrier/MLS separate','6Jan2026 order; unrelated informational-message waiver until31Jan2027, not blanket STOP relief'),
        'CA':('https://crtc.gc.ca/eng/com500/faq500.htm','CASL plus PIPEDA/provincial privacy and real-estate licensing','CASL core1Jul2014; current exceptions/Quebec duties COUNSEL REVIEW'),
        'GB':('https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/business-to-business-marketing/','UK GDPR/PECR subscriber distinction; AML/material information separately','Current ICO guidance accessed2026-11-07; precise local commencement/update reconciliation UNVERIFIED'),
        'SG':('https://www.pdpc.gov.sg/-/media/Files/PDPC/PDF-Files/Sector-Specific-Advisory/real-estate.pdf','PDPA/DNC real-estate sector guidance; agency accountability','Document version/effective clauses COUNSEL REVIEW; do not treat policy guidance as a new Act'),
        'AU':('https://www.acma.gov.au/avoid-sending-spam','Consent, sender identity, unsubscribe; Privacy Act/state property/DNC separate','Spam Act2003; current amendment/application dates COUNSEL REVIEW'),
        'NZ':('https://www.dia.govt.nz/Spam-Three-Steps','Consent, identification, unsubscribe; Privacy Act separately','Unsolicited Electronic Messages Act2007; current applicability COUNSEL REVIEW'),
        'SA':('https://sdaia.gov.sa/en/SDAIA/about/Documents/Personal%20Data%20English%20V2-23April2023-%20Reviewed-.pdf','PDPL direct marketing/transfer plus REGA/FAL ads rights','Official law text located; exact amended commencement/implementing rules COUNSEL REVIEW'),
    }
    rows=[]
    for p in profiles():
        url,law,effective=overrides.get(p['iso'],(p['url'],'EU GDPR framework + national ePrivacy/property rules' if p['iso'] in {'IE','DE','FR','ES','NL','PL','PT'} else 'Country privacy/property/marketing rules, scope incomplete',
                                                    'GDPR applies25May2018; national marketing/property requirements UNVERIFIED' if p['iso'] in {'IE','DE','FR','ES','NL','PL','PT'} else 'Exact current commencement/amendments UNVERIFIED / COUNSEL REVIEW REQUIRED'))
        # Irish/NL market-source observations are not legal sources: use EU source for regional framework only.
        if p['iso'] in {'IE','DE','FR','ES','NL','PL','PT'}:
            url='https://commission.europa.eu/law/law-topic/data-protection/legal-framework-eu-data-protection_en'
        rows.append({'country_iso': p['iso'],'requirement': law,'official_source': url,'access_date': DATE,'effective_date': effective,
                         'affected_flow': 'Ingest; source/license; purpose; outbound; recording; profiling; transfer; export/deletion',
                         'code_enforcement': 'PARTIAL/UNKNOWN; Stage8 technical tests do not establish jurisdiction compliance',
                         'human_process': 'Qualified local counsel verifies actor/channel/action; buyer authority; source contract; DPA/subprocessors; retention and incident responsibility',
                         'counsel_signoff': 'NOT OBTAINED','readiness': 'RED for live rollout','release_gate': 'No outbound/live processing until applicable policy version and technical gates proven',
                         'uncertainty': 'Full amendments, exceptions, residency/transfer, sector rules and state/province/emirate scope incomplete'})
    table('jurisdiction_compliance.csv',rows)
    cfg={'status':'PROPOSED NOT IMPLEMENTED','default':'DENY','version':'2026-11-07-research',
         'jurisdictions':{p['iso']:{'counsel_signed_off':False,'channels':{},'allowed_actions':[],
                         'effective_from':None,'effective_until':None,'required_evidence':['source_right','lawful_basis','purpose','suppression','quiet_hours','approved_actor','inventory_fresh','cost_reservation']}
                         for p in profiles()},
         'global_invariants':['tenant authorization','recheck revocation before execution','approved template does not grant consent','no unsupported availability or investment claim','unknown legally material condition denies'],
         'override':'Admin can request review; cannot override tenant authorization, revocation or missing legal sign-off by free text'}
    write('jurisdiction_policy_proposed.json',json.dumps(cfg,indent=2))
    report(26,'26_global_compliance_gates.md','''# Country/channel/action-specific release gates

**Nateeja:** 25 jurisdiction rows compiled; all live rollout readiness RED. Primary-source observations do not equal full legal review. Missing effective clauses/sector rules are explicitly UNVERIFIED, not guessed. [Jurisdiction matrix](jurisdiction_compliance.csv), [fail-closed policy configuration](jurisdiction_policy_proposed.json), [earlier code/legal evidence](08_compliance_in_code.md).

India: Gazette phased DPDP rules remain source of truth; do not call all provisions fully operational from2025. As of7Nov2026 one-year/eighteen-month groups have not reached their thresholds, subject to exact publication/Act alignment. [TRAI2026 official announcement](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2311989) needs exact regulation/effective-clause/TSP review; MahaRERA advertising/QR rules are state-specific. Phone possession/import/lead purchase never manufactures permission.

US: [FCC2026 order](https://docs.fcc.gov/public/attachments/DA-26-12A1.pdf) is a narrow waiver, not permission to ignore STOP. State telemarketing/privacy, [California2026 statute](https://cppa.ca.gov/regulations/pdf/ccpa_statute_eff_20260101.pdf), [HUD advertising guidance](https://www.hud.gov/sites/dfiles/FHEO/documents/FHEO_Guidance_on_Advertising_through_Digital_Platforms.pdf), licensing and MLS/IDX/VOW contracts need separate scope review. NAR/settlement-era representation practices not comprehensively reviewed. A2P registration is a carrier process, not proof of TCPA consent.

Canada: [CRTC CASL FAQ](https://crtc.gc.ca/eng/com500/faq500.htm) and [OPC meaningful-consent guidance](https://www.priv.gc.ca/en/privacy-topics/privacy-for-businesses/appropriate-handling-of-personal-information/collecting-personal-information-and-consent/consent/gl_omc_201805/) identify separate duties; Quebec/provincial variations unresolved. UK: [ICO B2B](https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/business-to-business-marketing/) distinction does not exempt sole traders or personal-data processing; AML/material-information applicability still requires primary sector review.

EEA: [Commission framework](https://commission.europa.eu/law/law-topic/data-protection/legal-framework-eu-data-protection_en) does not replace national ePrivacy/property rules. [AI transparency guidance](https://digital-strategy.ec.europa.eu/en/policies/guidelines-ai-transparency-obligations) describes Article50 from2Aug2026; determine role/action applicability, disclosure, profiling and transfer mechanisms with counsel. No blanket “AI Act compliant” claim.

Gulf: Dubai permits/Madmoun are not a UAE-wide license; UAE PDPL, Cabinet telemarketing decisions and emirate rules need distinct configuration. Saudi PDPL+REGA/FAL, Bahrain license/advertising, Qatar brokerage and Oman PDPL/executive regulation were located at primary sources, but exact marketing/transfer/commencement coverage remains incomplete. Kuwait has insufficient current primary evidence and remains directory UNKNOWN, not launch enabled.

Australia/NZ: [ACMA spam](https://www.acma.gov.au/avoid-sending-spam), [NZ DIA](https://www.dia.govt.nz/Spam-Three-Steps) and privacy guidance require separate sender, consent/unsubscribe and privacy/transfer controls; property/state and DNC gaps unresolved. SG official real-estate/DNC guidance, Malaysia amended-PDPA page, Philippines NPC rights, Japan PPC and Korean official PIPA text are in matrix. Indonesia/Thailand current primary text not verified to release standard. Brazil ANPD and South Africa direct-marketing regulator guidance support rights review, not full local go-live. Kenya/Nigeria primary sources located in evidence files but not complete jurisdiction profiles; Mexico/current statutory changes UNVERIFIED. No country is silently green.

Machine-policy contract: market+subdivision/channel/action/actor/purpose → version/effective dates/counsel sign-off → source/lawful-basis/suppression/window/disclosure/license/provider/transfer/inventory/cost evidence → allow with receipt or deny with review reason. All unknown legally material inputs deny. Admin review creates a new signed version; it cannot bypass revocation or tenant ownership. The JSON config disables every jurisdiction; it is not wired into application send paths.

Product stop-ship backlog: consent and global opt-out at actual execution; quiet hours/DNC; truthful AI identity and no unauthorized recording; signed account-bound webhooks; PII minimization and lawful retention/deletion/export; processing contracts/subprocessor/transfer list; role/file/vector tenant isolation; anti-steering and unsupported-advice refusal; source/ads permits; breach triage/notification workflow. Prioritize ISSUE001/002/011/018/019/022/023/029/031/032. No certification or definitive legal advice; obtain action-specific qualified counsel approval before release.
''',['Primary research incomplete; no legal sign-off in any jurisdiction','Proposed fail-closed config not implemented; all rollout gates RED'])


if __name__=='__main__':
    stage24()
    stage25()
    stage26()
