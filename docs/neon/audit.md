# Repository/database audit

Scope: current dirty working tree based on `da43e76cb371213d88e83906c00be1f6c317ed38`. Initial changes are recorded in `evidence/initial-git-status.txt`; they were neither reset nor committed. Earlier audits are historical context, not current test totals. This task does not change launch authorization.

## Architecture and discovery

Actual monorepo: `apps/api` (FastAPI, async SQLAlchemy, asyncpg, Pydantic settings, Alembic), `apps/web` (Next App Router/React/TypeScript), `tests/audit` (Recovery/security/release contracts), `scripts/launch` (owned synthetic tooling), `scripts/research/v6_runtime` (source-verified image/API/Chrome checks), `docs/launch` (shipping contracts), `.github/workflows`, `render.yaml`, Docker, historical Kubernetes/Terraform/deployment files. npm manifests/locks exist at root and web; the README's older Poetry/pnpm prose is not the dependency authority. Production uses `requirements.lock.txt` and test pins in `requirements-test.txt`.

Current host: Python3.14.6/Node24.14.1, SQLAlchemy2.0.51/asyncpg0.31.0. The pinned Linux production/test environment uses Python3.11.18, SQLAlchemy2.1.6/asyncpg0.32.0; these are separate verification environments. Next15.5.29, PostgreSQL16 with pgvector and Redis7 are available. Local services use workspace-labelled loopback Docker containers. The API image runs as `appuser`. Dependencies were not upgraded for this migration.

Logical topology before: Next → FastAPI → shared SQLAlchemy engine/session → configured PostgreSQL endpoint. Redis/Celery and external storage/providers are separate. After: the same topology, with a normalized environment URL/TLS adapter and bounded connection configuration; ordinary Neon runtime can use a pooled URL, while migrations use a direct URL. No Neon SDK, new framework, auth replacement, microservice, RLS policy or production infrastructure was introduced.

```mermaid
flowchart LR
    Web[Next frontend] --> API[FastAPI Recovery preview]
    API --> Engine[Shared SQLAlchemy engine]
    Engine --> Local[Local PostgreSQL]
    Engine -. verified TLS / runtime URL .-> Pool[Neon pooled endpoint]
    Release[Separate authorized Alembic runner] -. direct URL .-> Direct[Neon direct endpoint]
    Pool -. pending hosted verification .-> DB[(Neon PostgreSQL)]
    Direct -. pending hosted verification .-> DB
    API --> Redis[Independent Redis]
```

Local and Neon database targets are alternatives selected through server-side configuration. Dotted paths are prepared configuration paths awaiting authorized hosted verification. Recovery workers/Beat and live external actions remain disabled; normal API startup only checks the revision.

`database-dependencies.csv` enumerates 11,749 discovered engine/session/raw-driver/query/transaction calls across app, tests and administrative/research scripts. `evidence/inventory-summary.json` records the scope, 413 model declarations, 55 migration files and zero Python parse errors. This is call-site discovery, not a claim that all queries, historical scripts or tenant-sensitive paths were dynamically exercised. Administrative scripts in the inventory are not automatically approved migration tools.

Final AST validation matches all11,749 inventoried path/symbol/operation occurrences against current source, with zero unmatched groups and four refreshed line numbers (`evidence/inventory-line-validation-final-20261208.json`). This validates references, not query semantics or exhaustive discovery.

Primary sources:

