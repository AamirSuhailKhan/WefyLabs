# Executed tests and remaining failures

Runner update17November2026: the broad backend-post-model-budget attempt is INCOMPLETE with no XML/exact final digest retained by its old runner; see [limitation record](evidence/backend-post-model-budget-incomplete.json). Host/session gaps prevent treating elapsed wall time as continuous runtime. The repaired runner saves source identity before launch, keeps per-worker checkpoints, stops only observed owned descendants and validates cleanup. Two subprocess lifecycle checks and a deliberately interrupted CLI probe pass their contracts; a normal CLI run completes7tests. Use a fresh label with `python scripts/launch/run_pytest.py --label UNIQUE_LABEL --workers 0`; default concurrency is1 and parent deadline2400seconds. These checks do not close the full-suite gate.

17November2026:278V6 tests pass on actual PostgreSQL in107.262seconds ([combined evidence](evidence/model-budget-combined-postgres.json));283related frozen backend tests pass/1existing live test skipped in97.41seconds ([XML](evidence/model-budget-existing-final.xml), [invocation](evidence/model-budget-existing-final-invocation.json)). Final36model boundary checks pass. Installed SDKs use in-process HTTP doubles; no provider/account traffic. Counts overlap. The earlier related231pass/2fail/1skip snapshot is retained; actual principal fixtures correct its two trace tests. A complete current backend and fresh production browser remain required; no full-green claim.

10 November 2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. Counts below are separate, overlapping suites; do not add them together. Evidence source hashes identify each tested increment.

