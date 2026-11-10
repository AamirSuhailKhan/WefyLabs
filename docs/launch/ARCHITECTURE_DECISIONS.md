# Canonical ownership and current decisions

Local implementation record,8November2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. Source/evidence hashes, rather than this document alone, identify verified behavior.

| Fact or action | Canonical owner | Recovery interface | Current limits |
|---|---|---|---|
| Contact and workspace | Lead, Organization, OrganizationMember; UniversalIntakeService | Scoped recovery queue/detail projections | Legacy NULL-workspace contacts need explicit assignment; wider API role matrix remains open |
| Identity reconciliation | Existing identity models and intake authority checks | Existing intake service; no new identity store | Import is not proof that an anonymous visitor controls a contact |
| CSV parsing and atomic writes | OnboardingCsvImportService delegating UniversalIntakeService | Permissioned recovery import revalidates complete raw CSV, records existing batch/audit entities |250rows/2MB; permission is an operator attestation; import grants no outreach consent; reversal and large-file stress remain open |
| Requirements and matching | Existing customer requirements plus PropertyRecommendationService | Canonical recommendation endpoint and legacy widget aliases | Unknown currency/FX stays unknown; heuristic scores are not calibrated probability; listing records are not independently verified |
| Human review | PilotApprovalItem and canonical Task | ApprovalStore; existing sales-action endpoints | Exact content/resource/reply/policy binding;30minute expiry; every automated outbound requires persisted current proof |
| Messaging | ChannelMessage, OutboundQueue, DeliveryStatusRecord and DeliveryEngine | Reviewed queue endpoint; actual Celery delivery task | Missing/uncertain outcome requires reconciliation; provider acknowledgement is not delivery; tenant provider activation remains external |
| STOP and contact restrictions | Persisted consent stores with shared withdrawal/contact/automation validators | All repaired send and worker boundaries | Whole legacy surface audit and privacy propagation are not complete |
| Appointments | SchedulingMeeting, Viewing, BookingService and BookingLockManager | Existing calendar API; recovery visit projection | PostgreSQL broker-row serialization; default-off external writes; simulated calendar state explicit; full provider compensation and unit reservation proof remain open |
| Visit reports | VisitResponseLink and VisitEvidence in calendar domain | Narrow buyer response and agent evidence endpoints | One-use hash-only token; current resource/issuer bound; correction appends; buyer self-report is not independent attendance verification |
| Results | Read-only projections over the above canonical entities | Cohort results and aggregate CSV | Denominators and unknowns explicit; simulation separated; cost/quota/causal revenue attribution unverified |
| Entitlements and spend | Existing subscription/usage domain | Not yet consolidated into the recovery execution fence | Release blocker; no claim of quota readiness |

The recovery router is a bounded read model and service adapter. It introduces no parallel lead, workflow, matching, delivery or billing engine. Existing broad routes remain available because usage is unknown; recovery navigation presents the narrow workflow. Unfinished legacy capabilities require a separate route/feature-flag classification before release.

The direct sales-action dispatcher remains for compatibility, with the same persisted-review proof at its last transport boundary. The recovery UI queues reviewed work through OutboundQueue so the actual worker controls dispatch. The legacy scheduled task delegates to that queue and never re-plans an execution ID as a new approval.

Local simulation is an explicit testing-only adapter. It requires a configured demo organization and reserved `.invalid` recipient; it never falls back after a failed live provider and never opens an external connection. Its SIM-prefixed ACCEPTED outcome is excluded from real send/visit results. The rehearsal uses a real local API, PostgreSQL, Redis and Celery, with synthetic JWTs and consent/reply fixtures; it cannot establish live provider or customer outcomes.

Migration0060 is additive and preserves historical calendar sync as UNKNOWN. Its downgrade refuses to delete response links, evidence or known sync state.0059 similarly refuses to invent missing recommendation evidence during downgrade. Operational recovery for populated evidence requires a tested backup/restore or forward fix; these guards alone are not a completed restore drill.493existing schema differences remain under review; no automatic destructive schema reconciliation is authorized.


## Durable quota reservation primitive ? implemented locally; caller integration open

The consumption primitive and new0061reservation ledger share the existing billing domain and organization lock.17reservation PG cases and29existing billing cases pass. Caller integration remains a release blocker; no paid model/provider is activated.

Implemented primitive states: RESERVED (no external handoff; bounded expiry), SUBMITTED (durable claim before external call), UNKNOWN (uncertain outcome; capacity remains held), COMMITTED (settled actual quantity once), RELEASED (known unused pre-handoff), EXPIRED (only an unsubmitted hold). Submitted/unknown work must never auto-expire into available budget or authorize a repeat call. Organization/key/action references and requested quantities must be immutable and tenant-scoped. A claim replay must not create a new provider attempt.

Use the existing per-organization PostgreSQL transaction lock for both direct consumption and reservations. Availability must include committed consumption plus outstanding holds, including when an older direct consumer calls the API. Keep actual usage distinct from reserved capacity in read models. Settlement writes consumption once against the original billing window; changing subscriptions or windows cannot move a past attempt into a fresh allowance. Ambiguous/provider cost remains unknown, not zero. API/worker/model call-site wiring, bounded tariff evidence and cost-currency ceilings are later required proofs; a passing reservation primitive alone will not close G09/G18.

Before adding its migration, retain a verified owned-local backup, run actual PostgreSQL concurrency/expiry/replay/rollback cases and verify fresh/empty roundtrip migration behavior. Populated audit/budget state must refuse destructive downgrade. No live provider, model, tariff purchase or production migration is authorized.

Fresh/empty/populated-guard migration evidence and graceful414table restart are recorded. Server-default/schema parity, API/provider/AI wiring and actual currency/tariff bounds remainOPEN; the primitive alone does not establish a complete spending fence.
