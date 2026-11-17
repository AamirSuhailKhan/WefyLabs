# Unit economics, metering and bounded usage

17November2026 update: the canonical model gateway now reserves finite request and declared-currency bounds atomically, issues one exact transport handoff and retains unknown charges.278combined PG and283related backend tests pass; these overlap. [MODEL_BUDGET_CONTRACT.md](MODEL_BUDGET_CONTRACT.md) defines microunits, binding, replay and unresolved reconciliation/caller/SDK limits. No vendor tariff, account cost or measured margin is verified. Earlier sections below are dated milestones; G09/G18 remainOPEN.

Assessment:10November2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. No real customer payment, provider charge, measured customer usage, WTP, renewal, margin or ROI has been verified. Source catalog values are configured offers, not evidence of sales or vendor tariffs.

## What is implemented and measured

The canonical billing domain owns plan versions, subscriptions, billing periods, grants, consumption, usage and cost ledgers. Server catalog resolution determines amounts; client-supplied amounts cannot establish a payable price. Subscription/period tests cover inactive/expired/future/paused states and require one current open billing window for metered usage. Passing tests do not prove gateway acceptance or actual funds received.

Migration0061 adds `EntitlementReservation` within that existing domain. Its organization/key/action reference and request fingerprint bind the operation. Requested quantity is a positive integer through2,147,483,647; unsubmitted lifetime is1through900seconds. New reservations require a finite integer ceiling, including when an ordinary soft/overage policy would otherwise allow additional consumption. An unlimited feature allowance alone cannot establish an unlimited external spending budget.

```mermaid
stateDiagram-v2
  [*] --> RESERVED
  RESERVED --> SUBMITTED: one durable claim
  RESERVED --> RELEASED: known unused
  RESERVED --> EXPIRED: no handoff before deadline
  SUBMITTED --> UNKNOWN: outcome uncertain
  SUBMITTED --> COMMITTED: known actual units
  UNKNOWN --> COMMITTED: reconciled actual units
```

Submitted/unknown capacity does not automatically expire or become unused. Claim replay cannot authorize another external handoff. Known actual settlement is nonnegative, cannot exceed the reserved bound and is written once to the original billing period, including after renewal. A changed quantity/fingerprint or a foreign reservation identifier is rejected. Direct legacy consumption includes held capacity and cannot consume an unsettled reservation's action reference separately.

Quota writes share a PostgreSQL transaction advisory lock per organization and require READ COMMITTED isolation. Database constraints reject invalid quantities, settlement and handoff states. Each budget operation owns commit/rollback and requires a dedicated budget session when integrated into an application workflow; it must not silently commit unrelated business mutations.

The combined suite passes175PostgreSQL tests in [reservation-primitive-complete-postgres.json](evidence/reservation-primitive-complete-postgres.json). The expanded reservation suite passes17 in [quota-reservations-final.json](evidence/quota-reservations-final.json), including independent-connection last-unit and one-handoff races, stale grant refresh, revoked grants, expiry, unknown outcomes, immutable settlement, original-window settlement and database constraints.29existing billing tests pass in [reservation-existing-billing-final.xml](evidence/reservation-existing-billing-final.xml). These suites overlap; their counts must not be added.

A fresh migration/empty round trip and populated downgrade refusal preserve all clone data/head in [quota-reservation-migration.json](evidence/quota-reservation-migration.json). A graceful owned-service restart preserves all414table fingerprints and a local-fsynced Redis probe in [service-restart.json](evidence/service-restart.json). This does not prove power-loss/offsite recovery or a complete broker/task recovery scenario.

## What is still open

The reservation primitive is not yet wired through every HTTP, AI, export and provider caller. No live provider or model is activated by this work. Recovery external phrasing remains unavailable pending spend/factual validation. Live customer transports default off. G09/G18 remain OPEN.

The catalog key `ai_messages_per_month` uses an AI_TOKEN_LIMIT type, while usage meters distinguish AI_REQUEST, AI_INPUT_TOKEN and AI_OUTPUT_TOKEN. The intended customer-facing unit and conversion have not been reconciled across every caller. A request, token, accepted message, delivered message and verified business outcome are different units. No1:1conversion or flat per-message cost is assumed.

