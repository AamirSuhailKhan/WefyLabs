"""Consolidate fresh evidence, then write the executive summary last."""
import csv
import json
import re
from urllib.parse import urlsplit

from v5_competitor_data import competitors
from v5_global_data import profiles
from v5_reports import DATE, OUT, ROOT, readable_prose, report, table, write


def read_rows(name):
    with (OUT/name).open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))


def registers():
    findings=[]
    for file in [ROOT/'docs/audit/v5_stage0/findings.jsonl',OUT/'findings.jsonl']:
        findings.extend(json.loads(l) for l in file.read_text(encoding='utf-8-sig').splitlines() if l.strip())
    write('finding_register.jsonl','\n'.join(json.dumps(r,ensure_ascii=False) for r in findings))
    country_by_url={p['url']:p['iso'] for p in profiles()}
    sources={}
    for file in sorted((OUT/'web_evidence').glob('*.txt')):
        raw=file.read_text(encoding='utf-8')
        for block in re.split(r'-{20,}\n',raw):
            head=re.search(r'^(.{0,350}?)\((https?://[^\s;)]+)',block,re.MULTILINE)
            if not head:
                continue
            title,url=head.groups();url=url.rstrip('.,')
            source=sources.setdefault(url,{'URL':url,'title':title.strip() or 'Untitled retrieved result',
                'publisher':urlsplit(url).netloc,'country':country_by_url.get(url,'GLOBAL/REGIONAL/UNSPECIFIED'),
                'publication_date':'UNKNOWN; relative/search dates not normalized without source confirmation',
                'access_date':DATE,'evidence_type':'PUBLIC_SEARCH_SNIPPET',
                'claim_supported':'Retrieval record only; support limited to captured source text, not independent product performance or legal sign-off',
                'confidence':'Source authenticity/content scope varies; not independently validated',
                'limitations':'Search/render extraction may be partial; exact contracts/current applicability require verification',
                'capture_files':file.name})
            if 'Source: open(' in block and 'Internal Error' not in head.group(0):
                source['evidence_type']='PUBLIC_PAGE_OPENED_PARTIAL_EXTRACTION'
            if file.name not in source['capture_files']:
                source['capture_files']+=';'+file.name
            match=re.search(r'Published:\s*([^;\n]+)',block)
            if match:
                source['publication_date']='As reported by retrieval: '+match.group(1)+'; verify exact source date'
    # Direct official download was parsed by the country-directory program.
    sources['https://unstats.un.org/unsd/methodology/m49/overview/']={
        'URL':'https://unstats.un.org/unsd/methodology/m49/overview/','title':'UN M49 country/area table',
        'publisher':'United Nations Statistics Division','country':'GLOBAL','publication_date':'UNKNOWN current table update',
        'access_date':DATE,'evidence_type':'PUBLIC_PRIMARY_HTML_PARSED','claim_supported':'248 unique alpha2 code records; six language copies deduplicated',
        'confidence':'H for captured table, not ISO licensed full export','limitations':'TW supplemented separately; market access not inferred',
        'capture_files':'un_m49.html;un_m49_parsed.json'}
    def normalized(url):
        parsed = urlsplit(url)
        return parsed.netloc.removeprefix('www.') + parsed.path.rstrip('/')

    def support(url, claim, kind, publication='UNKNOWN exact publication date'):
        matches = [r for u, r in sources.items() if normalized(u) == normalized(url)]
        for row in matches:
            row['claim_supported'] = claim
            row['confidence'] = 'H for captured source statement; downstream validity limited to stated scope'
            row['evidence_type'] += '; ' + kind
            row['publication_date'] = publication

    for p in profiles():
        support(p['url'], p['observation'] + '; workflow/localization/addressability are separate UNTESTED hypotheses',
                'PRIMARY_SOURCE_SCOPED_OBSERVATION')
    for c in competitors():
        support(c['source_url'], c['positioning_and_features'] + '; published price observation: ' + c['price_observed'],
                'VENDOR_CLAIMED; not independent task/security/performance verification')
    support('https://www.cea.gov.sg/about-cea/newsroom-publications/industry-statistics/',
            '997 agencies, 36816 individual agents at 1Jan2026; 43 agencies11–30 and12agencies31–50; budget-qualified buyers UNKNOWN',
            'PRIMARY_REGULATOR_COUNT', '2026-01-16 page update; reference date2026-01-01')
    support('https://www.mediaoffice.ae/en/news/2025/july/26-07/brokers-cement-their-role-in-dubai-real-estate-market-contributing-to-over-42000-transactions',
            '1223 registered brokerage offices H1 2025; not UAE firm count. Separate year-end DLD count conflict needs reconciliation.',
            'PRIMARY_GOVERNMENT_COUNT', '2025-07-26')
    support('https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf',
            'DPDP Rules1 phased rule groups immediate/one-year/eighteen-month; publication/Act commencement reconciliation required',
            'PRIMARY_GAZETTE', 'Dated2025-11-13; precise publication alignment with14Nov notification requires counsel')
    support('https://docs.fcc.gov/public/attachments/DA-26-12A1.pdf',
            'Narrow waiver for unrelated informational-message revocation requirement until31Jan2027; not blanket STOP suspension',
            'PRIMARY_REGULATOR_ORDER', '2026-01-06')
    support('https://ai.google.dev/gemini-api/docs/pricing.md',
            'Gemini3.6Flash Developer API dated standard paid benchmark inputUSD.75/M outputUSD3.75/M through31Dec2026, Jan2027 rates differ; selected SKU/account verify',
            'PRIMARY_PROVIDER_PRICE; dated/account-sensitive')
    support('https://support.stripe.com/questions/stripe-accounts-are-invite-only-in-india',
            'New Indian Stripe accounts invite-only; buyer-country does not establish merchant eligibility',
            'PRIMARY_PROVIDER_ELIGIBILITY')
    table('SOURCES.csv',sorted(sources.values(),key=lambda r:r['URL']))
    gaps=[('commercial','Paid WTP/deposit/renewal','None accessed','Actual authorized payment/renewal records','Blocks business validation'),
          ('distribution','Founder reach/team/budget','UNKNOWN','Named reachable buyer, funded support and engineering plan','Blocks launch confidence'),
          ('runtime','Clean PostgreSQL/Redis migration/races','Docker engine unavailable','Disposable supported runtime, bootstrap/parity/concurrency evidence','Blocks production readiness'),
          ('provider','WhatsApp/calendar/payment live account and rights','NOT TESTED','Scoped account permissions, test receipts and actual quote','Blocks live actions'),
          ('safety','All-path STOP and source/receipt binding','Partial selected tests only','Real mounted/task negative/race fixtures','Blocks live actions'),
          ('security','Whole tenant/file/vector/cache graph','Two confirmed failures, not exhaustive','Scoped regression for every parent/object/service generation','Blocks release'),
          ('cost','Actual support/provider/tax/FX and infra','ASSUMPTION scenarios','Invoices, rate versions, support logs and accountant review','Blocks pricing/margin claims'),
          ('causality','Incremental attended visits/cash','No customer cohort','Preassigned permissioned cohort, independent evidence and powered design','Blocks uplift/ROI claims'),
          ('reviews','Competitor prevalence/version/identity','Sparse public anecdotes','Matched buyer accounts and documented head-to-head','Blocks absence/superiority claims'),
          ('quality','Supported CI full green','Baseline failures/error; supplemental only','Relevant fixes and supported full suite after approved changes','Blocks release'),
          ('privacy','Full export/retention/deletion propagation','Partial erasure reproduction','Data inventory, lawful hold and downstream receipt tests','Blocks trust assertions'),
          ('market','Dubai offices conflict','1223 H1 versus9785 year-end2025','Reconcile official count definitions/activity/period; no average','Blocks UAE denominator'),
          ('directory','Current full ISO licensed export','UN248+TW supplement','Current authoritative full export reconciliation','Limits directory certification'),
          ('eval','Native-language quality/LLM safety','108 fixtures, zero model runs','Authorized held-out native-reviewed model/rule benchmark','Blocks autonomy/performance claims')]
    unknowns=[{'id': f'UNKNOWN-{i:03}','domain': d,'question': q,'current_state': s,'replacement_evidence': e,'decision_impact': impact,
                   'owner': 'Founder/engineering/counsel according to domain; proposed','status': 'OPEN','date': DATE}
              for i,(d,q,s,e,impact) in enumerate(gaps,1)]
    for p in profiles():
        unknowns.append({'id': f'UNKNOWN-{len(unknowns)+1:03}','domain': 'country:'+p['iso'],
            'question': 'Eligible firms, software spend, rights, localized law/tax/support and buyer access','current_state': 'Research profile incomplete; source-scoped observations only',
            'replacement_evidence': 'Regulator/entity dedup + 20 interviews/5 observations/3 paid offers/2 renewals + exact contracts/local counsel',
            'decision_impact': 'No numeric TAM/WTP or rollout recommendation','owner': 'Founder/local expert proposed','status': 'OPEN','date': DATE})
    table('unknowns.csv',unknowns)
    risks=[{'id': r['id'],'risk': r['title'],'kind': 'CODE/TEST EVIDENCE','severity': r['severity'],'status': r['status_label'],
                'evidence': r['evidence'],'mitigation': r['recommended_action'],'owner': 'Engineering proposed'} for r in findings]
    risks.extend({'id': r['id'],'risk': r['question'],'kind': 'EVIDENCE/COMMERCIAL GAP','severity': 'DECISION_GATE','status': 'UNKNOWN',
                      'evidence': r['current_state'],'mitigation': r['replacement_evidence'],'owner': r['owner']} for r in unknowns)
    table('risk_register.csv',risks)
    return findings,len(sources)