| Scope | Actual result | Evidence | Limits |
|---|---|---|---|
| Previous full backend baseline |3744passed,132failed,6errors,44skipped,41warnings;1406.99seconds | [backend-current-full.xml](evidence/backend-current-full.xml), [failure index](evidence/backend-current-full-failures.json) | Historical comparison, superseded by the complete run below. |
| Previous complete backend at5d02626 |3807passed,75failed,0errors,44skipped,40warnings;1274.82seconds | [backend-v6-current.xml](evidence/backend-v6-current.xml), [failure index](evidence/backend-v6-current-failures.json), [invocation](evidence/backend-v6-current-invocation.json) | RED;57fewer failures and6setup errors cleared. Remaining failures need diagnosis; no skip/assertion weakening is authorized. |
| Latest complete backend snapshot |3885passed,2failed,0errors,44skipped,34warnings;1399.45seconds | [backend-post-provider.xml](evidence/backend-post-provider.xml), [failure index](evidence/backend-post-provider-failures.json), [invocation](evidence/backend-post-provider-invocation.json) | RED; the later30-test compatibility subset fixes the two failures but is not a complete rerun. |
| Final compatibility subset |30passed | [final-baseline-compatibility.xml](evidence/final-baseline-compatibility.xml) | Exact human review in quiet-window fixture; explicit Telegram outbound unavailability. |
| Current combined V6 regression suite |175passed,0failures/errors/skips;60.811seconds | [reservation-primitive-complete-postgres.json](evidence/reservation-primitive-complete-postgres.json) | Real local PostgreSQL; real JWT/HTTP where named; planner/time/provider doubles where specified; synthetic only. |
| Provider/SMTP/queue/receipt contracts |85passed,0failures/errors/skips | [provider-contract-current.xml](evidence/provider-contract-current.xml) | Frozen source; explicit mocked transports; no provider activation. |
| Conversation access boundary |5passed after4failing assertions | [before](evidence/conversation-scope-before.json), [after](evidence/conversation-scope-after.json) | Real PG/JWT/HTTP and direct service calls; own positive, deleted, revoked, unassigned and agent-assignment checks. Predates only unused-import cleanup. |
| Canonical matching compatibility |82passed | [matching-canonical-complete.xml](evidence/matching-canonical-complete.xml) | Real workspace/member/currency fixtures; frozen source and deterministic/mocked AI. |
| Calendar/OAuth/billing compatibility |61passed | [calendar-billing-contract-current.xml](evidence/calendar-billing-contract-current.xml) | Explicit mocked Google writes and Redis double; no live account/payment. |
| Local Python network guard |4passed after7assertion failures | [before](evidence/runtime-guard-before.json), [after](evidence/runtime-guard-after.json) | Resolver/TCP/UDP methods mocked; no network calls; OS-wide policy not claimed. |
| Legacy reviewed follow-up worker/hub |17passed | [legacy-followup-reviewed-current.xml](evidence/legacy-followup-reviewed-current.xml) | Real persisted review/workspace fixtures; queue acceptance, no live provider. |
| Canonical reviewed workflow |9passed | [workflow-reviewed-final.xml](evidence/workflow-reviewed-final.xml) | Exact review, current readiness, no template/body override; explicit provider double. |
| SQLite UUID identity integrity/security |16passed after3deterministic failures | [before](evidence/uuid-affinity-before.xml), [after](evidence/uuid-affinity-after.xml) | New SQLite DDL only; PostgreSQL native UUID unchanged; existing corrupted rows not repaired. |
| Booking compatibility |13passed | [booking-compatibility-current.xml](evidence/booking-compatibility-current.xml) | Scoped persisted keys, no foreign-parent enumeration; explicit offline calendar. |
| Revenue/provider compatibility |13passed | [revenue-matching-contract-current.xml](evidence/revenue-matching-contract-current.xml) | Explicit currencies/workspace fixtures; no provider activation. |
| Durable quota reservations |17passed | [quota-reservations-final.json](evidence/quota-reservations-final.json) | Real PG concurrency/window/expiry/current grant/constraints; no external calls. Primitive only; caller integration remainsOPEN. |
| Existing billing after reservation changes |29passed after1intermediate lazy-load failure | [reservation-existing-billing-final.xml](evidence/reservation-existing-billing-final.xml) | Frozen synthetic source; no live payments. |
| Quota migration |Fresh414tables; empty roundtrip; populated refusal preserves all clone tables/head | [quota-reservation-migration.json](evidence/quota-reservation-migration.json) | Separate marked clone retained; primary never downgraded;493legacy differences still open. |
| Existing qualification suites |71passed | [qualification-existing-current.xml](evidence/qualification-existing-current.xml) | Frozen source, synthetic SQLite; real organization/member fixtures; no live models. |
| Existing intake/import suites |55passed | [intake-import-current.xml](evidence/intake-import-current.xml) | Earlier import increment; frozen synthetic source. |
| Approval/template policy |24passed | [template-policy-current.json](evidence/template-policy-current.json) | Exact review, old-policy denial/cancellation, known429retry, ambiguous no-repeat and persisted scheduling policy; provider/planner/time doubles. |
| Billing subscription lifecycle |8passed after7baseline failures | [subscription-period-before.json](evidence/subscription-period-before.json), [after](evidence/subscription-period-after.json) | Actual PostgreSQL subscriptions/periods; no catalog overwrite, gateway or payment. |
| Quota consumption |4passed after5baseline assertions failed | [entitlement-boundaries-before.json](evidence/entitlement-boundaries-before.json), [after](evidence/entitlement-boundaries-after.json) | Separate PostgreSQL connections prove one last-unit winner; primitive only, not all provider/AI pipeline enforcement. |
| Existing billing/sales subset |56passed,1failed in intermediate snapshot | [billing-sales-current.xml](evidence/billing-sales-current.xml) | The failure caught shell encoding loss in a new multilingual draft. Source corrected; that pair then passed. The later full subset rerun passes57tests. |
| Current existing billing/sales subset |57passed | [billing-sales-final-current.xml](evidence/billing-sales-final-current.xml) | Frozen current source; corrected multilingual output and stricter lifecycle/period checks. |
| Existing multilingual/known-price pair |2passed | [message-encoding-current.xml](evidence/message-encoding-current.xml) | Deterministic text/encoding checks, not native-language quality proof. |
| Current frontend checks |Typecheck,130specs,lint and production build pass | [recovery-final-ui.json](evidence/recovery-final-ui.json) | Latest timeout/cleanup edits included; existing warnings are not a clean broad-lint claim. |
| Production browser workflow |25checks passed;179.99seconds | [recovery-browser.json](evidence/recovery-browser.json) | Real API/PG/Redis/Celery; synthetic consent/reply/JWT and simulated ACCEPTED transport. No real delivery or independent attendance. |
| Automated accessibility |6rendered states;0violations/incomplete findings;320/375px overflow probes pass | [recovery-accessibility.json](evidence/recovery-accessibility.json) | axe-core4.14.0; manual/assistive-device checks still open. |
| Graceful persistent service restart |413table counts/content fingerprints preserved; Redis local AOF fsync confirmed and probe survived | [service-restart.json](evidence/service-restart.json) | Same-host graceful container restart, one Redis key; no power-loss, offsite or full Celery recovery proof. |
| Logical restore and actual service recovery |413table counts/content fingerprints match; clone transaction rollback passes; missing synthetic containers recovered from verified dump | [restore drill](evidence/restore-drill.json), [actual recovery](evidence/local-service-recovery.json) | Same local Docker engine; Redis started empty; later unbacked synthetic writes not restored. No offsite/production proof. |

