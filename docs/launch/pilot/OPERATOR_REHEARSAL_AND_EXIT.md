# Operator rehearsal, live prerequisites and exit

23 November2026. Local/synthetic rehearsal guide. No real-customer pilot is active. Assign accountable owners and satisfy [release gates](../QUALITY_GATES.md), [commercial/data schedule](PILOT_SCOPE_AND_AGREEMENT_DRAFT.md), selected-market permissions and separate external authorization before live use. The local demo is not hosted availability or an SLA.

## Prepare the local rehearsal

Use the recorded branch/source digest and the owned-service procedures in [full-stack demo](../FULL_STACK_DEMO.md). Start only the labelled workspace PostgreSQL/Redis and verified owned demo API/web/worker processes. Do not replace containers/volumes, clear queues or kill unrelated user processes. Private runtime values stay in the ignored local runtime files; do not copy them into tickets or commands. Use actual synthetic JWT/workspace fixtures and the default-off external configuration. Confirm a known unavailable/denied transport before the journey.

The four screens are Recovery queue, lead/action review, visits/evidence and results/trust. Use clearly named synthetic contacts, inventory and observations. State simulation out loud at the start of every demo. Do not represent a source-checked price/currency label as a verified/live quote, a heuristic as a calibrated probability, buyer self-report as independent attendance, or local erasure as complete deletion.

## Perform and reconcile

| Step | Operator action | Record / stop condition |
|---|---|---|
| Workspace | Select the actual workspace and current owner/admin/manager/agent role | Foreign/deleted/revoked resources fail; role changes require current checks, not cached trust |
| Import | Attest authority for the synthetic source; preview the whole bounded batch; reconcile all rows and commit with one stable request key | At most250rows/request and2MiB; correct invalid batches before commit. Keep original source/receipt, no implicit marketing permission |
| Facts/review | Inspect original facts, property/currency provenance and eligibility; review exact recipient/body/resource/time/policy | Unknown facts remain unknown. Changed/stale/revoked or mismatched approval is denied. Stop if current inventory/source rights are missing |
| Queue/handoff | Queue one authorized synthetic action and inspect the actual worker/outbox/policy/receipt lineage | STOP after review still suppresses. Unknown handoff remains UNKNOWN; do not blindly requeue with a fresh key. Local acceptance is simulation |
| Appointment | Use the reviewed canonical calendar workflow with explicit future aware time, resource and duration | Inspect persisted ID and SIMULATED/provider state. Legacy workforce booking is unavailable. Buyer confirmation remains NOT_RECORDED until a separate actual response |
| Visit evidence | Issue a purpose-bound synthetic response link; record a response/correction using the intended identity/evidence scope | Forwarded/expired/reused/rescheduled links fail as specified. Preserve corrections/disputes; agent report is not independent attendance |
| Results/export | Select the actual inclusive UTC cohort dates; explain total/eligible/simulated/unknown denominators; request one permitted aggregate artifact with a stable export key | Agent export403; foreign resource404; missing/exhausted finite allowance429. Exact retry returns the recorded artifact; a new key may consume another export unit |
| Close | Compare persisted rows/outbox/quota/receipts with expected effects; retain redacted proof and exact source/input hashes | Zero unresolved unauthorized effects. A failed UI action, accepted queue or blank dashboard cannot close reconciliation |

For import reconciliation, use the authorized read-only reversal preview to compare recorded contact hashes and the explicitly scoped linked-record counts. A matching contact or zero related counts never authorizes reversal: deleted/missing rows, preexisting identity changes, unlinked notices, external/in-flight work and compensation remain unresolved. See [observation scope](../IMPORT_RELATED_RECORD_OBSERVATIONS_CONTRACT.md). New CSV policyv2 creates no contact-SLA task; preserve earlier receipts and work for review.

Run the neutral five-task comparison only under its [protocol](NEUTRAL_TASK_BENCHMARK.md). Record actual time/click/error/support/cost observations; generator controls are not performance results. Keep every failed/unknown attempt. Separate practice, local simulation and any separately authorized real-provider exercise.

## Failure handling

Use [incident and support runbook](../INCIDENT_AND_SUPPORT_RUNBOOK.md) for containment, exact identifiers, accountable investigation and resume conditions. Do not release submitted/unknown budgets, replay ambiguous messages, delete evidence, overwrite a commercial reservation or claim that a process restart repaired data. Expired-unit cleanup currently requires a bounded scoped manager request; no automatic expiry worker/commercial compensation/review UI is claimed. Generic maintenance/impersonation/incident placeholders do not establish real containment.

If a rehearsal exposes a P0, stop the affected capability, preserve evidence and reproduce it locally before reactivation. For privacy/STOP, suppress through current policy and record linked-record/provider/backup gaps; the accountable owner must assess the actual request and applicable obligations. External reporting/contact/credential rotation/deployment/payment needs the relevant authorization and actual owner process.

## Before a live pilot

Record an actual current full backend and fresh approved browser/worker rehearsal, shipping runtime/locked SDK acceptance, schema/default decisions, all enabled-path authorization/budgets, import reversal/linked erasure, manual accessibility and realistic load/recovery. Verify operator ownership, backup/restore/on-call, alerts, source/contact/portal/provider/merchant rights, selected-market review and bounded actual prices/caps. These remain open; no blank checklist is approval. Use the proposed commercial schedule only after accountable review.

## Exit or renewal

Freeze further pilot work at the agreed end/termination event. Reconcile known and unknown submitted work, budgets/charges, appointments/evidence, subscriptions and exports against actual records. Customer chooses renew/revise/stop explicitly; no code/document infers a renewal. Export/return only the authorized scope, record retention/holds and perform implemented deletion with honest unresolved linked-provider/backup status. Financial refunds/adjustments follow the actual approved ledger/process and require their separate authorization.

The exit receipt should identify firm/workspace, period, operator, source snapshot, permitted records/artifacts, unresolved attempts/charges, data-return evidence, deletion status/limits and accountable next owner. No real exit receipt exists yet. Finish a local rehearsal with `python scripts/launch/local_demo.py --mode stop` and verify owned demo processes stopped; this does not stop the persistent DB/Redis or unrelated applications.