def execution_contracts():
    write('architecture_decisions.md','''# Proposed ADRs — not application changes

ADR001 COMPANION FIRST: retain current CRM system of record and permissioned CSV shadow import, because code breadth is not replacement parity and customer integration rights are unknown. Reject fourth CRM engine. Revisit after repeat paid workflow, actual source rights and customer-signed parity/rollback.

ADR002 DETERMINISTIC ACTION AUTHORITY: LLM only extracts/drafts authorized facts; tenant, suppression, hard budget, inventory freshness, money, lock and spend decisions deterministic. Reject prompt-only safety or provider failure as success. Tradeoff: human effort and fewer automated actions, measured before autonomy.

ADR003 EVIDENCE LEDGER/OUTBOX: versioned event envelope and per-event payload with tenant/source/idempotency, atomic command/outbox and inbox receipts. Preserve current canonical tables after parity review. Reject deleting old route generations without client contract evidence. Migration not approved; PostgreSQL clean bootstrap/races required.

ADR004 UNKNOWN IS VISIBLE: absent current source, legal policy, cost tariff or attendance/cash evidence blocks related claim/action; UI distinguishes missing from zero. Reject hardcoded certifications, confidence and fabricated normalized amounts. Tradeoff: lower apparent conversion/automation but honest decision trail.

ADR005 ONE COUNTRY/ONE WORKFLOW: IN CP missed-visit companion is a provisional implementation-fit choice, not validated demand. No geography expansion before rights, three renewals, sustainable contribution/support and evidence completeness. Revisit if another accessible paid buyer produces stronger evidence.
''')
    commands={
        '/proposed/v1/imports/preview':('Preview authorized CSV mapping without writes',['source_permission_ref','mapping_version','upload_ref']),
        '/proposed/v1/actions/approve':('Approve a scoped fact/policy version; execution still revalidates',['action_id','expected_version','approval_reason']),
        '/proposed/v1/visits/verify-attendance':('Submit evidence for independent review, never turn provider delivery into attendance',['visit_id','expected_version','evidence_ref']),
        '/proposed/v1/reports/cohort':('Read preassigned cohort/window counts with missingness, no fabricated causal uplift',['cohort_id','window_end']),
        '/proposed/v1/exports':('Create authorized portable manifest subject to role/retention',['scope_ref','purpose_ref'])}
    paths={}
    for path,(purpose,fields) in commands.items():
        paths[path]={'post':{'summary':purpose,'description':'PROPOSAL ONLY; not mounted in current application. Tenant from authenticated membership, never body-controlled.',
            'security':[{'tenantBearer':[]}], 'parameters':[{'in':'header','name':'Idempotency-Key','required':True,'schema':{'type':'string','minLength':1}}],
            'requestBody':{'required':True,'content':{'application/json':{'schema':{'type':'object','additionalProperties':False,'required':fields,
                'properties':{f:({'type':'integer','minimum':1} if f.endswith('version') else {'type':'string','minLength':1}) for f in fields}}}}},
            'responses':{'202':{'description':'Authorized command receipt; not external success'},'400':{'description':'Invalid request'},'403':{'description':'Denied scope'},
                         '404':{'description':'Unavailable scoped object'},'409':{'description':'Version/idempotency conflict'},'422':{'description':'Policy/evidence incomplete'},'503':{'description':'Dependency unavailable; no success fabrication'}}}}
    write('api_contracts_proposed.json',json.dumps({'openapi':'3.1.0','info':{'title':'WefyLabs PROPOSED contract sketch, NOT IMPLEMENTED','version':'0.1'},
        'paths':paths,'components':{'securitySchemes':{'tenantBearer':{'type':'http','scheme':'bearer'}}}},indent=2))
    write('pilot_report_template.md','''# 14-day report template — no completed customer pilot

Customer/permissioned scope, policy/provider/price version, signed offer and actual cash deposit reference (restricted), activation date and eligible cohort cutoff: UNKNOWN until filled.

Flow: eligible assigned treatment/control, attempted, accepted, delivered, human replies, qualified, valid match, booked, buyer-confirmed, independently verified attended, no-show/unknown, cancellation and evidence missingness. Distinct leads and visits separately. Main KPI=distinct independently verified attended leads/all preassigned eligible leads, within agreed window; report both cohorts and raw counts, not only percentages. Record post-assignment opt-outs without deleting inconvenient denominator records, following pre-registered ethical policy.

Safety: denied/foreign/STOP/stale-inventory cases, unexpected sends, provider failures/duplicates, incidents and scope changes. Operations: setup minutes, staff tasks/errors, support hours, billed usage, actual rate/tax/FX, total direct cost and contribution. Customer interpretation and refusal reasons. Never multiply buyer budgets by lead counts to claim recovered revenue.

Decision: renewal offer/actual paid decision, workflow repeated weekly, operational improvement relative to comparable baseline, missingness/power limitations and next evidence. 14days usually leading evidence only.45days review attendance and signed booking/cancellation evidence;90days contract/commission/invoice/receipts where mature;180days paid renewals, retained use and contribution. No cash/causal metric filled without evidence; no statistical test when design/sample inadequate.
''')