## Reproduction commands

```powershell
python scripts/launch/run_tests.py --pattern 'test_v6_*.py' --label recovery-complete-current-postgres --postgres
python scripts/launch/run_pytest.py --label backend-current-full-rerun --workers 2
python scripts/launch/run_web_checks.py --label recovery-final-ui typecheck test lint build
python scripts/launch/local_demo.py --mode launch --production
node scripts/launch/browser_recovery.mjs
node scripts/launch/browser_accessibility.mjs
python scripts/launch/local_demo.py --mode stop
```

The root regression runner rejects non-testing/non-owned database configuration, clears inherited provider credentials and denies external Python sockets. The backend/frontend runners freeze source and exclude private environment files. Pytest source snapshots require new application modules to be staged so new code cannot be silently omitted. Runtime credentials and complete local logs are ignored; never print or commit them.

Known remaining release failures include the 2full-backend failures in the latest frozen snapshot and required final rerun after targeted fixes,493schema differences with defaults unexamined, all-path quota reservation/release and AI/provider wiring, legacy send-path and privacy propagation coverage, unit/booking compensation races, load/latency, non-graceful/offsite durability and full Celery recovery, full accessibility, security/dependency review, operator packaging and external provider/legal/data-rights proofs. Passing focused tests does not close those gates.

Complete frozen backend-post-provider finished3885passed/2failed/0errors/44skipped. The two old expectations have passing targeted replacements; another full rerun is required after subsequent source changes.


## Inventory and source safety results (16 November 2026)

| Scope | Actual result | Evidence | Limits |
|---|---|---|---|
| Reservation original reproduction |8tests/7failures |[before](evidence/unit-reservation-before.json) |Real synthetic PostgreSQL; expiring Redis lease double |
| Combined V6 after reservation repair |191pass/0failures/errors/skips;228.131seconds |[combined](evidence/unit-reservation-complete-postgres.json) |Predates two added AI-policy cases and final SQLite-only transaction fix |
| Valid-state AI policy |2failures before;17PG cases pass afterward |[before](evidence/inventory-human-action-before.json), [after](evidence/inventory-human-action-after.json) |No AI/provider call; actor-policy regression |
| SQLite caller rollback |1failure before;37related cases pass afterward |[before](evidence/inventory-caller-rollback-before.xml), [after](evidence/inventory-transaction-final.xml) |Frozen source; includes separate-connection SQLite race and property/state-machine cases |
| Inventory/provider-setting compatibility |85pass/4warnings |[results](evidence/inventory-legacy-final.xml) |Predates final SQLite transaction change; no live providers |
| Property-intelligence compatibility |28pass |[results](evidence/unit-reservation-existing.xml) |Earlier overlapping scope; preserve actual parents/deals/replay fields |
| Frontend |typecheck/130specs/lint/build pass |[results](evidence/inventory-ui-final.json) |Read-only concurrent source inclusion; no inventory browser task test |
| Broad backend attempt |INCOMPLETE; exit3; console2951passed/2worker-failed/1skip; XML2955tests/3errors/1skip |[XML](evidence/backend-post-inventory.xml), [invocation](evidence/backend-post-inventory-invocation.json) |Crashed workers on webhook/workflow cases; xdist scheduler error;34923seconds includes interrupted host/session interval, not a benchmark |
| Source credential shapes |Current0findings/0unreadable;2scanner tests pass |[original](evidence/security-secret-scan.json), [current](evidence/security-secret-scan-current.json) |Tracked working text only; authenticity/history/ignored data unexamined |

