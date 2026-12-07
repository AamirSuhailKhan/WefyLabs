"""Sequential migration, GTM, operations and capacity-constrained financial plans."""
import json
import random

from v5_competitor_data import competitors
from v5_reports import DATE, report, table, write


def stage27():
    approaches=[('Full CRM replacement',1,1,1,1,1,2,2,1),('Existing CRM companion',4,3,4,4,5,4,3,4),
                ('Standalone visit workflow',4,4,3,3,4,4,3,4),('Enterprise API/white label',2,2,2,3,3,2,3,2),
                ('Service+software hybrid',3,3,4,4,4,3,2,3)]
    keys=['implementation','price','onboarding','adoption','reversibility','proof_time','margin','integration']
    table('product_posture_scores.csv',[dict(posture=x[0],**dict(zip(keys,x[1:],strict=True)),
          unweighted_score=sum(x[1:])/40*100,basis='ASSUMPTION 1poor–5favorable; no customer measurement') for x in approaches])
    plans=[]
    for c in competitors():
        plans.append({'incumbent': c['Competitor'],'source': c['source_url'],'access_date': DATE,
                          'stay_reason': c['positioning_and_features'],'discontent_trigger': 'Observed repeated exception not resolved through current configuration/support',
                          'export_rights': 'UNKNOWN; obtain actual customer/provider contract; no credentials or bypass',
                          'import_plan': 'Read-only redacted CSV shadow first, field/row/source permission preview; notes/transcripts only with rights and retention',
                          'dedup': 'Tenant+source ID/version; human collision review; reversible merge; consent never inferred',
                          'stage_mapping': 'Customer-approved dictionary, preserve original stage/custom fields/owner/time/unknowns',
                          'inventory': 'Authorized unit/listing source lineage; no automatic grant from export',
                          'two_way_sync': 'Deferred until field authority/ETag/cursor/deletion/reconciliation proven',
                          'training': 'One coordinator observed task, agreed local support window, help/rollback receipt',
                          'rollback': 'Disable pending actions, export all pilot events, reverse allowed imported mutations, reconcile source counts',
                          'overlapping_billing': 'Disclose current CRM+companion/provider cost and cancellation terms; no forced replacement',
                          'acceptance': 'All rows accounted; zero foreign data/consent inflation; replay one effect; export usable; owner signs parity exceptions',
                          'status': 'PROPOSED; not migration performed'})
    table('incumbent_displacement_plans.csv',plans)
    write('migration_acceptance_tests.md','''# Proposed migration acceptance — not executed

1. Dry-run10 valid,2 malformed,2 duplicate,1 foreign-parent synthetic rows: every row accounted, no persistent side effects.
2. Map custom stage/owner/date/unknown consent; original values preserved and unauthorized staff rejected.
3. Repeat approved batch key: one effect, stable source IDs; changed source version requires explicit update preview.
4. Shared phone for two persons: collision queue, no automatic household merge or consent inheritance.
5. Rollback permitted import: original fields restored, new records tombstoned with lineage; post-import manual changes preserved or reviewed as conflict.
6. Export full authorized pilot state, attachments/refs and receipt manifest; foreign rows excluded; buyer can parse it without WefyLabs service.
7. Source token revoked/cursor expired: visible degraded state, no invented freshness, no unauthorized backfill; reconcile before healthy.
8. Two-way version conflict:409/review, never silent overwrite; source deletes propagate with legal-hold exceptions and receipts.
9. Delete request after pilot: in-scope identifiers and downstream status reconciled; partial/held explicit.
10. Sign-off: row/field totals, errors, exclusions, permissions, support hours, source parity and rollback rehearsal recorded by customer owner.
''')
    report(27,'27_migration_switching_and_moat.md','''# Companion first; earn the right to replace

**Nateeja:** assumed posture scores companion ko favor karte hain; no rational switch case proved yet. [Posture scores](product_posture_scores.csv), [33 incumbent playbooks](incumbent_displacement_plans.csv), [migration acceptance](migration_acceptance_tests.md). Export rights and current API terms UNKNOWN per buyer; published features do not grant data rights.

Ladder: permissioned read-only shadow import → one human-approved workflow → scoped integration proof → side-by-side paid pilot → selective migration after parity → full replacement only after real acceptance, export/rollback and contribution. Current ladder position: design/audit; pilot release blocked. A satisfied incumbent user should stay unless measured incremental value exceeds migration, training, overlap cost, operational/security risk and lost features.

Migration simulator proposal: original manifest/hash/row count → mappings and PII/consent authority → validation/rejection preview → duplicate/household collision review → reversible batch approval → field/row parity report → customer sign-off → portable export and rollback receipt. No simulator application implementation authorized here. Preserve historic transcripts/notes only when necessary and permitted; missing records remain unknown. Training and local hours are real direct costs.

Defensibility ladder, all unproved commercially: reliable repeat job → permissioned source/evidence provenance → audited outcomes and user habit → trusted partners with actual rights → replicable safe integration/support economics. Generic prompts, model APIs, dashboards, module count and synthetic tests are not moats. No sale, aggregation or model training on client PII without appropriate authorization/lawful basis; country/contract rights to derived data must be explicit, not presumed.

90-day attack: incumbent copies/bundles free, offers better training/discounts or blocks API. Survive only if buyer still pays for measured operational value and permitted portability at positive contribution; otherwise narrow, pivot service or stop. No empirical defense exists yet. Customer-owned export is mandatory and must not be withheld to manufacture lock-in.

Measure time_to_first_verified_value from approved eligible import; import errors/total rows; successful reconciled syncs/attempted syncs; weekly teams repeating core workflow/activated teams; support hours/account; successful usable exports/requests; actual renewal at offered price. Current values UNKNOWN. Promised service windows/incident escalation must match founder capacity; no24/7 enterprise SLA or certification without operational evidence. Vendor questionnaires/DPA/retention/subprocessors/continuity/contract cancellation and final export are prerequisites, not branding.
''',['No actual migration or incumbent customer switch','Defensibility and posture economics unvalidated'])


