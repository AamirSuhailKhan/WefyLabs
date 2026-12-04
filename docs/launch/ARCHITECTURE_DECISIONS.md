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

The recovery router is a bounded read model and service adapter. It introduces no parallel lead, workflow, matching, delivery or billing engine. 4 December2026: the deployed Recovery preview binds27explicit HTTP operations and requires live external actions disabled. Broad routes remain registered and available in development/tests for compatibility; unlisted handlers are unavailable in the preview. The frozen method/path classification and restricted-profile proof are scoped engineering evidence, with all shipping acceptance flags still false. Worker/callback/client boundaries, current-member/projection review and a complete operator journey remain OPEN. See RECOVERY_APPLICATION_PROFILE_CONTRACT.md. No deployment or live activation has occurred.

The direct sales-action dispatcher remains for compatibility, with the same persisted-review proof at its last transport boundary. The recovery UI queues reviewed work through OutboundQueue so the actual worker controls dispatch. The legacy scheduled task delegates to that queue and never re-plans an execution ID as a new approval.

Local simulation is an explicit testing-only adapter. It requires a configured demo organization and reserved `.invalid` recipient; it never falls back after a failed live provider and never opens an external connection. Its SIM-prefixed ACCEPTED outcome is excluded from real send/visit results. The rehearsal uses a real local API, PostgreSQL, Redis and Celery, with synthetic JWTs and consent/reply fixtures; it cannot establish live provider or customer outcomes.

Migration0060 is additive and preserves historical calendar sync as UNKNOWN. Its downgrade refuses to delete response links, evidence or known sync state.0059 similarly refuses to invent missing recommendation evidence during downgrade. Operational recovery for populated evidence requires a tested backup/restore or forward fix; these guards alone are not a completed restore drill.493existing schema differences remain under review; no automatic destructive schema reconciliation is authorized.


## Durable quota reservation primitive ? implemented locally; caller integration open

The consumption primitive and new0061reservation ledger share the existing billing domain and organization lock.17reservation PG cases and29existing billing cases pass. Caller integration remains a release blocker; no paid model/provider is activated.

Implemented primitive states: RESERVED (no external handoff; bounded expiry), SUBMITTED (durable claim before external call), UNKNOWN (uncertain outcome; capacity remains held), COMMITTED (settled actual quantity once), RELEASED (known unused pre-handoff), EXPIRED (only an unsubmitted hold). Submitted/unknown work must never auto-expire into available budget or authorize a repeat call. Organization/key/action references and requested quantities must be immutable and tenant-scoped. A claim replay must not create a new provider attempt.

Use the existing per-organization PostgreSQL transaction lock for both direct consumption and reservations. Availability must include committed consumption plus outstanding holds, including when an older direct consumer calls the API. Keep actual usage distinct from reserved capacity in read models. Settlement writes consumption once against the original billing window; changing subscriptions or windows cannot move a past attempt into a fresh allowance. Ambiguous/provider cost remains unknown, not zero. API/worker/model call-site wiring, bounded tariff evidence and cost-currency ceilings are later required proofs; a passing reservation primitive alone will not close G09/G18.

Before adding its migration, retain a verified owned-local backup, run actual PostgreSQL concurrency/expiry/replay/rollback cases and verify fresh/empty roundtrip migration behavior. Populated audit/budget state must refuse destructive downgrade. No live provider, model, tariff purchase or production migration is authorized.

Fresh/empty/populated-guard migration evidence and graceful414table restart are recorded. Server-default/schema parity, API/provider/AI wiring and actual currency/tariff bounds remainOPEN; the primitive alone does not establish a complete spending fence.


## Transaction-held inventory reservation (16 November 2026)

Canonical UnitService now locks the owned current project before the unit, retaining locks through caller commit. Project serialization keeps counters coherent for different units; unit refresh avoids a cached pre-lock status. PostgreSQL uses FOR NO KEY UPDATE on the parent and FOR UPDATE on the unit; Redis lease expiry/release is no longer the correctness boundary. Parent/key-share compatibility follows the [PostgreSQL locking contract](https://www.postgresql.org/docs/16/explicit-locking.html) and [SQLAlchemy locking options](https://docs.sqlalchemy.org/en/20/core/selectable.html). Linked listing, deal and partner scope are validated before mutation. Agents may change assigned units; commercial transitions require a human actor.

Reservation key/hash metadata lives in the existing append-only status log; no new migration/table is required. Exact replay does not extend expiry or emit another log/outbox; changed payload/actor/lifecycle conflicts. TTL is an explicit engineering bound of1through168whole hours, default48; it is not a jurisdictional/business guarantee. Older keys lacking request evidence fail closed. Expiry is recorded, not proof that a cleanup worker or commercial compensation has completed.

A savepoint makes unit/listing/counters/history/outbox changes atomic even when a caller catches an exception. The service never commits the caller session. SQLite legacy transaction mode can release an outermost savepoint before caller rollback; the reproduced case is fixed by BEGIN IMMEDIATE only when no physical SQLite transaction exists. This follows the documented [SQLite savepoint limitation](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html#legacy-transaction-mode-with-the-sqlite3-driver). Busy/locked SQLite writers return409. PostgreSQL proof and SQLite compatibility are recorded separately.


## Atomic operation budget manifest (16 November 2026)

Added reserve_bundle/claim_bundle/settle_bundle/release_bundle to the canonical EntitlementService, reusing existing reservation rows and organization lock. A request fingerprint also binds the complete sorted limit/quantity manifest; no limit may be omitted or changed. All holds and the single handoff claim are atomic. A missing/revoked/expired component prevents the whole operation. Known quantities settle once in the original window; unknown components remain held and cannot be released as unused. No new migration, paid call, tariff or external activation. Existing single-limit methods share private noncommitting helpers; public transaction ownership is preserved.

Eight initial acceptance cases recorded10errors because the bundle API did not exist (quota-bundle-unimplemented.json); these are missing-feature errors, not10old product defects. First8and expanded11PG cases pass (quota-bundle-first.json;quota-bundle-expanded.json), including independent-session last-capacity/one-handoff races, manifest binding, rollback of partial holds/settlements, unknown retention, foreign workspace, expired/revoked limits and invalid scalar inputs.29existing billing tests pass in quota-bundle-existing-billing.xml. These are targeted proofs; a complete current-source suite and actual model/provider caller integration remainOPEN.

Before changing model-cost storage, refreshed the consistent owned-local backup/restore drill at0061:414tables, every count/content fingerprint matches, clone transaction rollback preserves all tables. Dump2019355bytes;0.558seconds dump,9.873restore,16.396total (restore-drill.json). Clone v6_restore_55228c8509f44868a3ae5001fa7bb847 and ignored dump retained; old restore evidence preserved as restore-drill-before-model-cost.json. This is same-host logical recovery, not offsite/power-loss/full worker recovery.


## Hide unsafe enrichment instead of shipping inferred commercial facts (18November2026)

Apply V6's smallest validated product scope: automatic legacy enrichment is unavailable at HTTP, direct service and queued-task boundaries. Historical data/models remain intact. No guessed FX, market realism, calibrated confidence, lead score or queued completion is supplied. The standalone parser preserves unverified reported quantities with explicit/unknown currency. Bootstrap metadata is not a rate feed. See ENRICHMENT_AVAILABILITY_CONTRACT.md for reactivation conditions and residual provenance limits.