The broad attempt does not supersede the latest completed3885pass/2fail/44skip full run. The affected worker-crash cases and a complete current-source suite require reruns. Counts above overlap and must not be summed.


The two crashed-worker cases pass in a current frozen single-worker rerun:2passed in14.89seconds ([worker-crash-cases-current.xml](evidence/worker-crash-cases-current.xml)). This repairs neither the historical runner result nor the missing full-suite coverage; a complete uninterrupted current-source run remains required.


16November2026 export increment:203PG tests pass in [source-complete evidence](evidence/export-budget-source-complete-postgres.json), including10export budget cases. Typecheck/130frontend specs/lint/production build pass in [export UI checks](evidence/export-budget-ui-final.json). [Production browser](evidence/recovery-browser.json) passes26checks in132.92seconds, including quota429/agent403; six [axe states](evidence/recovery-accessibility.json) have0violations/incomplete findings and320/375px fit probes. Dedicated finite export reservations and exact recorded-artifact replay cover only recovery/results.csv; model/provider/other callers and all-path G09/G18 remainOPEN. Broad current backend remainsINCOMPLETE; no L0green or external outcome claim. Owned demo processes stopped.


## Atomic operation budget manifest (16 November 2026)

Added reserve_bundle/claim_bundle/settle_bundle/release_bundle to the canonical EntitlementService, reusing existing reservation rows and organization lock. A request fingerprint also binds the complete sorted limit/quantity manifest; no limit may be omitted or changed. All holds and the single handoff claim are atomic. A missing/revoked/expired component prevents the whole operation. Known quantities settle once in the original window; unknown components remain held and cannot be released as unused. No new migration, paid call, tariff or external activation. Existing single-limit methods share private noncommitting helpers; public transaction ownership is preserved.

Eight initial acceptance cases recorded10errors because the bundle API did not exist (quota-bundle-unimplemented.json); these are missing-feature errors, not10old product defects. First8and expanded11PG cases pass (quota-bundle-first.json;quota-bundle-expanded.json), including independent-session last-capacity/one-handoff races, manifest binding, rollback of partial holds/settlements, unknown retention, foreign workspace, expired/revoked limits and invalid scalar inputs.29existing billing tests pass in quota-bundle-existing-billing.xml. These are targeted proofs; a complete current-source suite and actual model/provider caller integration remainOPEN.

Before changing model-cost storage, refreshed the consistent owned-local backup/restore drill at0061:414tables, every count/content fingerprint matches, clone transaction rollback preserves all tables. Dump2019355bytes;0.558seconds dump,9.873restore,16.396total (restore-drill.json). Clone v6_restore_55228c8509f44868a3ae5001fa7bb847 and ignored dump retained; old restore evidence preserved as restore-drill-before-model-cost.json. This is same-host logical recovery, not offsite/power-loss/full worker recovery.


## Operator and scaling evidence truth (16 November 2026)

Real allowlisted-operator JWT/API tests reproduced6failures across7cases: registered users were converted to invented MRR/ARR, fixed provider/worker health and AI spend were presented as measured, a fictitious incident was returned, and no-op maintenance/impersonation claimed success. An added cache case reproduced7failures across8cases (operator-cache-before.json): zero observations implied100%hits and fixed1.2ms latency. Operator reads now return measured ONBOARDED/lead counts with source definitions; only the current database aggregate query is markedREACHABLE/timed. Other dependency health, financial/quality/account usage metrics remainUNKNOWN. Raw AI metadata aggregates are explicitly separate from unverified provider/account totals. Empty cache ratios and unmeasured latency areNULL and counters are labelledPROCESS_LOCAL.

Further3scaling regressions exposed public invented1million-broker capacity/CDN/P99 guarantees and a single query reported as1000successful concurrent requests (scaling-truth-before.json). The scaling router now requires the actual operator allowlist; unmeasured capacity/CDN/pool/latency guarantees areUNKNOWN. The fake load endpoint and no-op maintenance/impersonation return501; unavailable incident feed503. No identity/session/services or actual benchmark are falsely reported. Existing admin frontend was already unavailable and remains so; actual operational controls are stillNOT_IMPLEMENTED, not fixed by a denial response.