def stage28():
    criteria=[]
    strata=[('10–19 agents, CP mandate team','Existing CRM; missed-visit log available'),
            ('20–50 agents, CP mandate team','Separate coordinator; permissioned follow-up evidence'),
            ('10–50 agents, multi-project brokerage','Named unit-status owner; documented stale-status exception'),
            ('10–50 agents, owner-led brokerage','Recent software renewal; budget owner willing to compare current workflow'),
            ('10–50 agents, brokerage referred by authorized integrator','Actual source/export rights and no tied exclusive contract barrier')]
    for group,(size,trigger) in enumerate(strata,1):
        for j in range(1,11):
            criteria.append({'slot': f'PROSPECT-{(group-1)*10+j:02}','country': 'IN','geography': 'One reachable city; founder reach UNKNOWN, choose before recruiting',
                                 'company_name': 'UNRESEARCHED — no invented identity','contact': 'NONE COLLECTED',
                                 'size_type': size,'observable_trigger': trigger,'current_tool': 'Record actual tool; no assumed dissatisfaction',
                                 'buyer': 'Owner/principal with documented purchasing authority','source': 'Permissioned warm referral or approved public-business research',
                                 'contact_eligibility': 'Check current channel/jurisdiction law, published purpose and permission; no unsolicited WhatsApp',
                                 'exclusion': 'No permission/data rights, unresolved tenant safety, absent repeated job, satisfied incumbent meets need, incompatible contract',
                                 'stage': 'Selection specification only; no outreach'})
    table('first50_account_design.csv',criteria)
    channels=[('Warm introduction',1,'Founder-known budget owner; permission before interview'),('Association-approved research',2,'Organization-approved invitation, transparent research'),
              ('Local CRM integrator',3,'Buyer-owned scope, disclose referral economics and support'),('Developer network',4,'Do not infer consent or exclusive inventory rights'),
              ('Educational content',5,'Useful evidence task demo, no unverified ROI'),('BSP partner',6,'Conflict/usage incentive and shared responsibility review'),
              ('Events/reseller',7,'Cost, exclusivity and quality unknown'),('Cold outreach',8,'Only if law/channel purpose permits; no mass messaging')]
    table('GTM_channel_hypotheses.csv',[{'channel': n,'priority': p,'condition': c,'CAC': 'UNKNOWN; include founder time/travel/referral share',
          'speed_quality': 'UNTESTED','experiment': 'One permissioned channel at a time; log offers, deposits, activation and renewal'} for n,p,c in channels])
    write('pilot_agreement_outline.md','''# Proposed pilot terms — not a signed contract or legal advice

Seller/buyer legal entities, budget owner and jurisdiction must be completed by authorized people. No live start until tenant/correctness tests, exact source/channel rights, counsel-approved policy and provider test gates pass.

Scope:14 days after readiness, one brokerage, up to3 named staff,200 preassigned eligible leads and agreed usage cap. Price-test INR4,999 excluding separately determined tax and clearly quoted included/extra transport; cap before deposit, no hidden overage, no automatic renewal. Shadow/default no-send, human approval for each authorized action; current CRM retained. No guaranteed visits, booking, brokerage or statistical uplift. Provider/model limitations and data-quality exclusions listed.

Customer provides lawful data/source/contact permissions and unit authority; vendor minimizes PII, enforces scope and approved actions, records receipts and respects withdrawal. DPA, subprocessors, retention/transfer/location, support window and incident contacts require completed schedule. No training/sale of client data by default. No production credentials shared through chat.

Acceptance: import/eligibility reconciled; user task completion/evidence/errors measured; independently verified attendance separately from scheduled/delivered; actual support and direct cost logged. Holdout/observation consent and missing-data policy agreed in advance; treatment cannot deny contracted customer service. Failed safety/rights gate pauses all live actions immediately.

Cancellation/refund: propose full refund before activation if vendor fails readiness; post-start treatment of unused scope/transport documented and reviewed locally. No unlimited refund promise or liability allocation without counsel. Buyer can stop unsent actions, export authorized pilot state and request scoped deletion with truthful partial/hold receipts. Renewal is a separate explicit monthly offer and price decision; deposit/LOI/success toast is not recognized ARR.
''')
    copy=[('English warm','SAFE NOW','Could we observe how your team handled its most recent missed property visits? We are researching a supervised workflow and will include what your current tools do well.'),
          ('English referral','SAFE NOW','With your permission, may our mutual contact introduce us for a short workflow interview? We are seeking evidence of recent coordination problems, not promising conversion gains.'),
          ('English follow-up','NEEDS PROOF before offer','Based on the records you chose to share, here is a proposed14-day capped pilot at INR4,999. It starts only after safety, data-rights and provider checks; there is no outcome guarantee.'),
          ('Hinglish warm','SAFE NOW','Aapki team ne pichhli missed site visits ko kaise handle kiya? Permission ho toh hum process observe karna chahenge, aur current tools ki achhi cheezein bhi note karenge.'),
          ('Hinglish referral','SAFE NOW','Aapki permission se ek short workflow interview ke liye introduction ho sakta hai? Hum recent coordination problems samajh rahe hain; conversion guarantee nahin de rahe.'),
          ('Hinglish offer','NEEDS PROOF before offer','Aapke share kiye records ke basis par14-day capped pilot ka proposal INR4,999 hai. Safety, data permission aur provider checks ke baad hi start hoga; result guarantee nahin hai.')]
    write('sales_materials.md','# Proposed outreach copy — none sent\n\n'+'\n\n'.join(f'**{kind}; {tag}**\n{text}' for kind,tag,text in copy)+'''

Discovery agenda:5min current process;10min recent evidence;5min current-tool strengths/spend/authority;5min refusal/rights conditions; ask permission for separate pilot discussion, not a surprise sales pitch. A rejection is recorded without repeated messaging.

Demo15min:0–2 synthetic data and scope;2–5 authorized import/blocked rows;5–8 missed-visit queue, fact/permission review and no-send draft;8–11 synthetic receipt and attendance distinctions;11–13 eligible-cohort report with unknown cash;13–15 export/stop/price/support and questions. Current code failures disclosed; until gates pass use a labelled design/demo contract, not a live production capability claim.

ROI worksheet:observed coordinator baseline minutes minus treatment minutes × documented labor cost, plus independently verified incremental visits only if counterfactual supports it; value/visit only from actual buyer economics, not property price. Subtract subscription, actual channel/API usage, onboarding, overlap, support and training. Unknown inputs remain blank/UNKNOWN.14days reports activation/evidence;45/90/180day outcomes include verified booking/cancellation/cash and renewal; no causal claim from influenced leads.

Objections: “Our CRM does this” → benchmark configuration first; “No migration” → read-only shadow/portable export first; “Who approves?” → named human and final policy recheck; “How much support?” → bounded local window and actual hours; “Prove revenue” → cannot yet, test operational evidence; “Refund?” → agreed readiness/start scope and local contract before deposit. Route owner→coordinator/data admin→privacy/IT→finance; no procurement bypass.
''')
    pitches=[('buyer','SAFE NOW','We are studying how teams can verify missed-visit follow-up.'),('investor','SAFE NOW','A narrow companion hypothesis, not a proven worldwide CRM business.'),
             ('hero','SAFE NOW','Test follow-up with evidence.'),('technical','NEEDS PROOF','Versioned consent, action and outcome receipts across one approved workflow.'),
             ('owner','NEEDS PROOF','Review the next action and verify the visit outcome.'),('developer','NEEDS PROOF','Market only facts backed by your authorized current unit evidence.'),
             ('CP','NEEDS PROOF','Trace a referral claim through permissioned evidence.'),
             ('Sell.Do rebuttal','SAFE NOW','Keep working project operations; test only a documented exception.'),
             ('LeadSquared rebuttal','SAFE NOW','Compare with your configured routing and mobile workflow first.'),
             ('Zoho rebuttal','SAFE NOW','Try configuration and a coordinator before another subscription.'),
             ('FUB rebuttal','SAFE NOW','Preserve agent habits; demand measurable incremental value.'),
             ('Lofty rebuttal','SAFE NOW','Keep the lead platform unless a safe companion adds proven value.'),
             ('HighLevel rebuttal','SAFE NOW','Compare total usage and support cost for the same workflow.'),
             ('Excel rebuttal','SAFE NOW','Count effort and evidence errors before assuming software is better.'),
             ('global guarantee','REJECT','World-first AI guarantees10x property revenue.')]
    table('positioning_pack.csv',[{'audience': a,'claim_grade': g,'copy': c,'meaning': 'NEEDS PROOF is not safe as a current product claim'} for a,g,c in pitches])
    report(28,'28_global_go_to_market.md','''# One permissioned first-market experiment

**Nateeja:** first50 account slots are selection criteria, not invented companies/leads. India, one founder-reachable city, one CP brokerage workflow; founder access still UNKNOWN. No outreach sent. [50-account design](first50_account_design.csv), [channels](GTM_channel_hypotheses.csv), [sales materials](sales_materials.md), [pilot terms](pilot_agreement_outline.md), [15 graded pitches](positioning_pack.csv).

First channel hypothesis: permissioned warm owner introductions, then association-approved research and one integrator referral trial. Actual CAC, quality and decision cycle unmeasured. Track founder labor and refusals; no cold WhatsApp, scraping, spoofing or fabricated contacts. A lawful cold email option needs actual local/channel assessment, not a generic B2B exemption.

Weekly founder dashboard: decision-maker conversations, observed recent workflows, qualified written offers, actual paid deposits, activated cohorts, first independently verified value, teams repeating weekly, support hours, accepted renewal decision, actual cash received, CAC and contribution. A “conversation” is not SQL by itself; define budget/problem/authority/permission qualification. Visitors/downloads are secondary. Case studies require customer permission, baseline/denominator/evidence, missingness and explicit leading-vs-cash distinctions.

Brand/website should explain one scoped job, show labelled synthetic workflow and honest current readiness, pricing cap and export/stop. Search-intent content can document visit-follow-up evidence, not invented local dominance. No polished animation project before deposits and safety. Buyer/investor messaging differs; current audit defects are not a public guarantee of security.

Partner trial proposed: one authorized CRM implementer, three permissioned introductions, explicit fee only on paid activated/retained accounts, no exclusivity, customer owns source records and access; referral share/setup labor/support/tax in COGS before agreement. Percentage/contract not yet fixed. Never authorize reseller arbitrary sends or source use. Founder owns escalation, training and scope; stop if support destroys contribution. A partner management platform is not needed for one test.
''',['No actual prospect identities, outreach, pilot or payment','Founder distribution/CAC and commercial proof unknown'])


