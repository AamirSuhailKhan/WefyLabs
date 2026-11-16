# Incident and support runbook

10 November 2026. Local engineering procedure; production execution is not authorized or verified. Owner, on-call rotation, support hours and escalation contacts are UNASSIGNED and block a live pilot. Use the approved release's exact SHA, source/artifact hashes, tenant IDs and UTC event times. Keep customer contact data and credentials out of tickets and diagnostic output.

## Containment and evidence

1. For suspected unauthorized disclosure/send, quota overrun, wrong inventory mutation or compromised credentials, stop new affected work first. In an approved environment, set `LIVE_EXTERNAL_ACTIONS_ENABLED=false`, disable affected channel flags and `FOLLOWUP_HUB_DISPATCH_ENABLED`, then restart/reload every API and worker that reads configuration. Verify actual denial at each transport boundary. The autonomous-loop kill switch alone does not prove that direct transports have stopped. The exact production process manager and rollout procedure must be supplied by its owner.
2. Pause affected queue consumers using the approved process manager. Preserve records and original provider identifiers. Do not delete queues, reset usage, release SUBMITTED/UNKNOWN reservations or replay ambiguous sends. Already handed-off work cannot be recalled by a local flag.
3. Assign an incident commander and technical investigator before resuming. Record incident ID, discovery time, scope, last known good release, affected tenant/resource IDs, current flags and evidence pointers. Retain restricted originals under the approved retention/access policy; share redacted summaries.
4. Determine whether the issue is authentication/authorization, application state, database/schema, worker/queue, provider or infrastructure. Correlate request, approval, outbox, queue and provider IDs. An HTTP200/ACCEPTED is not delivery. A missing receipt is not proof of no send or zero cost.

For this workstation only, `python scripts/launch/local_demo.py --mode stop` stops verified owned demo processes. It does not stop unrelated processes or constitute production containment. Do not remove Docker volumes or runtime files as a diagnostic step.

## Scenario response

| Scenario | Immediate investigation and recovery | Resume condition |
|---|---|---|
| Cross-tenant access or wrong recipient | Contain affected reads/exports/sends; preserve resource lineage/current member and approval evidence; assess scope with authorized privacy owner | Negative regression and owner-reviewed affected-data assessment |
| Suspected credential exposure | Stop dependent work; account owner revokes/rotates in its secret manager/provider; inspect access and refresh all processes | New credentials tested only within explicit authorization; no values in evidence |
| Provider outage or ambiguous timeout | Keep UNKNOWN; reconcile exact attempt with authorized provider account; distinguish accepted, delivered, rejected and unknown | Known outcome and explicit retry policy; no blind replay |
| Queue/worker crash | Inspect durable outbox/queue state, lease and idempotency binding; retain submitted/unknown handoffs | Scoped restart drill proves no duplicate attempt and current policy/consent revalidation |
| Inventory corruption/double reservation | Freeze affected unit/project writes; preserve status history, linked deal/listing and counters; determine correct business state with authorized operator | Forward correction with audit and concurrency regression; no invented buyer/deal |
| Billing dispute or budget hold | Preserve reservation, original window, consumption and charge evidence; uncertain spend remains held | Authorized reconciliation; refund/adjustment only under actual policy and separate financial authorization |
| Migration failure | Stop writes dependent on changed schema; record Alembic head and error metadata; compare against verified backup | Forward repair or clone-tested approved restore; populated downgrade guards respected |
| Data subject/STOP request | Suppress further contact promptly through authorized current policy; record identity/scope and linked processors/backups | Verified response by accountable privacy owner; do not promise complete erasure from local forget alone |
| Import error | Stop related follow-ups; preserve import receipt/source permission and affected IDs | Audited correction or validated reversal; import reversal remains incomplete |
| Backup/recovery incident | Restore into a separately named owned clone; compare count/content fingerprints and application invariants | Owner accepts RPO/data loss and proves worker/provider reconciliation before cutover |

## Verification and communication

Reproduce on synthetic local data and add a regression that fails before the fix. Record exact source identity, test doubles and remaining limits. Run focused tests, appropriate integration/worker checks and the required full suite; inspect actual failure counts. Keep the affected capability disabled while any P0 remains. Rollout, customer/provider contact and external reporting require the relevant owner and explicit authorization; this repository creates no messages or promised response deadlines.

After an incident, document impact and uncertainty separately, time to containment/recovery, root cause, contributing conditions, reconciliation results, data-loss decision, regression evidence and assigned corrective actions. Update [tasks](TASKS.csv), [blockers](BLOCKERS.md), [gates](QUALITY_GATES.md) and the release verdict. Do not close an incident solely because a process restarted or a dashboard looks healthy.

## Current operational gaps

Only owned-local graceful PG/Redis restart and same-host logical restore are verified. Full worker recovery, power-loss/offsite restore, monitoring alert delivery, production process control, restore RPO/RTO, incident owners, support SLA and external reporting obligations remain unverified. See [migration and rollback](MIGRATION_AND_ROLLBACK.md), [security review](SECURITY_REVIEW.md) and [release status](EXECUTIVE_RELEASE_STATUS.md).


Operator API maintenance/impersonation endpoints explicitly return501 and the incident feed503. They do not pause work or establish incident absence. Scaling metadata is operator-only and unbenchmarked; no API-triggered load benchmark is implemented. Use the approved actual process/configuration procedure above; no successful containment is implied by a UI placeholder.
