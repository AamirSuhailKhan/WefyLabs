# Current repository architecture

17November2026 update: owned PostgreSQL is0062_unknown_cost_evidence,413models/414tables;493legacy differences/default review remain open. [Model budget contract](MODEL_BUDGET_CONTRACT.md) now documents the gateway's dedicated atomic request/currency transactions and one-use SDK capability. Known local deterministic tools remain available; unscoped paid model/embedding/reranking paths are unavailable. This is scoped enforcement, not all-provider readiness.278combined PG and283related tests pass at the recorded snapshots.

Assessment: 10 November 2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. This records the locally inspected implementation; it does not certify the entire application or any live integration.

## Mounted API and ownership

The application is `apps/api/app/main.py`, using FastAPI0.139.2. Included routers are lazy in this installed version. `scripts/launch/route_inventory.py` expands actual route contexts, mounted prefixes and inherited dependency graphs. Counting only top-level `app.routes` omitted most of the API and is retained as a rejected inventory in `evidence/mounted-route-inventory-unexpanded.json`.

The expanded inventory records **1,073 HTTP method/path registrations, 1,073 distinct keys and zero exact duplicates** in [mounted-route-inventory.json](evidence/mounted-route-inventory.json). The source hash and actual run timestamp are embedded. This count includes documentation and HEAD registrations. It is not a count of tested business features. Parameter/static route shadowing, internal authorization and middleware require separate runtime review.

Eight duplicate registrations were removed. Presentation health owns the three shared primary health paths; the authenticated integration controller owns `GET /api/v1/integrations/providers`. Legacy recommendation compare, simulate, reverse matching and configuration keep their previously effective handlers; the modern router owns lead-scoped and widget contracts. Explicit double-v1 compatibility aliases remain mounted and appear in the inventory. [Route regression tests](../../tests/audit/test_v6_route_ownership.py) check ownership and real HTTP access behavior.

## Supervised recovery journey

The Next.js application in `apps/web` provides recovery queue, action review, visits and results screens, with a separate guest response route. `apps/api/app/modules/follow_up/recovery_router.py` exposes permissioned CSV intake and scoped queue, detail, visit, results and CSV read models. A manager attests permission before import; validation reconciles the entire bounded batch before creating leads. Import does not grant consent or infer currency.

The browser uses a real authenticated API session. Tenant selection comes through server-validated organization context. Scoped services query organization-owned rows, check current membership and role where implemented, and reject foreign parents. The shared `tenant_owned` predicate permits a NULL organization only in the owner's coalesced personal namespace; membership in multiple organizations does not assign such records to those organizations. Full authorization coverage across the 1,073 registrations remains open.

Qualification and property matching reuse existing domain modules. The canonical matching pipeline applies recorded hard constraints and current inventory/FX evidence before ranking. Modern widgets delegate to the same pipeline. Recommendation detail requires an actual persisted session or historical property alias in that session, then revalidates current eligibility without creating another session. Historical scores are labelled recorded evidence; current items are labelled revalidated, with bounded search limits disclosed. It does not reconstruct an unavailable historical snapshot.

## Human review and asynchronous dispatch

Sales-action proposals persist exact content and material context in `PilotApprovalItem`/task records. Review checks the actual current reviewer and policy version. Approvals expire and become invalid after relevant contact, reply, membership, policy or inventory changes. Both direct delivery and queued workers recheck the persisted review. Provider subject/template fields cannot replace reviewed content.

`OutboundQueue` persists deferred work in PostgreSQL. Celery delivery tasks use the existing communication engine; the local rehearsal constrains polling to its designated synthetic organization. Redis is the broker/result service, not the sole source of contact policy or approval truth. A durable claim before provider contact and conservative uncertain outcomes reduce duplicate contact. Crash boundaries and exactly-once external effects remain limited by provider capabilities.

Consent is conservatively reconciled across `CommunicationConsent` and `ConsentRecord`. Explicit withdrawal in either store blocks contact; grants are channel/purpose specific and cannot silently undo suppression. Withdrawal updates queued messages while serialized with dispatch. The complete legacy send-path inventory remains open.