Actual vendor tariffs, country/template/model/rate tiers, currency, taxes, FX, discounts, minimum commitments, free-tier remaining capacity and payment fees are UNKNOWN here. A reservation quantity is not a vendor cost unless an authoritative unit/currency/rate bound is supplied and validated. Unknown vendor outcomes/cost must remain held or explicitly unknown; zero usage cannot be inferred from an absent receipt.

## Economics model for later validation

Use a single declared reporting currency and dated conversion evidence. Preserve original amount/currency and distinguish configured estimates from reconciled charges.

| Quantity | Required evidence | Current state |
|---|---|---|
| Net collected subscription revenue | Captured/settled payment, refunds, tax/fees and billing period | UNKNOWN |
| Model cost | Actual provider/model/token usage and applicable tariff/account agreement | UNKNOWN |
| Messaging cost | Provider/account/channel/recipient/category, actual charge and currency | UNKNOWN |
| Infrastructure/storage cost | Owned deployment allocation and measured usage | UNKNOWN |
| Support/onboarding cost | Actual time, loaded cost and cohort allocation | UNKNOWN |
| Gross contribution | Net revenue minus measured variable costs in the same currency/period | UNKNOWN |
| Acquisition/payback/retention | Actual sales costs, paid cohorts, renewals and churn | UNKNOWN |

For a proposed scenario, calculate `variable_cost = model_cost + messaging_cost + infrastructure_allocation + payment_fees + support_cost`, then `contribution = net_revenue - variable_cost`. Contribution margin requires a positive, known revenue denominator. Unknown inputs produce an unknown measured result. Scenario assumptions must be labelled and varied explicitly; they are not observed profitability.

Before a controlled pilot, define finite tenant/model/channel/currency ceilings, request/output bounds, retries/fallback attempts, unknown-outcome handling, quota-exhausted UX, alerts and audited reconciliation ownership. Validate the actual provider contract and obtain the separate authorization required for external accounts, paid actions or customer contact. No external offer or outreach has been sent.


## First budgeted HTTP caller: aggregate export (16 November 2026)

`GET /api/v1/recovery/results.csv?start=YYYY-MM-DD&end=YYYY-MM-DD` now requires a UUID `Idempotency-Key` header after current owner/admin/manager authorization. A finite canonical `exports` allowance reserves one unit before generation. The unit is one persisted aggregate CSV artifact, bounded to100000characters; it is not proof the browser received or opened the file and is not a vendor/currency charge. An unlimited plan alone cannot authorize this path without a finite operational ceiling. PostgreSQL is required for its durable handoff budget; unsupported backends fail503.

The request binds tenant, actor, UTC cohort window, format version and unit. Generation failure before claim releases only unsubmitted capacity. One durable claim authorizes materialization into the existing tenant-scoped audit record. Audit evidence stores the aggregate bytes, hash, reservation binding and explicit unit. Settlement records one generated artifact in the original billing window. A lost artifact/settlement acknowledgement retains SUBMITTED/UNKNOWN capacity; an existing valid artifact can reconcile settlement and return the original bytes exactly, without regeneration or another unit. Current permission is still required for replay. Changed requests conflict409, exhausted/missing finite allowances return429, and missing/malformed keys or invalid windows return422. A new deliberate download request creates a new artifact/unit; retrying a failed unchanged request retains its original key.

Eight initial HTTP/PG acceptance cases failed before enforcement and pass afterward (export-budget-before.json;export-budget-after.json). They cover missing quota, consumption, exact snapshot replay, changed-window conflict, last-unit race, revoked role, pre-handoff failure and settlement uncertainty. Further same-key concurrency and validation cases are included in the combined verification. Finite synthetic demo allowance is3generated exports for24hours; it is explicitly labelled local test entitlement, not a paid plan or commercial offer. No external financial charge occurs.

This closes only the named recovery aggregate export path. Other exports, HTTP capacity, direct model/provider paths, currency/tariff bounds and all-path UX remainOPEN. G09/G18 are not green. The frontend reports export denial and preserves the retry key; it does not promise that waiting alone replenishes a plan allowance.


## Atomic operation budget manifest (16 November 2026)