def founder_answers(actions):
    table_text='\n'.join(f"|{i}|{r['id']} — {r['title']}|`{r['code_path']}`|{r['acceptance_test']}|" for i,r in enumerate(actions,1))
    text=f'''# Six founder questions — globally reconciled, evidence-bound

**Nateeja: NARROW.** Product usable/paid demand unverified; fix stop-ship truth/security and test one supervised job before broad selling.

## Q1. Exact first customer and workflow

India-based owner of a10–50-agent CP/mandate brokerage handling developer-project leads, one reachable city to be verified. Sell a capped supervised missed-visit follow-up companion with permissioned CSV, not full Sell.Do/LeadSquared/Zoho replacement. Existing lead/inventory/communication/calendar modules reduce assumed build friction; no evidence yet that this exact buyer has an unmet funded problem. INR4999/14day pilot and separate4999/month renewal are hypotheses. Refuse launch until tenant and truth controls pass. Another reachable paid buyer with stronger rights/outcomes can overturn India.

## Q2. Five competitor weaknesses with strongest available customer evidence

1. Lofty unfinished/buggy feature/support allegation, REPORT01: one historical unverified-user report; address only through narrow tested acceptance and actual support receipts. Other users value the platform.
2. Lofty annual-exit frustration, REPORT02: current contract not inspected; propose transparent cancellable scoped pilot/export, not a claim Lofty's current terms are universally unfair.
3. LeadSquared setup learning curve, REPORT03: the same report values workflow flexibility. Test first-task/setup effort against configured LeadSquared with equal help, not against an unconfigured instance.
4. LeadSquared onboarding/service allegation, REPORT04: one non-adjudicated account, not prevalence. Bound scope/time/support and measure real onboarding before claiming better service.
5. FUB add-on cost/support reports, REPORT06/07: one-off and contradicted by positive support/training experiences; official pricing discloses add-ons. Compare actual full quote and total coordinator cost, not misleading base subscription alone.

Sources, exact dates/unknowns, context and positive counterevidence: [eight reports](complaints.csv), [hypotheses](complaint_register.csv). These are the strongest in a sparse sample, not five independently verified industry-wide deficits. No evidence supports saying Sell.Do/Zoho lack the selected workflow. No WefyLabs superiority measured.

## Q3. Ten highest-impact actions using existing modules

|Priority|Action|Canonical target|Acceptance|
|---|---|---|---|
{table_text}

Follow with receipt account/replay binding, execution-time inventory truth, durable spend limits and realPG bootstrap/race tests before live pilot. No rewrite is justified by code volume alone. Full top30 and owner/assumed effort/dependencies: [issues](github_issues.md).

## Q4. Five future innovations worth investigating

Inventory Evidence Passport (needs authorized reliable unit feed and willingness to pay for freshness); Follow-up Reliability Ledger (needs real receipts and repeated exception cost); Reversible Migration Studio (needs buyer export rights and measured import friction); Sales Process Experiment Engine (needs adequate cohorts, consent and independent outcome labels); Commission Dispute Evidence Vault (needs contractual source/commission rights and actual repeated dispute cost). Existing adjacent assets identified in111-row matrix. These are common/proposed concepts, not exclusive inventions. Before build: five observed jobs, configured-incumbent comparison, actual paid scope and sustainable direct cost; no generic AI feature moat.

## Q5. Why would a rational incumbent user switch?

Only if repeated paid operational benefit exceeds migration/training/overlap/support/security risk and lost integrations, with permitted exports, field/row parity, reversible rollout, usable mobile flow and demonstrable vendor reliability. Today this case is NOT PROVEN. Start companion; if incumbent configuration/coordinator solves it at equal/lower safe total cost, advise staying. An unwilling buyer or unsupported feed defeats the pitch regardless of a demo.

## Q6. My own money at risk

7days: preserve baseline, obtain scoped P0 approval, fix tenant/trust first; observe five owners and recent records with permission, no product growth spend.30days: prove hard constraints/consent/receipts, narrow four screens, three capped written offers after gates, seek two real deposits.90days: one working supervised cohort with honest attendance/effort/missingness and actual support costs; no global rollout, CRM rewrite or automated voice.365days: continue only after at least three paid renewals, repeated team use, positive contribution and source/legal/support readiness; otherwise narrow to a paid job, pivot service or pause. Do not fundraise on property-market value or hypothetical ARR.
'''
    write('founder_six_answers.md',text)
    return table_text