Provider adapters return typed states. ACCEPTED/QUEUED do not establish delivery. Unimplemented external polls return UNKNOWN. Ambiguous timeouts/server outcomes cannot authorize blind retry. SMTP text/HTML is implemented behind default-off live/channel switches; attachments and generic SMTP HTTP webhooks are unavailable. Telegram outbound is unavailable. Local simulation is restricted to testing, its designated organization and `.invalid` recipients, and produces explicitly simulated ACCEPTED evidence without network contact.

## Visits and outcome truth

Calendar booking uses current tenant/member checks and PostgreSQL slot locking. Microsoft calendar simulation remains unavailable as a real integration. Guest actions use hash-only, expiring, purpose/resource/issuer-bound one-use tokens. Visit evidence is append-only; a later correction can create a dispute. Buyer attendance reports are self-reports, not independent proof of physical attendance. Simulated outcomes are excluded from real performance denominators. Unknown cost or cash evidence remains unknown.

## Local persistence and recovery

The owned local setup uses PostgreSQL16 with pinned pgvector and Redis7.4.10 in labelled, loopback-only Docker services with persistent volumes. Private connection/runtime files are ignored. Alembic is at `0061_quota_reservations`:413 model tables,414 public tables including Alembic. **493 legacy schema differences remain open; defaults are unexamined.** Migration head alone is not schema parity.

Logical restore into a separate database compared every table's row count and sorted-content fingerprint. A subsequent owned-service restart preserved all413 PostgreSQL table fingerprints and a Redis probe whose local AOF fsync was confirmed. These are same-host, graceful-restart proofs; they do not prove offsite recovery, power-loss resilience or full Celery redelivery. See [MIGRATION_AND_ROLLBACK.md](MIGRATION_AND_ROLLBACK.md), [restore evidence](evidence/restore-drill.json) and [restart evidence](evidence/service-restart.json).

## Verification boundary

[TEST_BASELINE_AND_RESULTS.md](TEST_BASELINE_AND_RESULTS.md) distinguishes the frozen full backend baseline, overlapping focused suites, PostgreSQL regressions, production-browser workflow and automated accessibility checks. The full backend remains red. The four-screen rehearsal uses actual API/PG/Redis/Celery, real synthetic JWT authentication and explicitly synthetic consent/replies/simulation. It proves no customer delivery, provider acceptance, independent attendance, payment, WTP, certification or production readiness.

Remaining architecture work includes durable budget reservation/release across callers, broader authorization/STOP/privacy propagation, unit/booking compensation, schema reconciliation, service/client failure recovery, load, dependency/security review and complete operator packaging. External services and customer/production actions remain unauthorized and unverified.


Legacy follow-up dispatch now requires the same exact persisted review; SCHEDULED alone grants no authority. Review evidence and the responsible actor travel with the queued message. An existing canonical queue binding is reused. Workflow WhatsApp uses approved_action_id to delegate to canonical reviewed dispatch and checks current channel readiness; provider-template/body overrides on this workflow action are unavailable. Tests prove the legacy NULL-workspace boundary and read-only contact-role rejection. SQLite's UUID DDL compiles to text to preserve numeric hex identities; PostgreSQL DDL remains native UUID.

The billing domain now has durable finite reservation/claim/unknown/settlement state, included in quota pressure alongside consumption. It owns dedicated budget transactions and retains the original billing window. Caller integration remainsOPEN.17PG reservation cases and29existing billing tests pass. The latest graceful restart preserves414tables; the earlier verified pre-quota logical backup contains413tables at0060.


Recovery aggregate export now uses canonical finite reservations through BudgetTransactions with a separate PostgreSQL session/transaction. The existing CSV route persists bounded aggregate artifact bytes/hash and reservation binding in AuditLog, then settles one generated-artifact unit before responding. Exact retry returns that snapshot; changed requests/current role failures are denied. Uncertain handoff/settlement preserves capacity. No new route/table/migration or provider call was added. Other caller enforcement remainsOPEN.