All11PG operator/scaling cases pass in operator-scaling-truth-after.json.56existing scaling/operator/security/observability tests pass in operator-scaling-existing.xml. The old test asserting fabricated1000-request performance was replaced with actual authorization, unknown metadata and unavailable-operation assertions; no cases were skipped. This is not a load benchmark or full platform readiness proof.


16November2026 cost evidence:0062 applied locally after marked-clone fresh/empty/legacy-data/populated-guard checks and a new414table matching backup restore.17cost/usage/financial evidence tests pass (evidence/cost-evidence-after.json); original12cases had15failure entries plus1error. Missing amounts/usage remain null, declared estimates stay unverified, no fixed FX/tariffs or measured profit inferred, caller rollback preserved. Existing493schema differences/default review, exact locked SDK versions, all-path model/provider budgets, actual account charges and a full current backend run remainOPEN. Details:UNIT_ECONOMICS_AND_LIMITS.md;WORKLOG.md. L0RED/L1BLOCKED/L2EXTERNAL_BLOCKED.

Current frozen related regression:269passed/0failed/0errors in116.72seconds, two workers, nine billing/gateway/agent/observability files (evidence/cost-evidence-existing.xml and invocation). This is a targeted subset, not the complete backend.

Combined V6 verification at this increment:242tests pass on PostgreSQL in124.348seconds (evidence/cost-evidence-combined-postgres.json). Targeted existing269pass is a separate overlapping subset. No full-suite or live-provider claim.


## One model attempt and exact model selection (16 November 2026)

Eight new adapter-double cases reproduced16failure entries (including subtests) in model-attempt-before.json. The router now makes one bounded primary attempt despite legacy retry configuration, preserves UNKNOWN after timeout/connection failure, and never starts an automatic second paid provider. An empty response is unsuccessful while retaining returned usage and RESPONSE_RECEIVED evidence. Only a known NOT_SUBMITTED failure or locally open circuit may return explicitly labelled deterministic rules. Output bounds1..2048, input JSON65,536UTF-8bytes,128messages/64tools and finite temperature0..2 are validated before adapter invocation. These bounds are local controls, not verified vendor cost ceilings.

Google adapter preserves the exact configured model instead of silently mapping older identifiers to guessed newer models. Availability is not inferred. Default configured retries are0; older nonzero settings cannot multiply attempts.8new checks pass (model-attempt-after.json);100existing related tests pass/1live test skipped (model-attempt-existing.xml). Old assertions demanding two timed-out calls plus a paid fallback, silent model substitution and silent output clamping were replaced with uncertainty/no-second-attempt/exact-model/zero-call rejection assertions. No new skips or live calls. The tests are explicit adapter/SDK doubles, not provider acceptance.

Transport-level SDK hidden retries, direct HTTP generation/embedding paths, availability probes and durable model/currency allowance binding still need enforcement. No paid model activation, actual charge or all-path G09/G18 completion is claimed. Next wire the existing atomic budgets to one scoped capability at the actual transport boundary. A separate source review also found invented BI revenue/CAC/ROI in tableau_bi_service.py; it remains an open truth defect, not validated financial evidence.


## Recorded BI truth and workspace scope (17 November 2026)

Replaced invented lead-budget commissions, fixed CAC/ROI and unsupported causal analysis with current scoped CRM status counts. Revenue, deal value, acquisition cost, ROI and cohort conversion remain null without their required evidence. Qualified status share explicitly describes the current rows, not a conversion cohort. The legacy natural-language endpoint reports NOT_GENERATED and returns only permissioned recorded counts; no provider call or forecast is implied.

Both endpoints require the current selected organization, active membership and authorized role; agents see assigned contacts only. Deleted contacts and another personal namespace are excluded. Responses are noncacheable. The frontend clears prior summary/snapshot when workspace selection changes, uses actual counts, and shows unavailable on denial. Ten real PostgreSQL/JWT cases pass; the initial seven cases recorded twelve failure entries. Twelve related backend cases pass. Frontend typecheck,130specs,lint and production build pass; typecheck/specs/lint also pass after the shared-header repairs, followed by a fresh actual production demo build.