Added reserve_bundle/claim_bundle/settle_bundle/release_bundle to the canonical EntitlementService, reusing existing reservation rows and organization lock. A request fingerprint also binds the complete sorted limit/quantity manifest; no limit may be omitted or changed. All holds and the single handoff claim are atomic. A missing/revoked/expired component prevents the whole operation. Known quantities settle once in the original window; unknown components remain held and cannot be released as unused. No new migration, paid call, tariff or external activation. Existing single-limit methods share private noncommitting helpers; public transaction ownership is preserved.

Eight initial acceptance cases recorded10errors because the bundle API did not exist (quota-bundle-unimplemented.json); these are missing-feature errors, not10old product defects. First8and expanded11PG cases pass (quota-bundle-first.json;quota-bundle-expanded.json), including independent-session last-capacity/one-handoff races, manifest binding, rollback of partial holds/settlements, unknown retention, foreign workspace, expired/revoked limits and invalid scalar inputs.29existing billing tests pass in quota-bundle-existing-billing.xml. These are targeted proofs; a complete current-source suite and actual model/provider caller integration remainOPEN.

Before changing model-cost storage, refreshed the consistent owned-local backup/restore drill at0061:414tables, every count/content fingerprint matches, clone transaction rollback preserves all tables. Dump2019355bytes;0.558seconds dump,9.873restore,16.396total (restore-drill.json). Clone v6_restore_55228c8509f44868a3ae5001fa7bb847 and ignored dump retained; old restore evidence preserved as restore-drill-before-model-cost.json. This is same-host logical recovery, not offsite/power-loss/full worker recovery.


## Unknown cost and financial evidence (16 November 2026)

Migration0062 makes missing AI usage, latency and cost nullable and adds explicit usage/cost provenance. Historical numbers are preserved and labelled LEGACY_UNVERIFIED; they are not repriced or promoted to measured charges. New observations default UNKNOWN. The canonical adapters no longer invent a model tariff or replace absent token usage with zero. Returned usage is provider-reported metadata; inconsistent component totals remain flagged. Gateway/account cost remains unknown; any supplied estimate is separately labelled. No live SDK/provider call or price verification occurred.

CostLedgerService validates bounded integer quantities and finite Decimal amounts, records UNKNOWN/ESTIMATED/DECLARED_UNVERIFIED, has no default messaging tariff or vendor inference, and flushes within the caller transaction. UnitEconomicsService preserves recorded native-currency components, exposes missing FX and credit-allocation gaps, and does not infer collected MRR/ARR, reconciled expenses, profit or margin. The explicit-currency admin API returns JSON null for unknown amounts and no-store; missing organizations return404. Agent usage, telemetry and evaluator paths tolerate unknowns without summing them to zero or passing an unknown cost threshold. Synthetic evaluator scores are explicitly labelled, not live model quality.

The original12cases recorded15failure entries plus1error including subtests (cost-evidence-before.json). The expanded17cases pass on owned PostgreSQL (cost-evidence-after.json), including real JWT/API, caller rollback and explicit SDK-response doubles. Provider SDK doubles prove parsing/configuration only, not vendor acceptance. Installed SDK versions differ from repository pins (OpenAI2.48.0 vs3.42.0; google-genai2.24.0 vs2.34.0; anthropic absent); exact locked-environment SDK verification remains open. No dependency upgrade was performed.

The isolated marked clone passes fresh/empty upgrade-downgrade-upgrade, legacy zero/NaN preservation with unverified provenance, new-null defaults and populated downgrade refusal with every table fingerprint/head preserved (cost-evidence-migration.json). A fresh pre-0062backup restores all414table counts/content hashes and clone rollback (restore-drill.json; earlier proof archived as restore-drill-before-cost-evidence.json). The owned local primary is now0062,413models/414tables;493legacy differences remain, defaults unexamined. Never downgrade populated cost evidence; fix forward or independently restore a verified backup. These changes do not wire paid model/provider budgets or verify account charges. G09/G18 and L0 remain OPEN/RED.

Current frozen related regression:269passed/0failed/0errors in116.72seconds, two workers, nine billing/gateway/agent/observability files (evidence/cost-evidence-existing.xml and invocation). This is a targeted subset, not the complete backend.

Combined V6 verification at this increment:242tests pass on PostgreSQL in124.348seconds (evidence/cost-evidence-combined-postgres.json). Targeted existing269pass is a separate overlapping subset. No full-suite or live-provider claim.