| Area | Files / symbols | Finding |
| --- | --- | --- |
| Runtime connection/session | `app/database.py`: `engine`, `AsyncSessionLocal`, `get_db` | One shared async engine; context-managed sessions; explicit commit policies retained; exception exit closes/rolls back. New pool/TLS/timeouts apply under NullPool too. |
| Settings | `app/common/config/validated_settings.py`: `EnterpriseSettings`, connection helpers, `load_settings` | Existing ENV_FILE selection and sanitized loader preserved; typed bounds and direct URL added. Tests use empty env files and synthetic settings. |
| Migrations | `alembic/env.py`: `run_async_migrations`, `do_run_migrations`; 55 version modules | Single head 0062; direct endpoint for session DDL/concurrent indexes; no history rewritten. Supplied test connections retain transaction ownership. |
| Fresh initialization | `scripts/init_db.py`: `initialize_database` | PostgreSQL initialization delegates to migrations; check-only mode is guarded. Historical schema-specific behavior needs direct-session semantics; use reviewed runbook instead of generic pooled admin execution. |
| Release | `scripts/release_migration.py`: `resolve_target_url`, `run_controlled_release`; `entrypoint.sh` | Direct target/TLS/sanitization fixed. Release runner rejects unknown predecessor. Startup remains read-only and fail-closed on deployed revision mismatch. |
| Models/types | `app/models/**`, migration baseline JSON and vector migrations | UUID, JSON/JSONB, ARRAY, timestamps, constraints and vector(768)/HNSW. Metadata excludes some intentional database columns/indexes. |
| Authentication/authorization | `app/dependencies.py`, `infrastructure/tenancy/scope.py`, auth/token services | JWT/current actor/member/workspace controls retained. Organization is tenant, broker is actor; no new RLS or auth provider change. Synthetic tests cover named paths only. |
| Preview release boundary | `infrastructure/security/recovery_profile.py`, `release_surface.py`, `app/main.py:lifespan` | Exact method/path/handler allowlist, preview bootstrap restrictions and worker startup denial preserved. |
| API routes | Recovery router; onboarding preview; sales-action review; visit evidence; health | Only allowlisted preview operations are accepted in the deployed profile. Booking remains deliberately unavailable. |
| Frontend | `apps/web/src/app/**`, `lib/api-client.ts`, profile guards | Login, Recovery queue/detail/imports, visits/results and public visit response are the current surface. No browser DB driver/credential injection added. |
| Background work | `app/celery_app.py`, `tasks/**`, `core/async_runner.py` | Redis remains broker/cache. Persistent worker loop/pool cleanup retained. Recovery preview refuses worker/Beat startup; no live worker was launched. |
| Health/logging | `presentation/api/health.py`, settings loader, entrypoint/release script | DB-independent liveness; bounded dependency readiness; DB health exception values removed; SQL parameters hidden. No paid monitoring dependency. |
| Infrastructure | Dockerfiles, root Compose, optional `compose.neon.yml`, Render and CI templates | Local PostgreSQL retained. Optional Neon runtime uses API+Redis only. Existing broad root Compose is a historical development profile with workers; do not use it for preview testing. |
| External integrations | AI, communication, OAuth, billing, calendar, storage adapters | Retained; no real provider/outreach/payment/account/deployment call performed. Native tests use synthetic/mocked transports and network guards. |

## Compatibility classification

| Dependency | Status | Evidence / limit |
| --- | --- | --- |
| Standard relational types/constraints/transactions | COMPATIBLE | Local PostgreSQL16 migration and synthetic data/failure drills; provider actual roles/data still need rehearsal. |
| asyncpg + SQLAlchemy URL/TLS | COMPATIBLE WITH CONFIGURATION CHANGE | Regression tests pass; use documented verified TLS URL without unsupported channel_binding. Live handshake remains BLOCKED. |
| Runtime pooling/session settings | COMPATIBLE WITH CONFIGURATION CHANGE | Conservative bounded defaults, transaction-local pooled settings; real PgBouncer backend reassignment/prepared-cache behavior REQUIRES VERIFICATION. |
| Alembic/concurrent indexes/schema SET | COMPATIBLE WITH CONFIGURATION CHANGE | Direct URL selection and pooled migration refusal; all local revisions reach head. Hosted migration BLOCKED. |
| Native vector/HNSW | REQUIRES VERIFICATION | Local extension and vector migration work; Neon docs list pgvector. Destination grants/version/index query behavior unverified. |
| Transaction advisory locks | REQUIRES VERIFICATION | Present in AI authorization and entitlement reservation services; must verify contention on authorized pooled staging. No session advisory lock use found in runtime scan. |
| LISTEN/NOTIFY/temp table application workflow | NOT APPLICABLE | No actual runtime SQL dependency found; identifier/string matches alone are not SQL usage. Historical utilities must be reviewed separately. |
| Long-held/schema admin sessions | REQUIRES VERIFICATION | Historical init/restore/pilot scripts remain inventoried; direct endpoint and specific approval required. Do not run them against valuable data. |
| Redis/Celery | COMPATIBLE | Independent of database provider. Preview worker execution remains intentionally unavailable. No worker/provider acceptance claimed. |
| Exact ORM/schema equality | REQUIRES VERIFICATION | 1033 comparison entries remain; classification below. No auto-generated reconciliation applied. |
| Neon connectivity/suspend/restore/roles/region | BLOCKED | User confirmed access pending. |