The first rendered BI check exposed body-text contrast, three shared-header accessible-name mismatches and320px overflow. Fixed the actual text colours, names and wrapping/touch controls. Retained that failure and later harness-only screenshot/ambiguous-alert failures. Final real-browser rehearsal passes21checks, including actual foreign-workspace403 clearing stale data, assigned-agent scope, two axe states with zero violations/incomplete findings, and320/375/768/1024px fit. Inspected desktop/mobile screenshots. Evidence:bi-truth-final.json;bi-truth-existing.xml;bi-truth-ui.json;bi-accessibility-ui.json;bi-browser.json and bi-browser/*.png. Each proof records its own source identity; the later harness hash is recorded separately. This is scoped synthetic local evidence, not verified financial performance or full accessibility conformance. Cross-tab selection, broader analytics, manual assistive-technology testing and financial reconciliation remain open.


17November2026 final shared-header recovery verification:26real production-browser checks pass in154.03seconds, followed by six rendered axe states with zero violations/incomplete findings and320/375px fit. Source digest250baf1516ff534b799f482d563bc08213ec85c6b28d4655eb433995003ecc6d is shared with the final BI browser run. Prior model-budget and pre-header recovery proofs/CSV/screenshots are retained under dated-purpose archive names. Owned demo processes stopped and its temporary source removed; database evidence retained. Broad backend remainsINCOMPLETE, no external delivery or independent attendance is established.


## Scoped persisted action authorization (17 November 2026)

Eight real PostgreSQL cases reproduced sixteen failure entries and one database error: a global idempotency key could return another tenant's approval; changed content/policy/lifetime reused an approval; absent current-membership checks allowed revoked actors; autogenerated keys exceeded the real column; stale cached connections both consumed one approval; foreign and missing IDs produced distinct errors. Scoped keys now hash organization/actor/external key, PostgreSQL issuance is serialized, exact bindings and finite lifetimes are checked, canonical finite bounded JSON replaces implicit coercion, and current role/actor checks plus row locks/populate_existing protect consumption. No migration or historical hash rewriting occurred.

First8/expanded15PG checks pass. Three more caller regressions reproduced the body-supplied HTTP actor impersonation, proposal-boolean bypass and approval consumption before a known policy denial. The HTTP execute route now uses the authenticated broker, and the executor independently requires approval for its known state-changing action types, checks policy under the approval lock, then consumes before dispatch. All18caller-inclusive checks pass. The final19th case rejects READ/SUGGEST execution grants and unbounded historical lifetimes. Issuance/consumption preserve caller-owned transactions; a rollback test verifies no implicit commit. This is not proof of durable pre-transport claims or reconciliation in every generic caller.

The complete current V6 audit selection passes307tests on PostgreSQL in152.870seconds (action-authorization-combined-postgres.json). It includes earlier model-budget, BI, inventory and recovery tests; counts overlap prior subsets and are not additive. The initial existing sales test selection had23pass/6fail because fixtures lacked actual memberships and attempted negative-TTL issuance. Corrected fixtures persist real organizations/current members, expire a valid approval using stored elapsed timestamps, pass the actual actor, and expect a generic anti-enumeration error. That29-test selection then passes. No tests were skipped or authorization weakened. Final frozen related compatibility verification is separate.

See ACTION_AUTHORIZATION_CONTRACT.md for the exact contract and remaining limits. Wider generic resource ownership/assignment, issuance UI provenance, caller durable handoff/unknown-outcome recovery, legacy fake draft/intent execution outcomes and the full current backend remain open. All external action flags remain off; no account/provider/customer action occurred. L0RED/L1BLOCKED/L2EXTERNAL_BLOCKED.


Final authorization compatibility snapshot:103tests pass/0failures/0errors/0skips across the four frozen sales-agent/tools/tenant-matrix/phase2 files in143.58seconds. Its source digest matches the307-test PG selection:7ef629097fd9d151753fe8e6fff27b71f572e7313a75d04899c3974fb1f1c9df. Owned process cleanup and source removal are verified. Evidence:action-authorization-existing-final.xml and invocation. These are overlapping selected tests, not the full backend.


## Brochure missing-fact and source-observation boundary (17 November 2026)

Nine actual PostgreSQL/JWT cases reproduced11failure entries/2errors: fabricated unit/price/area/city/confidence, unrelated document minima assigned to unit types, mixed-currency numeric ranges, malformed input accepted or crashing, deleted duplicates and injection content promoted into candidates. Replaced synthesis with bounded unverified source observations, current selected-workspace duplicate/developer checks, null financial/area/availability/confidence fields, exact raw regex spans and no persistence. Known bedroom/studio mentions remain review candidates; no random price or75percent carpet calculation is supplied. Shared extractor adds optional exact-match offsets and preserves distinct decimal mentions without changing legacy numeric persistence.

First9checks pass. Expanded14had1test failure comparing per-request trace IDs/timestamps; comparison now preserves all public existence semantics and excludes only those metadata fields. Final14PG/JWT checks pass (brochure-truth-final.json); source/header bounds, exact large/decimal text, studio, mixed units/currencies, developer unavailable semantics, injection quarantine and no inventory/model/allowance writes are covered. Scoped F lint passes. No extraction accuracy, verified source rights or commercial facts are inferred.

The old synchronous PDF/fallback branch is explicitly unavailable501 until isolated parser resource limits and actual acceptance are implemented. Supply bounded extracted text for this review boundary. Byte/signature checks are not actual PDF parsing proof. Actual bounded PDF parser and review/save UI remain OPEN. See BROCHURE_CANDIDATE_CONTRACT.md. No external provider/account was used; all launch gates remain unchanged. Host/session time jumped during this work; gaps are not uninterrupted work or performance evidence.


18November2026 local-date checkpoint: brochure compatibility23tests pass in43.43seconds; combined current V6 PostgreSQL321tests pass in108.957seconds. Both proofs share source digest697be253f663a6887cc8d9cadb9e265acb557f9d214fbb9bc0a268a3f6ac2a11; artifacts retain their actual17NovemberUTC timestamps. No new skips. Counts overlap earlier subsets and are not additive. Compatibility source/process cleanup verified; no full-backend or PDF acceptance claim.


## Finite explicit money values (18 November 2026 local checkpoint)

Nine initial unit cases reproduced45failure entries/9errors: non-finite amounts and operands, booleans as minor units, invalid currency labels, unbounded precision, guessed minor-unit exponent2, ambient constructor rounding and mutable hashed fields. The two existing value objects now share finite bounded Decimal validation, explicit0..12precision and a private512digit context. Billing Money is immutable; configured minor-unit operations reject missing exponents. No new currency mappings were guessed. Exact copies inherit their currency/precision, while explicit different currency is denied and explicit valid precision applies to the new copy. New billing amounts/minor units require explicit currency rather than implicit INR.

First9pass. Expanded12reproduced ignored copy arguments; a later explicit-None regression was corrected with an omitted-argument sentinel. A13th case reproduced implicit currency. Final13pass, covering quantity/duration booleans, ambient context, division/proration and resource bounds as well. Retained each failed snapshot. First frozen related selection86pass/1fail on the historical float-rejection message; restored the actionable original message without changing the assertion. Final87related tests pass in78.07seconds. Combined current V6 PostgreSQL334tests pass in118.637seconds; source digest88183ad9256beea226945d972f5c81ac16e2012fd1f87ac272101e7753b86968 matches the final related run. Scoped F lint passes. Counts overlap prior selections and are not additive; no new skips or provider calls.

See MONEY_VALUE_CONTRACT.md. The global display default and fixed0.01current/historical FX conversion remain source-observed follow-up work; this does not establish all currency precision, caller/persistence policy, scalar equality/hash semantics or financial-account reconciliation. Public SIX current reference metadata was retrieved for the next increment, with source/publication/hash retained separately; it is not wired into this repair yet. Actual FX/account/payment outcomes remain UNKNOWN. Complete backend remainsINCOMPLETE; L0RED/L1BLOCKED/L2EXTERNAL_BLOCKED.