def stage29():
    slos=[('owner dashboard','successful authorized reads / valid requests','99.5%/30days; p95<=2s', 'UNKNOWN load baseline'),
          ('lead ingest','durably acknowledged valid events / valid events','99.9%/30days; p95ack<=1s','UNKNOWN PG/provider baseline'),
          ('matching','constraint-correct responses / eligible requests','Zero hard-constraint/tenant violations; p95<=3s','Current unsafe reproductions exist'),
          ('action queue','policy-eligible jobs executed/rejected with receipt / jobs','99% within60s absent provider outage; safety always gates','UNKNOWN live baseline'),
          ('suppression','denied send executions / applicable revocations','Zero calls after effective revoke; transactional race contract','Only selected opt-out case tested'),
          ('export/restore','reconciled successful rehearsals / rehearsals','Proposed RPO<=24h,RTO<=8h after funded rehearsal','Not measured; no contractual SLA')]
    table('slo_spec.csv',[{'surface': a,'SLI': b,'target': c,'current_evidence': d,'contract_status': 'PROPOSED INTERNAL TARGET, not advertised SLA',
                            'window': '30days unless safety invariant','alert': 'Burn-rate plus any security/suppression violation immediate; operator window must be staffed'} for a,b,c,d in slos])
    threats=[('API/worker object references','Cross-tenant IDOR','ISSUE001/002/008/009/010','Actual JWT+rows, every alias and parent relation'),
             ('provider callbacks','Forged/replayed foreign-account receipt','ISSUE019','Signature/body/account binding, monotonic state, replay key'),
             ('user-configured URL','SSRF/metadata/DNS redirect','ISSUE022','Actual call-site egress deny/private DNS/redirect tests'),
             ('attachments/export','Foreign signed URL, malicious MIME, PII retention','ISSUE023/029/032','Object authorization, size/type/scan failure, erasure receipt'),
             ('LLM retrieval/tool','Prompt injection/cross-tenant vector/cache','ISSUE024 plus Stage22','Scope at retrieval/tool gate; sources cannot grant rights'),
             ('calendar/unit hold','Concurrent double booking','ISSUE015','RealPG competing transactions, expiry/retry'),
             ('billing','Foreign entitlement/webhook/replay/cash confusion','ISSUE017/020/021','Contract-bound server catalog and ledger tests'),
             ('supply chain/secrets','Dependency DoS or suspected key fixture','ISSUE025/026','Owner credential triage, compatible update, no key validation')]
    table('threat_model.csv',[{'surface': a,'threat': b,'backlog': c,'proof_required': d,'status': 'Mixed reproduced/source hypothesis; consult per-issue label'} for a,b,c,d in threats])
    write('operations_runbooks_proposed.md','''# Isolated operational rehearsals — NOT RUN

Provider outage: set tenant no-send, expose degraded/last-success, stop ambiguous blind retries, reconcile provider key/status, bounded backoff+DLQ, customer-authorized human fallback only; resume after receipts/consent recheck. No channel switch without permission.

Queue poison/backlog: alert age/depth and tenant budget, pause affected key, retain minimal evidence, inspect redacted failure, bounded replay same idempotency key; a manual replay cannot skip current suppression/inventory policy. Verify one logical effect.

Tenant/security incident: disable affected actions/credentials/access, preserve restricted immutable evidence, identify affected tenant/time/object scope, revoke sessions as needed, owner/counsel assess notification obligations, communicate facts/unknowns; restore access only after scoped regression and review. Do not erase forensic records indiscriminately.

Database/backup restore: only disposable isolated PostgreSQL target, verify engine/version/schema/head, encrypted backup readability and restoration, reconcile row/financial/source counts and tenant access, rotate isolated credentials, measure actual data-loss window and recovery time; production restore needs separate authorization. Backup existence is not restore proof. No downgrade-safe assertion for irreversible baseline.

Cost spike: reserve per-tenant model/message budget, alert usage/rate discrepancy, halt unbounded new actions, reconcile billed request keys/FX/rate version and refunds, show partial unknown cost; require scoped admin cap change with audit. Current runtime governor alone is not proven durable multiworker enforcement.

Deployment rollback proposal: signed/reviewed build, baseline+migration/contract checks, no-send staging, synthetic tenant canary, error-budget/safety gate, reversible app rollback with schema compatibility; destructive DB migration needs tested rollback or restore plan. No deployment executed here.
''')
    report(29,'29_scalability_sre_and_finops.md','''# Operational readiness is not established by source or health200

**Nateeja:** keep the existing modular API/worker architecture, repair canonical paths and prove PostgreSQL/Redis/provider behavior before scale. Docker engine unavailable; local health/frontend build and SQLite tests do not establish production resilience. [SLO targets](slo_spec.csv), [threat model](threat_model.csv), [runbooks](operations_runbooks_proposed.md), [architecture](01_architecture_map.md), [test reality](06_test_reality.md).

Audited topology: Next web→FastAPI→SQLAlchemy/Alembic Postgres target; Redis/Celery queues and beat; vector/retrieval candidates; provider adapters and signed callbacks; object storage/billing integrations; CI/deploy manifests present. Presence is CODE_IMPLEMENTED/config evidence, not running encrypted backups, hostedRLS or production monitoring proof. 410 model tables and several route generations argue for canonicalization, not another service layer. No infrastructure mutation, secret inspection or production call performed.

Performance: targets in SLO file are internal proposed budgets, current load baseline UNKNOWN. Measure authenticated query plans/index/selectivity, pagination, tenant/date filters and bounded joins; dashboard fanout and vector retrieval can dominate. Cache tenant+permission+data versions; authority changes invalidate it. Bound worker concurrency, queue age, retries, batch size and per-tenant rate/cost; fairness/backpressure prevents one customer starving others. Autoscaling without provider/DB budgets can increase outage cost.

Reliability design: transactional outbox/inbox, at-least-once jobs with idempotent effects, monotonic provider receipts, lease/hold races on realPG, bounded jitter retries and DLQ. Provider acceptance is not delivery. Inventory/suppression fail closed even during Redis/provider degradation; ambiguous send timeout reconciles before retry. No measured99.9% or RPO/RTO promise; proposed24h/8h restore targets require funded isolated rehearsal.

Security/privacy: least-privilege tenant API/worker/storage/vector/cache access; session/refresh/CSRF/CORS review, URL egress at connection, signed account-bound webhooks, encryption/secrets/key rotation, supply-chain and license review, tamper-resistant restricted audit. Four key-shaped fixtures are suspected, not validated credentials; no key/provider validation. Classify identity/contact/consent as restricted, property licensed data contract-bound, money evidence finance-restricted; logs/prompts minimal/redacted, legal retention/hold/deletion explicit. No universal certification claims.

Quality baseline remains5failed/3876passed/44skipped/1collectionerror, then5targeted supplemental passes under disclosed fixture/dependency changes. Frontend130specs/typecheck/lint/build passed; lint warnings and backend Ruff23,225 findings remain. No full-green claim, PG race proof, accessibility/user task, restore, load or chaos success. Gate release on relevant exact regressions plus full suite in supported CI environment after scoped code fixes; do not rerun a28minute baseline without changes merely to look busy.

FinOps: per-account allocated infra/storage/worker, provider/model+retries, support and setup, rate/FX version, entitlement, reservation and billing-reconciliation; unknown cost cannot display zero. Proposed alerts at80% cap and deny new reservation at100%, with atomic multiworker test. Staffing1–2 engineers: security/correctness→durable workflow→PG/provider rehearsal→one paid cohort→capacity plan. NOT YET: service mesh, worldwide realtime sync, multi-region active-active, native global apps, unrestricted voice or unsupported enterprise SLA. Existing production/runbook filenames are not evidence their procedures have been run.
''',['Production/PG/Redis/load/restore/chaos not verified','SLOs and runbooks proposed, no advertised SLA'])