def main():
    checks=json.loads((OUT/'contract_checks_result.json').read_text(encoding='utf-8'))
    if not checks['successful']:
        raise ValueError('Contract checks not successful')
    execution_contracts()
    issues=read_rows('top30_issues_final.csv')
    lookup={r['id']:r for r in issues}
    action_ids=['ISSUE-001','ISSUE-002','ISSUE-031','ISSUE-032','ISSUE-003','ISSUE-004','ISSUE-005','ISSUE-006','ISSUE-007','ISSUE-011']
    actions=[lookup[i] for i in action_ids]
    action_table=founder_answers(actions)
    findings,source_count=registers()
    top10=[r for r in findings if r['severity']=='P0']
    p0text='\n'.join(f"- {r['id']} — {r['status_label']}: {r['title']}; `{r['file_path']}:{r['line_range']}`; evidence in finding_register.jsonl." for r in top10)
    p0text+='\n- SUSPECTED/UNKNOWN: all-path queued STOP suppression, ISSUE011/018; selected opt-out test is insufficient.\n- SUSPECTED/UNKNOWN: webhook account/replay/ordering binding, ISSUE019; selected HMAC test is insufficient.'
    write('top10_stop_ship_risks.md','# Eight reproduced/partial P0 findings plus two unproven release risks\n\n'+p0text)
    against=[
        'No actual buyer payment, renewal or observed operational outcome was accessed.',
        'Two real local JWT/HTTP tenant-boundary reproductions undermine release trust.',
        'A hard-filter fallback returns rejected properties, defeating the matching promise.',
        'Unknown FX parity and raw fallback can invert affordability decisions.',
        'Fixed confidence and raw amounts labelled AED overstate truth.',
        'Hardcoded certification/RLS assertions and partial erasure success are misleading.',
        'Three route generations/duplicates make canonical behavior and fixes harder to prove.',
        'SQLite baseline does not prove PostgreSQL migration, concurrency, RLS or durability.',
        'Incumbent CRM plus rules/templates and a coordinator may already solve the job.',
        'Workflow prompts and dashboards can be copied or bundled within90days.',
        'Portal/MLS/customer rights are not implied by an adapter or standard.',
        'Support, implementation and messaging can eliminate the proposed subscription contribution.',
        'Sparse complaints are not frequency, WTP or proof of missing competitor features.',
        'Inventory freshness cannot be inferred without an authorized authoritative owner/feed.',
        'Founder access/capacity, lawful release, attribution and repeat user adoption are all unverified.',
    ]
    favorable=[
        'CODE_IMPLEMENTED: mounted lead list/capture/update assets provide a reuse starting point, not full workflow proof.',
        'CODE_IMPLEMENTED: project/unit/price-book models and handlers exist; ownership defects must be fixed.',
        'CODE_IMPLEMENTED: communication action/receipt/approval components exist, subject to path/provider validation.',
        'TEST_VERIFIED selected scope: cross-channel opt-out test blocked a WhatsApp action.',
        'TEST_VERIFIED selected scope: valid/tampered/missing Meta HMAC cases behaved as recorded.',
        'TEST_VERIFIED selected scope: tenant A could not read B inventory project, a positive scoped boundary.',
        'CODE_IMPLEMENTED: Google provider fails on missing token rather than inventing success in the tested component.',
        'TEST_VERIFIED: local frontend typecheck,130specs,build and homepage boot succeeded under isolated configuration.',
        'TEST_VERIFIED baseline:3876backend cases passed within the disclosed imperfect environment; not full-green quality.',
        'TEST_VERIFIED audit: real negative fixtures now make important defect repairs falsifiable.',
        'DESIGN/ASSUMPTION: a permissioned read-only CSV companion may avoid replacing valuable incumbent history.',
        'DESIGN/ASSUMPTION: deterministic gates/templates could keep optional model usage bounded.',
        'DESIGN/ASSUMPTION: one supervised attendance job has a simpler denominator than a full revenue-platform promise.',
        'CUSTOMER_REPORTED limited scope: some setup/support/cost friction merits observation, alongside incumbent praise.',
        'ASSUMPTION: a founder with actual brokerage access may run cheap paid tests before platform investment; access not proved.',
    ]
    steel='### Fifteen reasons AGAINST\n\n'+'\n'.join(f'{i}. {s}' for i,s in enumerate(against,1))+'\n\n### Fifteen reasons FOR a narrow test, not a validated business\n\n'+'\n'.join(f'{i}. {s}' for i,s in enumerate(favorable,1))
    sections=[
      ('A','Executive verdict','NARROW the research/build scope; PAUSE customer-facing release until tenant, truth and privacy blockers pass. Provisional first market IN,10–50-agent CP/mandate brokerage, supervised missed-visit companion. Confidence high in scoped local defects, low in commercial choice. Three urgent corrections: tenant-owned compare/price-book access; hard budget/currency/availability truth; honest security/erasure responses. No product-market-fit/global leadership assertion.'),
      ('B','Repository provenance','Branch level-3, HEAD1179b24e2ea2613fcfe72837b809bbd1c41879a6. Remote is BeetleLabs; WefyLabs identity/rename not verified. ResearchZIP matches3010compared files except one .vscode content delta and408EOL-only changes, superseding historical ancestry claim. Existing settings/audit/scratch work preserved. Windows/Python3.14/SQLite baseline, Docker engine unavailable. No production/provider/customer financial access. [Snapshot](../v5_stage0/00_snapshot_and_environment.md).'),
      ('C','Architecture','1069effective method/path registrations inclaliases/docsHEAD,410model tables,68Celery tasks,51queues,29beat entries; these are inventory counts, not working-feature counts. Eight duplicate pairs and nested legacy aliases make canonical handler choice important. Alembic51revisions,onehead,two bases; irreversible baseline means restore plan rather than imaginary down guarantee.247static-unreachable candidates not proven dead. [Architecture](01_architecture_map.md), route/table/task CSVs indexed in evidence index.'),
      ('D','Feature truth','[93source-grounded jobs](feature_truth_matrix.csv):88mounted-function candidates and5UNKNOWN; CODE_IMPLEMENTED does not mean UI/provider/tenant/runtime complete. Regression findings supersede broad feature candidates. No feature upgraded to TEST_VERIFIED from nearby filenames or mocks. [Method](02_feature_truth_matrix.md).'),
      ('E','Lead-to-revenue truth','received→assigned→attempted→accepted→delivered→human reply→qualified→valid match→booked→confirmed→attended→offer→booking verified→commission due→cash/refund. A path can stop/fail/revoke at every stage; no implicit leap. Six failure traces include intake duplicate, STOP, unavailable inventory, approval/timeout, calendar failure and post-visit outcome gaps; source versus executed scope in [trace](03_value_chain_trace.md). [Event contracts](23_data_trust_and_revenue_proof.md).'),
      ('F','Security/privacy stop-ship','[Top ten risks](top10_stop_ship_risks.md) separates eight reproduced/partial P0 findings from two unproven all-path suppression/receipt risks. [Security](05_security_and_tenancy.md), [privacy/trust](08_compliance_in_code.md), [finding register](finding_register.jsonl). No global exploit-count claim from dependency candidates. Four key-shaped fixtures suspected, never credential-validated; npm6moderate package paths share one advisory, not six exploits.'),
      ('G','Worldwide atlas','[249-code directory](country_directory.csv), [25focused research profiles](country_research_profiles.md), [atlas](country_market_atlas.csv). Deep research remains incomplete: not20decision-grade markets. Agency/individual/branch/active buyer definitions kept separate; Dubai official office figures conflict. No comparable country CRM revenue series verified; property asset/commission/transaction values are context only. Source access/date and data limits in [Stage15](15_global_market_atlas.md).'),
      ('H','TAM/SAM/SOM','Actual market NOT ESTIMABLE without active eligible firms and WTP. eligible=active_firms×size×lead×budget×contactability×integration; annualTAM=eligible×achievableARPA; SAM applies legal/service/integration shares;36mSOM=min(SAM,retained capacity accounts×ARPA). [75scenario-country rows](market_model.csv) retain unknowns; SG55registered11–50agencies supports only explicitly hypothetical arithmetic. No global sum/double count. [Model](16_global_TAM_SAM_SOM_WTP.md).'),
      ('I','WTP and pricing','Published competitor rates are benchmarks, not payment for WefyLabs. Seed/docs disagree on annual price/quotas; active contracts/catalog not inspected. INR4999pilot and monthly renewal separately unvalidated. [Stage12](12_pricing_and_unit_economics.md), [150country/segment cells](wtp_hypotheses.csv), [ten-market economics](geo_unit_economics.csv). Actual support, tax, provider/BSP and FX may dominate model cost.'),
      ('J','Region/ICP ranking','[Stage17](17_global_jobs_and_research.md) and [country scoring](country_launch_scorecard.csv) use exact prompt weights but mostly assumed scores. India leads implementation-fit; no measured urgency/reach/WTP. SG agency evidence clearer; AE rights/permits/count reconciliation harder. US/UK replacement and licensed-feed workflows add friction. Synthetic sensitivity frequencies are not market probabilities. Another actual reachable paying buyer can overturn the ranking.'),
      ('K','Competitor landscape','[33offers/substitutes](competitors.csv), [25dimension matrix](competitor_feature_matrix.csv), [15battlecards](battlecards.md). Mostly VENDOR_CLAIMED/UNKNOWN; no fabricated NO. Sell.Do/Buildesk/Farvision property operations, LeadSquared field/routing, USIDX platforms, UK agency tools, horizontal CRM and BSP/automation/current coordinator are credible alternatives. Brand groups/rebrands not independent company counts.'),
      ('L','Weakness evidence','[33gap hypotheses](complaint_register.csv) linked to[eightactual sparse reports](complaints.csv). Strongest limited themes: Lofty feature/support and exit frustration, LeadSquared setup/service, FUB cost/support. Same sources include praise; current contracts/identities/prevalence unknown. No Sell.Do/Zoho absence claim or universal gap. [Ten experiments](top10_gap_experiments.md).'),
      ('M','Stay/switch','Switch only after measured incremental benefit exceeds data/training/contract/overlap/support/risk and lost features. Incumbent may configure/bundle same workflow. Start reversible read-only companion; satisfied user should stay if configured incumbent meets need. [33incumbent plans](incumbent_displacement_plans.csv), [migration/moat](27_migration_switching_and_moat.md).'),
      ('N','Jobs and failure economics','[15ICP jobs](jobs_and_icps.csv) distinguish developer/CP, buyer representation, listing, resale, rental and unrelated property management. Repeated missed-visit coordination is a hypothesis, no observed loss count/value. Prioritize permission, source status, handoff, actual attendance and staff effort. [30unbiased interview questions](buyer_interview_bank.md); record OBSERVED separately from INTERVIEW_CLAIM/INFERRED/UNTESTED.'),
      ('O','Strategic models','[Posture scorecard](product_posture_scores.csv) compares replacement, companion, standalone, enterpriseAPI/white-label and servicehybrid; scores ASSUMPTION. Choose existing-CRM companion. Full replacement loses on parity/migration/support; API/white-label loses on procurement/rights and proof time; service can learn only if labor priced. Revisit after repeat paid workflow and actual customer constraints.'),
      ('P','Integration feasibility','First two: authorized CSV then approved WhatsApp path; GoogleCalendar optional. [25connector matrix](connector_matrix.csv). RESO is standard, not MLS data; Zoopla public listingsAPI withdrawn; portal upload docs do not grant read rights. India/UAE/SEA/LATAM/Africa specific contracts oftenUNKNOWN. No partnership/live test; stop or permitted shadow import on rights loss. [Stage20](20_global_integrations_feasibility.md).'),
      ('Q','Opportunity universe','[111rows](feature_opportunity_matrix.csv)=93current jobs+18marked concepts. P0 five capabilities only: import/quality, queue, approved follow-up/receipts, visit evidence, honest cohort results. [15PRDs](top15_prds.md) cover states/input/UI/API/DB/worker/permissions/negative tests/cost. Five rejected ideas: autonomous voice, protected-trait scoring, unauthorized scraping, inventory exchange before rights, investment guarantees.'),
      ('R','Paid wedge/MVP','One supervised lead→missed-visit review→current fact/consent check→human approval→receipt→buyer-confirmed slot→independent attendance→cohort report chain. [MVP](11_paid_mvp_spec.md), [four-screenUX](24_world_class_product_ux.md), [pilot terms](pilot_agreement_outline.md), [15minute synthetic demo](sales_materials.md). No live-send/default autonomy; exact underlying modules require fixes and runtime contracts.'),
      ('S','AI safety','[108localized synthetic cases](ai_redteam_synthetic.jsonl), [11agent boundaries](agent_responsibility_matrix.csv), [eval spec](eval_spec.md). Model runs0; no invented score/latency/F1. Draft/summary optional; tenant/consent/FX/locks/cost/cash deterministic. Retrieved instructions untrusted; least-privilege tools/schema/fact checks and human handoff. Native review/real held-out eval pending. [Stage22](22_ai_agent_and_evaluation.md).'),
      ('T','Data/inventory truth','[Stage23](23_data_trust_and_revenue_proof.md) defines canonical org/person/household/source/unit/listing/price/message/visit/commission/action/evidence aggregates; reuse existing verified candidates, no fourth engine. Authority+version+timestamp+TTL+rights for every property claim; UNKNOWN/EXPIRED/CONFLICTED blocks. Shared phone never global identity/consent. Dated FX and canonical minor amounts/area units/localized display. [Strict21event schema](workflow_event.schema.json).'),
      ('U','Causal/revenue analytics','Main rate=distinct independently verified attended leads/all preassigned eligible leads in fixed window; treatment/holdout assigned before action. Provider acceptance/delivery/agentGPS is not independent attendance. Need cluster/power/missingness review;14days generally operational leading evidence only. [Report template](pilot_report_template.md) and45/90/180day booking/cancellation/cash/renewal plan. Actual incremental lift UNKNOWN, not a fabricated zero or budget-value sum.'),
      ('V','UX','[Eightrole journeys and15screen budget](24_world_class_product_ux.md), [exactscreen files](screen_inventory.csv), [ninetask study](ux_task_test_plan.csv). Four P0 routes: dashboard, leads+drawer, calendar, revenue-intelligence. Required loading/empty/denied/partial/offline/stale/rollback states, evidence badges and actionable receipts. WCAG2.2AA/mobile/RTL/DST are proposed checks, not passed usability/accessibility. No decorative button or aspirational screenshot treated as working UI.'),
      ('W','Legal/platform gates','[25jurisdiction rows](jurisdiction_compliance.csv), [policy config](jurisdiction_policy_proposed.json): all live readinessRED; no counsel sign-off. India phasedDPDP/TRAI/stateRERA, USnarrowFCCwaiver/stateprivacy/FairHousing/MLS, CanadaCASL/provinces, UKPECR/AML, EEA national rules/AIArticle50, Gulf permits/privacy, ANZspam, SEA/LATAM/Africa gaps kept explicit. Official observations do not certify compliance. Unknown legally material condition fails closed; prototype not production enforcement.'),
      ('X','Localized commercial offer','[Tenmarkets×3demands×3accountlevels](geo_unit_economics.csv) with explicit hypothetical FX/labor/Meta rate/infra/support; no actual global tariff/tax/margin. Merchant country matters: StripeIndia invite-only; foreignbuyer≠foreignmerchant eligibility. Price cap/transport/account/tax/renewal before deposit. Stage12base scenario only12.10%contribution before overhead/setup; stress negative. No90%margin claim.'),
      ('Y','Acquisition/sales','[50selection slots](first50_account_design.csv) contain no invented company/contact; [permissioned channels](GTM_channel_hypotheses.csv), [English/Hinglish materials](sales_materials.md), [15graded pitches](positioning_pack.csv). Begin one reachable owner/referral channel; research separate from selling. Track offers/deposits/activation/repeatuse/renewal/cash/support/CAC; no outreach performed or “zero missed leads” copy.'),
      ('Z','Migration/retention/moat','[Migration tests](migration_acceptance_tests.md) and[Stage27](27_migration_switching_and_moat.md): preview, row/field parity, reviewed collisions, reversible commands, customer export and honest erasure. Evidence/process habit/authorized partnerships might create defensibility after proof; genericAI/dashboards do not. Incumbent90daycopy/freebundle/APIblock can defeat the case; no unauthorized PII training/aggregation.'),
      ('AA','P0/top30remediation','[Top30stableIDs](top30_issues_final.csv), [GitHub-readycopy](github_issues.md), [top10risks](top10_stop_ship_risks.md). Stage8added031/032 without renumbering;025/027 retained secondary. Each issue has target, actual evidence label, assumed effort, dependencies and negative/positive acceptance. UNKNOWN verification tasks are not counted as reproduced bugs. Only audit artifacts changed; Stage32not entered.'),
      ('AB','Roadmap','[7/30/60/90/180/365windows](13_roadmap_and_issues.md), [detailedrows](roadmap.csv). Maximum4tasks/two-week sprint with1–2engineers, security/truth→supervisedworkflow→PG/providerproof→paidlearning→renewal. Estimates not calendar commitments; legal/provider/customer waits unknown. Founder owns permission/budget/observations. Defer worldwide/nativevoice/CRMrewrite/service-mesh/exchange/guarantees.'),
      ('AC','QA/SRE/release','[Test reality](06_test_reality.md), [SREtargets](29_scalability_sre_and_finops.md), [threatmodel](threat_model.csv), [runbooks](operations_runbooks_proposed.md). Baseline5failed/3876passed/44skipped/1collectionerror;5targeted supplemental passes do not erase it. New9contract/prototype tests passed after enabling required format dependencies; initial date-format failure preserved. JSON structure cannot prove ownership/currency authority. NoPG/load/backuprestore/provider production proof. READYTO TEST audit/specification; NOT READYTO PILOT or SCALE.'),
      ('AD','Finances/expansion','[12/24/36month model](financial_scenarios_12_24_36.csv) and[monthly formulas](financial_scenarios_monthly.csv) are hypothetical expected values, not company forecasts. INR600000startingcash assumption reaches negative inmonth7bear/month8base; bull positive at12months only with assumed price/churn/support/capacity. Payroll/support buckets separate; taxes/actual workingcapital unknown. Receipts, recognized revenue, ARR and net cash distinct. No second country before3actualrenewals+contribution+rights+supportgates.'),
      ('AE','Adversarial investment memo',steel+'\n\nCheapest falsification: five owner observations with recent100leadrecords each where permitted (3/5 documented repeated gap; fewerthan2 fails); three capped written offers (2paiddeposits pass,0fail,1inconclusive); fivecoordinators×10matchedtasks (>=90%correct,zero unsafe,median effort<=80%baseline,<=2supporth/account/week aftersetup). Thresholds are proposed decision rules, not empirical validation. If incumbent parity, no rights/payments/renewals or negative contribution persists, narrow/pivot/pause. [Sixfounderanswers](founder_six_answers.md).'),
      ('AF','Sources/uncertainty','[Sourceledger](SOURCES.csv) contains '+str(source_count)+' distinct retrieved URLs; search snippets/opened-page partial extraction labelled separately, not every result used as a claim. [39openuncertainties](unknowns.csv), [riskregister](risk_register.csv), [evidenceindex](EVIDENCE_INDEX.md), [progress](progress.json). Every scenario assumption stays explicit; no trial/interview/provider/counsel/invoice fabricated.25countryprofiles incomplete, actualTAM/WTPnotestimable. Fullmasterobjective not claimed completed beyond available evidence; Stage32requires exact scoped approval.')]
    body='# Final consolidated blueprint — NARROW, release blocked\n\nEvidence snapshot: 7 November 2026. Consolidated: 8 November 2026. Human summary: business hypothesis narrow rakhein; code defects fix/test kiye bina customer rollout na karein. Public-source observations, executed local tests and proposed designs are distinct.\n\n'
    body+='\n\n'.join(f'## {letter}. {title}\n\n{text}' for letter,title,text in sections)
    body+='''

## Final founder decision block — exactly12 answers

1. **Country/region:** India first, one reachable city to be established, not worldwide; current INR/CP code fit only, commercial confidence LOW. No city access or demand invented.
2. **Paying buyer:** owner/principal of a10–50-agent CP/mandate brokerage with funded coordinator work and permissioned lead/unit sources; willingness to pay UNTESTED.
3. **Costly job:** follow up missed property visits and independently verify what happened without losing consent/inventory truth; unmet frequency/economics still must be observed, not claimed absent in incumbents.
4. **Wedge:** supervised existing-CRM companion, one eligible cohort and evidence-backed next-action queue; buy only if configured incumbent/current staff cannot solve it safely for lower total cost.
5. **Paid offer:** proposed14days,3users,200eligibleleads, INR4,999 plus explicitly determined tax/transport cap; starts only after release/rights/provider gates; no outcome guarantee or automatic renewal.
6. **Primary KPI:** distinct independently verified attended leads / all preassigned eligible leads within agreed observation window; display treatment/holdout counts and missingness. No delivery/GPS/booking-as-attendance.
7. **Initial integration:** customer-authorized CSV export with mapping/dry-run/consent lineage; read-only shadow fallback, no contact permission inferred. Approved WhatsApp is second connector for later live supervised actions; stop when rights missing.
8. **Honest line:** “We are testing a supervised workflow for following up missed property visits and checking attendance evidence.”
9. **Top10actions:** the ten canonical targets/acceptance contracts immediately below; scoped approval required for application changes, no deployment authorized.
10. **Threefalsifiers:** five observed budget-owner cohorts; three written paid offers with actual deposit decisions; matched controlled coordinator task test, with thresholds inAE. None conducted.
11. **Six-monthsurvivalmetric:** at least3independent organizations actually renew at the offered target price with repeat weekly workflow and positive direct contribution including support; zero unresolved release blockers, lawful data rights and independent evidence required. Proposed decision threshold, not actual traction.
12. **Verdict:** NARROW business research/build scope; pause live release. Stop if tenant/rights/legal barriers persist,0deposits after two documented offer iterations, no3renewals bysixmonths, configured-incumbent parity or unsustainable contribution/support. Do not expand on code count or hypothetical ARR.

|Priority|Specificaction|Canonicalpath|Acceptance|
|---|---|---|---|
'''+action_table+'''

Stage32 boundary: the adopted master prompt says “ONLY after I reply APPROVED: <list of issue IDs>.” Continuous stage batching authorizes this audit/research/design work; it does not select an application-fix scope. No application source fix, branch/commit, push, live provider call or deployment was performed. First reviewable batch proposed: ISSUE001/002/031/032 with exact acceptance in github_issues.md. Existing checkout changes must be preserved in an isolated safe change workflow when that scope is approved.
'''
    report(31,'31_final_decision_and_blueprint.md',body,[
        'Commercial/customer/provider/legal evidence unavailable; market research depth incomplete',
        'Actual TAM/WTP/cost/ROI unknown; all forward scenarios hypothetical',
        'Stage32 application fixes await scoped approval; release blocked'])
    ledger=json.loads((OUT/'progress.json').read_text(encoding='utf-8'))
    ledger['32']={'stage':32,'status':'AWAITING_SCOPED_APPROVAL','artifact':'docs/audit/v5/github_issues.md',
                  'limitations':['No approved issue list; no application modification or deploy authorization'], 'updated_date':DATE}
    write('progress.json',json.dumps(ledger,indent=2))
    index=['# Fresh v5 evidence index','Canonical report: [A–AFblueprint](31_final_decision_and_blueprint.md). Statuses preserve limitations; historical docs outsidev5 are not fresh proof.']
    for stage in range(32):
        entry=ledger[str(stage)]; target=entry['artifact'].removeprefix('docs/audit/v5/')
        if stage==0: target='../v5_stage0/00_snapshot_and_environment.md'
        index.append(f"- Stage{stage}: [{entry['status']}]({target}); limitations: {'; '.join(entry['limitations']) or 'None recorded'}")
    index+=['\n## Executed evidence and generated contracts',
        'Baseline backend: backend_suite_invocation.json, backend_suite.log/xml, backend_test_results.csv; supplemental: backend_supplemental.*. See Stage6 before interpreting.',
        'Audit reproductions: test_v5_regressions.json/log, test_v5_security.json/log, test_v5_compliance.json/log; source tests in tests/audit. Passing reproduction means unsafe current behavior exists.',
        'Contract-only checks: contract_checks_result.json (9passed); initial date-format failure preserved contract_checks_initial_result.json. Command: uv run --no-project --with "jsonschema[format-nongpl]==4.26.0" python scripts/audit/v5_contract_checks.py. Does not invoke application/model/provider.',
        'Feature truth93; opportunity111; competitor33; namedbattlecards15; gap hypotheses33 and actualreports8; directory249; focusedcountryprofiles25incomplete; marketcells75/WTPcells150; geocost90; AIcases108andmodelruns0; strict eventvariants21; topissues30+secondary2.',
        'Source retrieval type and exact captures: SOURCES.csv + web_evidence/. Unknowns: unknowns.csv. Findings: finding_register.jsonl includes Stage0 and freshv5 only; historic canonical register preserved.',
        'Design-only execution assets: top15_prds.md, architecture_decisions.md, api_contracts_proposed.json, workflow_event.schema.json, jurisdiction_policy_proposed.json, pilot_agreement_outline.md, pilot_report_template.md, operations_runbooks_proposed.md. No proposed contract claimed mounted.',
        'Audit generators: scripts/audit/v5_stage*.py plus v5_reports/global_data/backlog_data/ledger. Safe baseline runner and network/environment guards documented in Stage0/6. No live external account action.']
    write('EVIDENCE_INDEX.md','\n\n'.join(index))
    write('DELIVERABLE_STATUS.json',json.dumps({'evidence_snapshot_date':DATE,'finalized_date':'2026-11-08','analysis_stages_recorded':32,'application_fixes':'NOT STARTED: scoped approval required',
          'quantitative_artifacts':{'feature_truth':93,'feature_opportunity':111,'competitors':33,'battlecards':15,'hypotheses':33,'actual_public_reports':8,
                                    'country_codes':249,'focused_profiles':25,'decision_grade_deep_dives':0,'synthetic_AI_cases':108,'LLM_runs':0,'event_variants':21,'prioritized_issues':30},
          'critical_incomplete_requirements':['20decision-grade country deep dives not established; profiles disclose gaps','Full primary legal/portal/contracts bymarket incomplete',
             'No actual WTP/interviews/paidpilot/renewal/counterfactual','No production or PostgreSQL/Redis/provider/restore/load verification'],
          'meaning':'All available local/public-source stage artifacts delivered with limitations, not full real-world validation or master-objective completion'},indent=2))
    state='''# v5 execution state — 8 November 2026

Fresh audit/research/design stages0–31 are documented with limitations in [progress](v5/progress.json); Stage32 awaits scoped issue approval from the adopted master prompt. [FinalA–AFblueprint](v5/31_final_decision_and_blueprint.md), [status contract](v5/DELIVERABLE_STATUS.json). No running test session remains. Do not restart the28minute baseline without reason.

Baseline:5failed,3876passed,44skipped,1collectionerror; supplemental5targetedpasses under disclosed environment changes. Nine proposed-contract/prototype checks passed with required format extras; initial format-check failure preserved. Frontend130specs,typecheck,lint(withwarnings),build and localhomepage passed. Passing defect reproductions are not fixes.

Current verdict NARROW business scope, pause live release. Eight scoped reproduced/partial P0 findings include two tenant failures and false trust/privacy responses. Market/company/tenant/rights/legal/support/WTP assumptions remain unresolved.25country profiles incomplete, no decision-grade depth or numeric actualTAM claimed; no customers/credentials/provider financials accessed.

Application code untouched; pre-existing .vscode/settings.json and historical audit/scratch work preserved. No commit/push/deployment/outreach/live account action. Proposed first scoped fix batch ISSUE-001, ISSUE-002, ISSUE-031, ISSUE-032; exact paths/acceptance in v5/github_issues.md. All forward implementation/provider actions still gated. Final checks are recorded in v5/final_verification.json; evidence retrieval dates remain7November2026, not falsely refreshed to the finalization date.
'''
    (ROOT/'docs/audit/V5_EXECUTION_STATE.md').write_text(readable_prose(state),encoding='utf-8')
    # Executive summary is deliberately written after detailed consolidation/registers.
    summary='''# WefyLabs — executive decision, 8 November 2026

Evidence snapshot: 7 November 2026. Customer validation remains outstanding.

**NARROW.** Existing code mein useful assets hain, lekin live paid pilot abhi ready nahin. Fix/test tenant boundaries, recommendation truth and misleading trust/privacy responses before customer release. Commercial demand, actual costs and renewals remain unverified.

**Real evidence:** two authenticated cross-tenant HTTP/SQLite/JWT failures; rejected properties returned after hard filtering; unsafe FX fallback; unsupported95%confidence/rawAED labeling; hardcoded security claims and incomplete erasure success. Full backend baseline5failed/3876passed/44skipped/1collectionerror;5supplemental passes do not make it green. Frontend130specs/typecheck/lint/build passed locally. Nine new contract/prototype checks passed; no provider/LLM/production proof.

**First buyer/workflow, provisional:** India owner of a10–50-agent CP/mandate brokerage, one reachable city, supervised missed-property-visit companion. PermissionedCSV first, approvedWhatsApp second; retain currentCRM. Four screens: queue, lead/action review, visits, evidence/results. Proposed14daypilotINR4,999 with3users/200eligibleleads, explicit usage/tax/support cap and no guarantee; WTP not established.

**Primary measure:** independently verified attended leads/all preassigned eligible leads; accepted/delivered/booked is not attendance, listing value is not collected brokerage.14days mainly activation/effort/evidence;45/90/180days verify booking/cancellation/cash/renewals and design limitations.

**Top 10 actions:** ISSUE-001 tenant comparison; ISSUE-002 price-book ownership; ISSUE-031 truthful security; ISSUE-032 honest erasure; ISSUE-003 no rejected-candidate fallback; ISSUE-004 unknown FX; ISSUE-005 fail closed on FX error; ISSUE-006 real currency provenance; ISSUE-007 remove unsupported confidence; ISSUE-011 prove all-path STOP suppression. Exact targets and acceptance: [GitHub-ready issues](github_issues.md). No application fix performed; Stage 32 requires scoped approval.

**Business test:** five budget-owner observations, three written paid offers seeking two actual deposits, matched coordinator tasks with zero unsafe actions and measured effort. Six-month survival threshold proposed:3actual paid renewals with repeated weekly use, positive direct contribution including support and no unresolved release blockers. If incumbent configuration meets the job cheaper, recommend staying.

**Worldwide limits:** 249 country codes, 25 focused but incomplete research profiles, 33 competitor offers, 111 opportunities, 108 synthetic AI cases. Twenty decision-grade markets, actual TAM/WTP, competitor superiority, local counsel sign-off and paid customer outcomes remain unverified. Base cost contribution is thin; support/usage can make it negative. No simultaneous worldwide launch.

[FullA–AFreport and12founderanswers](31_final_decision_and_blueprint.md) · [Sixdetailedquestions](founder_six_answers.md) · [Evidenceindex](EVIDENCE_INDEX.md) · [Sources](SOURCES.csv) · [Unknowns](unknowns.csv).
'''
    write('EXECUTIVE_SUMMARY.md',summary)
    canonical=ROOT/'docs/audit/EXECUTIVE_SUMMARY.md'
    # Preserve prior output rather than silently deleting the historical audit conclusion.
    backup=ROOT/'docs/audit/EXECUTIVE_SUMMARY_PRE_V5_ARCHIVE.md'
    if canonical.exists() and not backup.exists():
        backup.write_bytes(canonical.read_bytes())
    canonical.write_text((OUT/'EXECUTIVE_SUMMARY.md').read_text(encoding='utf-8').replace('](github_issues.md)','](v5/github_issues.md)').replace('](31_final_decision_and_blueprint.md)','](v5/31_final_decision_and_blueprint.md)').replace('](founder_six_answers.md)','](v5/founder_six_answers.md)').replace('](EVIDENCE_INDEX.md)','](v5/EVIDENCE_INDEX.md)').replace('](SOURCES.csv)','](v5/SOURCES.csv)').replace('](unknowns.csv)','](v5/unknowns.csv)'),encoding='utf-8')
    print(json.dumps({'stages':32,'findings':len(findings),'retrieved_URLs':source_count,'verdict':'NARROW','stage32':'AWAITING_SCOPED_APPROVAL'}))


if __name__=='__main__':
    main()
