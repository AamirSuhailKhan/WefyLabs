# Six founder questions — globally reconciled, evidence-bound

**Nateeja: NARROW.** Product usable/paid demand unverified; fix stop-ship truth/security and test one supervised job before broad selling.

## Q 1. Exact first customer and workflow

India-based owner of a 10–50-agent CP/mandate brokerage handling developer-project leads, one reachable city to be verified. Sell a capped supervised missed-visit follow-up companion with permissioned CSV, not full Sell.Do/LeadSquared/Zoho replacement. Existing lead/inventory/communication/calendar modules reduce assumed build friction; no evidence yet that this exact buyer has an unmet funded problem. INR 4999/14 day pilot and separate 4999/month renewal are hypotheses. Refuse launch until tenant and truth controls pass. Another reachable paid buyer with stronger rights/outcomes can overturn India.

## Q 2. Five competitor weaknesses with strongest available customer evidence

1. Lofty unfinished/buggy feature/support allegation, REPORT-01: one historical unverified-user report; address only through narrow tested acceptance and actual support receipts. Other users value the platform.
2. Lofty annual-exit frustration, REPORT-02: current contract not inspected; propose transparent cancellable scoped pilot/export, not a claim Lofty's current terms are universally unfair.
3. LeadSquared setup learning curve, REPORT-03: the same report values workflow flexibility. Test first-task/setup effort against configured LeadSquared with equal help, not against an unconfigured instance.
4. LeadSquared onboarding/service allegation, REPORT-04: one non-adjudicated account, not prevalence. Bound scope/time/support and measure real onboarding before claiming better service.
5. FUB add-on cost/support reports, REPORT-06/07: one-off and contradicted by positive support/training experiences; official pricing discloses add-ons. Compare actual full quote and total coordinator cost, not misleading base subscription alone.

Sources, exact dates/unknowns, context and positive counterevidence: [eight reports](complaints.csv), [hypotheses](complaint_register.csv). These are the strongest in a sparse sample, not five independently verified industry-wide deficits. No evidence supports saying Sell.Do/Zoho lack the selected workflow. No WefyLabs superiority measured.

## Q 3. Ten highest-impact actions using existing modules

|Priority|Action|Canonical target|Acceptance|
|---|---|---|---|
|1|ISSUE-001 — Scope legacy property comparison to authenticated tenant|`apps/api/app/modules/recommendation/service.py`|Real A/B rows and JWT: all-foreign and mixed-ID comparisons reveal zero foreign fields; own authorized comparison remains functional; deleted/private rows respect visibility.|
|2|ISSUE-002 — Enforce price-book and unit parent ownership on entry writes|`apps/api/app/modules/inventory/router.py`|A valid A token adding to B book or referencing B unit gets 403/404 and DB remains unchanged; own draft book accepts valid entry.|
|3|ISSUE-031 — Remove hardcoded certification and strict-RLS assertions|`apps/api/app/presentation/api/v1/compliance.py`|GET security-status cannot assert SOC 2/ISO certification or strict RLS without current auditable evidence; unavailable evidence is UNKNOWN; preserve authorized health information.|
|4|ISSUE-032 — Return honest erasure status and implement approved deletion scope|`apps/api/app/presentation/api/v1/compliance.py`|Forget request never reports completed anonymization while email and linked in-scope identifiers remain; scope, legal hold, downstream status and incomplete reasons are explicit; tenant boundaries tested.|
|5|ISSUE-003 — Keep no-match result empty after hard rejection|`apps/api/app/modules/recommendation/service.py`|All candidates exceed explicit hard constraints: zero returned items, reasons recorded; an eligible positive-control listing still returns.|
|6|ISSUE-004 — Reject unknown and stale FX instead of parity conversion|`apps/api/app/modules/property_recommendation/currency_converter.py`|Unknown source/target currency or expired/missing authoritative rate returns structured FX-unavailable, never 1: 1; dated supported conversion rounds deterministically.|
|7|ISSUE-005 — Fail closed when hard-filter FX conversion fails|`apps/api/app/modules/property_recommendation/hard_filter.py`|Injected FX failure for USD property and INR budget excludes property with explicit unavailable evidence; no raw magnitude fallback; supported same-currency case succeeds.|
|8|ISSUE-006 — Return true normalized currency and dated FX provenance|`apps/api/app/modules/recommendation/service.py`|INR listing result never labels original amount AED; normalized value references a dated approved rate; unavailable conversion stays null/error, not guessed.|
|9|ISSUE-007 — Remove unsupported confidence and label heuristic risk|`apps/api/app/modules/recommendation/service.py`|No fixed 95% recommendation confidence exposed as calibrated; no-show heuristic labeled heuristic and unvalidated probability hidden; API and UI agree on evidence semantics.|
|10|ISSUE-011 — Prove STOP suppression across queues and legacy sends|`apps/api/app/modules/communication/automation_policy.py`|Queue before STOP then execute every legacy/modular/task retry with fake providers: zero provider calls; status blocked; reply/takeover cancel pending execution atomically.|

Follow with receipt account/replay binding, execution-time inventory truth, durable spend limits and realPG bootstrap/race tests before live pilot. No rewrite is justified by code volume alone. Full top 30 and owner/assumed effort/dependencies: [issues](github_issues.md).

## Q 4. Five future innovations worth investigating

Inventory Evidence Passport (needs authorized reliable unit feed and willingness to pay for freshness); Follow-up Reliability Ledger (needs real receipts and repeated exception cost); Reversible Migration Studio (needs buyer export rights and measured import friction); Sales Process Experiment Engine (needs adequate cohorts, consent and independent outcome labels); Commission Dispute Evidence Vault (needs contractual source/commission rights and actual repeated dispute cost). Existing adjacent assets identified in111-row matrix. These are common/proposed concepts, not exclusive inventions. Before build: five observed jobs, configured-incumbent comparison, actual paid scope and sustainable direct cost; no generic AI feature moat.

## Q 5. Why would a rational incumbent user switch?

Only if repeated paid operational benefit exceeds migration/training/overlap/support/security risk and lost integrations, with permitted exports, field/row parity, reversible rollout, usable mobile flow and demonstrable vendor reliability. Today this case is NOT PROVEN. Start companion; if incumbent configuration/coordinator solves it at equal/lower safe total cost, advise staying. An unwilling buyer or unsupported feed defeats the pitch regardless of a demo.

## Q 6. My own money at risk

7 days: preserve baseline, obtain scoped P0 approval, fix tenant/trust first; observe five owners and recent records with permission, no product growth spend. 30 days: prove hard constraints/consent/receipts, narrow four screens, three capped written offers after gates, seek two real deposits. 90 days: one working supervised cohort with honest attendance/effort/missingness and actual support costs; no global rollout, CRM rewrite or automated voice. 365 days: continue only after at least three paid renewals, repeated team use, positive contribution and source/legal/support readiness; otherwise narrow to a paid job, pivot service or pause. Do not fundraise on property-market value or hypothetical ARR.