def stage30():
    weights=[20,15,15,15,10,10,10,5]
    dims=['reachable_buyer','pain','integration','win_vs_incumbent','repeatability','legal_go_live','WTP_margin','founder_capacity']
    candidates={'IN':[3,3,4,3,2,2,3,3], 'AE':[3,3,2,3,2,1,3,3], 'SG':[3,3,2,3,2,2,3,3],
                'US':[3,3,1,2,2,1,3,3], 'GB':[3,3,2,2,2,2,3,3]}
    score=[]
    for iso,ss in candidates.items():
        score.append(dict(country_iso=iso,**dict(zip(dims,ss,strict=True)),score=sum(w*s/5 for w,s in zip(weights,ss,strict=True)),
                          evidence='ASSUMPTION ONLY; neutral3 for unknown reach/pain/WTP/capacity; code-fit/rights burden judgment',
                          posture='First research country' if iso=='IN' else 'No expansion; conditional second-choice research'))
    table('country_launch_scorecard.csv',score)
    rng=random.Random(301107);wins=dict.fromkeys(candidates,0)
    for _ in range(1000):
        ww=[w*rng.uniform(.8,1.2) for w in weights]
        rr={iso:sum(w*max(1,min(5,s+rng.choice([-1,0,1])))/5 for w,s in zip(ww,ss,strict=True))/sum(ww)*100 for iso,ss in candidates.items()}
        wins[max(rr,key=rr.get)]+=1
    write('country_launch_sensitivity.json',json.dumps({'seed':301107,'iterations':1000,'wins':wins,
          'interpretation':'Hypothetical scoring stability, NOT market-success probability','unknown_countries':'Directory entries not individually scored; no evidence for worldwide rank'},indent=2))
    rows=[];monthly=[]
    for scenario,new_per_month,churn,price,support,collection in [('bear',.5,.08,3999,6,.8),('base',2,.04,4999,4,.95),('bull',5,.02,6999,2,.98)]:
        accounts=0.;cash=600000.; cumulative_receipts=0.;cumulative_net=0.;first_negative=None
        for month in range(1,37):
            # Capacity constraint: founder/operator has80productive direct-support hours monthly.
            room=max(0,80/support-accounts*(1-churn))
            added=min(new_per_month,room)
            prior=accounts;accounts=accounts*(1-churn)+added
            active_avg=(prior+accounts)/2
            recognized=active_avg*price
            receipts=recognized*collection  # explicit within-month collection assumption; uncollected ≠ recognized cash
            direct_nonlabor=active_avg*1200  # hypothetical per-account excludes support/setup
            direct_support=active_avg*support*300
            implementation=added*5*300
            acquisition=added*3000
            payroll=70000; legal=5000;other=10000
            net=receipts-direct_nonlabor-direct_support-implementation-acquisition-payroll-legal-other
            cash+=net;cumulative_receipts+=receipts;cumulative_net+=net
            if cash<0 and first_negative is None: first_negative=month
            m={'scenario': scenario,'month': month,'accounts_end': round(accounts,3),'new_subscribed': round(added,3),
                   'churn_rate_assumption': churn,'ARPA_INR_assumption': price,'recognized_revenue_INR': round(recognized,2),
                   'cash_in_INR': round(receipts,2),'uncollected_revenue_INR': round(recognized-receipts,2),'ARR_run_rate_INR': round(accounts*price*12,2),
                   'COGS_nonlabor_INR': round(direct_nonlabor,2),'support_COGS_INR': round(direct_support,2),'onboarding_INR': round(implementation,2),
                   'acquisition_INR': round(acquisition,2),'non_support_payroll_INR': payroll,'legal_INR': legal,'other_overhead_INR': other,
                   'gross_profit_before_onboarding_INR': round(recognized-direct_nonlabor-direct_support,2),
                   'net_cash_change_pre_tax_INR': round(net,2),'cash_balance_pre_tax_INR': round(cash,2),
                   'trials_and_activation': 'Expected new subscription input; upstream funnel acquisition_capacity_scenarios.csv; not observed trials',
                   'taxes': 'NOT ESTIMATED; net cash is pre-tax, not distributable cash','status': 'HYPOTHETICAL expected values; no actual financials'}
            monthly.append(m)
            if month in {12,24,36}:
                row=dict(m);row.update(cumulative_cash_in_INR=round(cumulative_receipts,2),cumulative_net_cash_change_INR=round(cumulative_net,2),
                                      starting_cash_INR_assumption=600000,first_negative_cash_month_scenario=first_negative or 'not yet',
                                      breakeven_month='NOT REACHED in this scenario' if net<0 else 'Positive monthly net cash at this observation; not sustained proof')
                rows.append(row)
    table('financial_scenarios_monthly.csv',monthly)
    table('financial_scenarios_12_24_36.csv',rows)
    report(30,'30_expansion_capital_and_scenarios.md','''# No global rollout before local renewal and margin

**Nateeja:** India is a provisional first research country, not validated launch. AE and SG are conditional comparison options; all other countries remain unranked/unknown rather than silently attractive. [Country scorecard](country_launch_scorecard.csv), [weight/score sensitivity](country_launch_sensitivity.json), [12/24/36month scenarios](financial_scenarios_12_24_36.csv), [monthly formulas](financial_scenarios_monthly.csv).

Weights exact: reachable paying buyer20, pain15, integration15, win15, repeatability10, legal10, WTP/margin10, founder capacity5. Unknown commercial inputs neutral3 ASSUMPTION. ±20% weights and ±1 score sensitivity over1000 seeded runs is not confidence in success. IN leads because INR/CP assets and permissioned CSV reduce assumed implementation friction. AE loses on local permits/count conflict/rights; SG clearer agencies but concentrated budget authority, no local access/WTP and different policy. A real paid accessible buyer elsewhere can overturn the choice. Current rollout readiness for every market RED.

Sequence: one buyer/job/city → repeat in adjacent city or same-market team segment → one proven additional connector → second country only after at least3actual renewals, >95%source/evidence completeness, >=60%activated teams repeating weekly for8weeks, positive direct contribution including support, zero unresolved stop-ship failures, signed local rights/policy and staffed support. All thresholds proposed, not measured. No simultaneous UAE/SG/US launch. Wider platform only after repeated paid outcomes.

Financial model is hypothetical: starting cashINR600000, non-support payroll70000/month, legal5000, other10000; no founder company accounts accessed. Bear/base/bull new subscribers .5/2/5 monthly before capacity, churn8/4/2%, ARPA3999/4999/6999, support6/4/2h/account at300/h, setup5h/new, nonlabor1200/account, CAC3000/new, collection80/95/98%.80supporth/month limits accounts; fractional expected accounts are arithmetic, not real customer counts. Demand assumptions are independent stress cases, not empirical funnel forecasts. Replace with the Stage16 funnel after measured conversions. No pilots/deposits actually occurred.

Recognized revenue uses average active accounts×ARPA, receipts=recognized×assumed collection; remainder uncollected, not cash. ARR=end accounts×monthly ARPA×12, a run-rate scenario not earned annual revenue. Direct gross profit subtracts nonlabor+support, then setup/acquisition/payroll/legal/overhead yield net cash change from receipts. Support staff labor not double-counted in payroll. No upfront annual billing, payment timing/working-capital detailed ledger, taxes, capex, bad-debt recovery or funding assumed; pre-tax cash is not a GAAP/IFRS forecast. Negative balances indicate financing/stop point, not ability to operate indefinitely. No claimed actual runway, LTV, breakeven or investor valuation.

Capital choice: bootstrap bounded paid discovery first; service+software can fund learning only if implementation labor is priced and reusable. Angel/VC narrative requires real retention, source rights, margin and repeatable acquisition; large property-market TAM slides do not justify it. 1–2engineers cannot promise enterprise rollout+global support+unrestricted feature development. Founder burn, opportunity cost and lost renewal months are real even when unpaid.

Failure modes: BSP or feed dependency, portal revocation, voice/retry cost, invalid attribution, user nonadoption, founder onboarding burden, privacy/tenant incident, competitor bundle, no payments and overexpansion. SCALE only after gates and capacity; MAINTAIN if renewal positive but acquisition uncertain; NARROW if one job pays; PIVOT if paid repeated alternative job appears; PAUSE if rights/security cannot be satisfied or no deposit/renewal after scoped experiments. Missing typography polish can wait; missing permissions, tenant isolation and actual cash cannot.
''',['Financials all hypothetical; actual company cash/tax/funnel unknown','No country legally/commercially launch-ready; no actual renewal'])


if __name__=='__main__':
    stage27()
    stage28()
    stage29()
    stage30()