## Schema review and integrity limits

Fresh 55-revision history reaches `0062_unknown_cost_evidence`, 414 tables. Comparison reports 543 server defaults, 302 added indexes, 123 removed indexes, 35 removed constraints, 26 removed columns, three added constraints and one removed FK. These are comparison entries with naming/representation/intent differences, not individually reproduced bugs.

`evidence/schema-review.json` confirms the three candidate unique constraints already have unique indexes on the same columns (`lead_sources.webhook_url_token`, `market_rollouts(organization_id,market_id)`, `translations(namespace,translation_key,locale)`). All current constraints are validated and indexes valid. The database-only vector column would appear as a proposed removal because ORM metadata does not model it; blindly applying autogenerate would destroy needed functionality. Other database-only legacy/residency/history fields must remain preserved pending a deliberate model/schema policy. No exact metadata equality or absence of all schema defects is claimed.

The empty-plus-small-synthetic source occupied 37,788,695 bytes in the measured clone. That is a local PostgreSQL physical size including catalogs, not Neon billed storage or a production dataset size. The original broad lab tests use a superuser role; they do **not** certify runtime least privilege on Neon. Actual runtime/migration/reporting grants are an external verification requirement.

Continuation reviewed9 December: the existing read-only catalog inspector confirms413 mapped tables/414 database tables and zero missing mapped tables or columns at the same application source. Its490 structural operations plus543 database-only defaults reconcile exactly with the earlier1033 entries. Of6105 inspected default definitions,23 have differing representations;22 displayed literal/cast pairs were reviewed as representations and the trial-end time expression remains separate. The543 database-only defaults have429 scalar and114 callable client defaults; callables were not executed. Domain meaning remains open. See [schema triage](schema-triage.md) and the linked full current catalog.

A separate temporary restricted-login probe uses the unchanged final production image on a new marked clone:17 child checks cover ORM reads/insert/update/delete and rollback, role flags/memberships/ownership, readable revision, denied DDL/temp tables/revision update/escalation/credential catalog. Original organization count and revision remain unchanged; the temporary role, private environment and owned container are removed. The probe grants broad application DML across public tables except revision writes. It is not table-by-table least-privilege approval, tenant RLS, API/browser verification or proof of Neon privileges. The primary lab admin remains a superuser; hosted roles still need independent verification. Evidence: [local role probe](evidence/neon-runtime-role-final-20261209.json).

The11,749-call CSV is the completed earlier discovery snapshot. New role-probe driver and embedded child calls are recorded in a separate [50-call dependency addendum](evidence/role-probe-dependencies-20261209.json), rather than silently changing the historical discovery count.

## Issue register

| ID | Priority | Root cause / impact | Implementation / regression / remaining risk |
| --- | --- | --- | --- |
| NEON-001 | P1 | Runtime and Alembic pass libpq query keys through to asyncpg, causing TypeError before connection. | Shared URL/TLS adapter implemented. Raw-driver reproduction and TLS/config tests pass. Hosted handshake still blocked. |
| NEON-002 | P1 | Migrations have no dedicated direct target; session DDL could use pooled runtime endpoint. | Direct selection/refusal and disposal fixed; local fresh chain passes. Hosted role/DDL verification pending. |
| NEON-003 | P1 | NullPool skips command timeout/schema settings; connect timeout defaults to driver60s. | Shared connect arguments and typed limits implemented; regression and local failure drills. Pooled-host path remains untested on actual Neon. |
| NEON-004 | P2 | Development defaults allow40 connections/process and env pool integers lack bounds. | Defaults3+2 API,2+1 worker,1+0 Beat; bounded fields; budget regressions. Real topology/capacity still operator-supplied. |
| NEON-005 | P1 | Health warning interpolates raw DB exception; SQL errors can include sensitive data. | Type-only warning and SQL parameter hiding; sensitive-marker regression passes. Historical unrelated logging is not comprehensively rewritten. |
| NEON-006 | P2 | Deployed startup uses a separate raw-driver path with different TLS settings. | Read-only head lookup now uses actual application engine and disposes it. Final production-image/Chrome verification recorded separately. |
| NEON-007 | P1 | Settings representation and Pydantic validation text can expose connection credentials. | Restrict settings repr/str to four nonsecret identity fields and hide validation input values. Synthetic marker regressions pass in `database-final-source-20261208.*`; explicit setting access is preserved. This does not certify all historical loggers. |
| NEON-008 | P1 | A missing explicit ENV_FILE falls back to default dotenv files, risking the wrong database/credentials. | Two isolated reproductions failed before the fix without reading real files. Explicit missing override now uses injected DATABASE_URL only, or fails closed when absent; never loads defaults. Both regressions pass. |
| TEST-001 | P2 | Three budget tests assume retired multi-service Render blueprint/old deployment switch. | Tests now verify actual API-only preview, 5 connections/instance, release overlap and capacity rejection. No workers re-enabled. |
| TEST-002 | P2 | Extended Chrome driver assumes empty-search copy, draft status and confirmation timing that disagree with current contracts. | Reproduced and retained original failures. Assert actual empty-search API/UI; exact IN_APP human-review/no-automation/ungranted-consent state; reject ended-visit confirmation409 and exercise one-use simulated attendance instead. Strengthened read-only no-dispatch and proposal-cancellation postconditions. No product gates changed. Positive future-visit confirmation is covered separately by existing API tests, not claimed from this past-visit Chrome fixture. |
| VERIFY-001 | P2 | Host lacks python-docx; whole native suite initially stops at collection. | Cached repository-local dependency used on rerun; current outcomes recorded separately. |
| TEST-003 | P2 | Full backend tests expect a retired Beat service and require Gemini keys for disabled preview transports. | Completed baseline:3911 passed,2 failed,45 skipped. Deployment tests now parse YAML and require API-only preview/live=false/autoDeploy=false. Provider test explicitly asserts disabled transports can boot without a key. Focused final real-PG selection:85 passed,0 failed/skipped. No provider call or new product capability. |
| VERIFY-002 | P2 | New rehearsal driver initially closed a connection in another loop; then compared equivalent CHECK deparse literally; then applied80ms timeout to fixture creation. | Original attempts retained; loop/canonicalization and timeout scoping corrected. Final corrected rehearsal passes all414 restored table hashes/counts and constraints/extensions/head. |
| SCHEMA-001 | P1 review | Exact schema/metadata parity unresolved; auto-reconciliation risks dropping vectors/data. | Preserved and classified above. No demonstrated migration-related data loss or missing uniqueness in reviewed examples. Full parity decision still open. |
| HOSTED-001 | External | No authorized synthetic Neon endpoint/role identity/region. | BLOCKED by confirmed pending access; local work continues. |

No benchmark-driven query/index optimization was justified by current measurements. No speculative index, caching framework, retry of ambiguous writes or release-gate relaxation was added. Remaining static call sites, broad historical product behavior, offsite recovery and hosted tenant/security controls retain their explicit verification limits.

Browser harness details for TEST-002: Next15 normalizes loopback127 addresses to localhost when constructing request URLs; the driver now uses canonical localhost while its listener stays on127.0.0.1 and same-origin checks remain strict. Application alerts are scoped inside main so Next's separate route-announcer alert cannot create an ambiguous locator. The intentionally expired-session page may emit the exact authentication-expired console prefix; that exception applies only to that page. Other console errors, page errors and external page requests still fail. These corrections change verification assertions and origins, not application authorization or live-action gates. Original failed attempts and their cleanup evidence are retained.
