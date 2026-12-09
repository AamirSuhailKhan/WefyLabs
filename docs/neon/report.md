# WefyLabs Neon migration readiness report

Final local verification report - updated 9 December 2026 (Asia/Calcutta). Earlier test execution dates remain recorded in their evidence. Detailed sources and issue IDs are in [audit](audit.md), exact commands in [runbook](runbook.md), commercial assumptions in [provider assessment](provider-and-cost.md), progress in [ledger](ledger.md), call sites in [database inventory](database-dependencies.csv), and all23 criteria in the [acceptance matrix](acceptance.md).

## A. Executive verdict

**PARTIALLY VERIFIED.** PostgreSQL/Neon configuration hardening is implemented. Full pinned backend:3917 passed/45 skipped/0 failures; real-PG Recovery:877 passed; focused real-PG:85 passed; frontend:149 specs plus typecheck/lint; final-image Chrome:112 checks plus15 SQL postconditions. Local fresh migration/restore validates414 tables. Counts overlap and are not a unique aggregate. Neon access remains pending and exact schema/metadata parity is unresolved. No hosted migration, production cutover, real-data movement or production readiness is claimed.

## B. Previous vs new architecture

Next → existing FastAPI → existing SQLAlchemy/asyncpg → environment-selected PostgreSQL remains intact. A shared verified-TLS adapter and bounded pool/connection/query configuration replace inconsistent driver paths. Alembic/release use a direct endpoint; runtime may use Neon pooling with transaction-local settings. Redis, Celery, authentication, object storage and business logic remain separate. Preview worker/provider/booking gates remain in force.

## C. Repository changes

Modified by this task:

- `apps/api/app/common/config/validated_settings.py`: URL/TLS helpers, optional direct URL, bounded settings, schema validation, explicit deployed DB config, credential-safe representation/validation text and missing ENV_FILE protection.
- `apps/api/app/database.py`: conservative role-aware pool defaults, NullPool parity, parameter hiding and pooled transaction settings.
- `apps/api/alembic/env.py`: centralized env precedence, direct endpoint selection, bounded migration lock/statement settings and unconditional disposal.
- `apps/api/entrypoint.sh`: read-only revision check through the actual application engine; no automatic migration.
- `apps/api/scripts/release_migration.py`: direct-target resolution, shared TLS, safe URL/exception diagnostics and bounded subprocesses.
- `apps/api/app/presentation/api/health.py`: type-only database failure logging.
- `apps/api/tests/test_connection_pool_budget.py`: repair stale retired-deployment assumptions while testing actual scaling limits.
- `apps/api/tests/test_part32_unit.py`, `test_part33_unit.py`, `test_part8_final_integration.py`: verify the actual API-only preview deployment and disabled provider configuration contracts.
- `.env.example`, `apps/api/.env.production.example`: optional direct endpoint and explicit bounded config examples.
- `scripts/research/v6_runtime/run_container_checks.py`: freeze new untracked regression files and required helper sources without staging user work.
- `scripts/launch/migration_roundtrip.py`: fresh evidence labels and refusal to overwrite prior local rehearsal evidence.
- Existing `scripts/research/v6_runtime/{run_actual_recovery_workflows.py,check_actual_recovery_workflows.mjs,preview_journey_fixture.py,preview_workflow_audit.py}` and the new extended-controls helper: correct stale harness assumptions, verify signed expiry/two-tab/history behavior, record console/network observations and strengthen independent SQL safety postconditions.

Added: `apps/api/tests/test_neon_database.py`, `scripts/neon/{verify,rehearse}.py`, local tooling pin `scripts/neon/requirements-verification.txt`, `.env.neon.example`, `compose.neon.yml`, and the documentation/evidence under `docs/neon/**`. The extended harness is `scripts/research/v6_runtime/audit_recovery_controls.mjs`; it existed untracked at the initial snapshot and was extended, not wholly authored here. No files removed. Pre-existing Recovery/CI/dependency/audit edits were preserved; their earlier changes are not attributed to this task. No commit, push, deployment, provider account or paid resource action occurred.

Continuation: added `scripts/neon/verify_runtime_role.py` for isolated restricted-login verification and `schema-triage.md` with current read-only catalog evidence. No application/model/migration change was needed for this continuation; the tested image and full application suite source remain unchanged.

## D. Bugs discovered and fixed

See NEON-001–008 and TEST-001–003 in [issue register](audit.md) for severity, reproduction, implementation and evidence. Fixes cover libpq/asyncpg option mismatch, direct migration selection, NullPool configuration, bounded pools, health logging, startup TLS, settings credential exposure and missing ENV_FILE fallback. Additional fixes centralize migration env selection and recognize case-insensitive Neon pooled hosts. Regression evidence includes real PostgreSQL transaction-local state resetting across pool return. No applied migration history or unrelated business logic was rewritten.

## E. Database compatibility

Standard PostgreSQL types/transactions work locally. URL/TLS and direct/pooled configuration regressions pass. pgvector is documented by Neon; actual hosted extension privileges/version, pooled backend reassignment/prepared statements, role grants, cold start and region remain unverified. Exact ORM/schema equality is unresolved: 1033 comparison entries, including intentional database-only vectors and equivalent enforcing unique indexes. They are not 1033 independently demonstrated bugs. No invalid local constraints/indexes were found in the reviewed clone.

Current [read-only catalog triage](schema-triage.md) confirms **zero missing mapped tables/columns**. The1033 entries reconcile as490 structural operations plus543 database-only defaults; this is a comparison-mode difference, not a schema repair. All26 unmapped legacy fields remain preserved. Twenty-two literal/cast default representations are separately recorded from the remaining time expression; business/default semantics and structural contract decisions remain open.

## F. Data migration verification

Final corrected local rehearsal **PASS**: fresh PostgreSQL16 migration reaches the one head `0062_unknown_cost_evidence` through55 revisions and414 tables in89.307s. Synthetic Unicode/JSON/arrays/null/UTC/tenant ownership, unique/FK rejection, rollback, bounded pool exhaustion, statement cancellation recovery, stale connection replacement and zero checked-out connections pass. Restore takes40.328s and matches all414 table counts/hashes, constraints, extensions and revision. There are **zero sequences** to compare. Eighteen equivalent CHECK array casts are narrowly normalized. pgvector0.8.7 is installed locally. A1,441,115-byte dump and both new databases are retained; checksum in `evidence/local-rehearsal-final-result.json`. Original driver failures remain recorded. Hosted/real customer data migration remains BLOCKED.

## G. Security verification

Connection URLs remain server-side. Explicit unsupported channel-binding requirements fail closed; encrypted modes verify certificate/hostname. Loader/health/release diagnostics suppress sensitive values; SQL parameters are hidden. Settings repr/str expose only four nonsecret identity fields and validation text hides inputs. Missing explicit ENV_FILE cannot load default credential files. Local fixtures are synthetic and socket-restricted. Final tracked secret-shape scan:5605 files,0 findings,0 unreadable; additional81 new task files,0 findings/unreadable. Ignored files/history and unknown secret formats are outside this scan.

JWT/current membership/tenant query scopes, import permission distinct from consent, PENDING communication defaults, route allowlist, worker denial and `503 RECOVERY_BOOKING_UNAVAILABLE` remain unchanged. Current real-PG Recovery/security suite passes877 tests,0 failures/errors/skips ([result](../launch/evidence/neon-v6-20261208.json), [invocation](../launch/evidence/neon-v6-20261208-invocation.json)); source unchanged and owned process/workdir cleanup verified. The primary lab account is a superuser; Neon runtime least privilege is **not verified**. No RLS change was made. Named local tenant tests are not certification of every historical query or hosted role.

Additional [restricted-login probe](evidence/neon-runtime-role-final-20261209.json) passes17 production-image ORM/permission checks and two count/revision preservation checks on a new local clone. DML works; permanent/temporary DDL, revision updates, role escalation and credential-catalog access are denied. Writes are rolled back. Temporary login, private environment and container are removed. This narrows the earlier superuser-only testing limitation; Neon grants, fine-grained table privileges and tenant RLS remain unverified.

## H. Performance results

Final local rehearsal recorded100 sequential checkout/SELECT1/rollback samples: p50 **9.535ms**, p95 **20.058ms**, p99 **26.356ms**,0 errors. Earlier rehearsal2 measured4.614/7.819/8.906ms during different host load. These are descriptive localhost observations from separate synthetic clones under resource contention, not a controlled before/after experiment, API concurrency test or Neon comparison. No latency improvement is claimed and no speculative query/index optimization was applied. Cold-start, hosted load and comparative performance remain BLOCKED pending Neon access.

## I. Chrome testing results

Final `neon-chrome-final-config-20261208`: **112 Google Chrome158 checks and15 independent read-only SQL postconditions pass** against final API image69b6... ([checks](../launch/evidence/neon-chrome-final-config-20261208.json), [invocation/SQL/cleanup](../launch/evidence/neon-chrome-final-config-20261208-invocation.json)). Real production frontend/API, actual password/JWT and owned synthetic PostgreSQL/Redis; no API response mocks,0 external page requests and0 page errors. Covers login/expiry/logout/two tabs/history, import preview/reconciliation/replay and consent separation, queue/search/detail/human-review draft/pause, visits/one-use attendance/agent correction, results/date filtering/export/rate limit, keyboard/axe/desktop/mobile and unavailable booking/provider gates. Exact expected expiry console classification is scoped only to the deliberately expired-session page; all normal errors still fail. Desktop/mobile captures visually inspected. Current frontend byte matching, read-only nonroot API configuration and removal of owned API/relay/network/private fixture/source verified; PG/Redis retained. Earlier stale-harness failures remain recorded; no product gate was relaxed. Configuration B (Neon staging) is BLOCKED. Named workflow checks do not certify every historical product behavior, full manual accessibility or live workers/providers.

## J. Automated test results

Current completed focused run: **85 passed,0 failed,0 skipped** against owned local PostgreSQL ([JSON](evidence/database-final-source-20261208.json), [JUnit XML](evidence/database-final-source-20261208.xml)), including real transaction-setting reset, environment fallback and credential privacy. Previous broader bootstrap selection:30 passed,4 skipped; those guarded bootstrap skips are not passes. Current frontend:149/149 specs, typecheck and lint pass (`../launch/evidence/neon-web-20261207.json`); frontend source is unchanged. Final API image69b6... builds successfully from1146 allowlisted files, runs as appuser, and matches every current API byte ([comparison](evidence/final-api-bytes-20261208.json)). Build context/source cleanup verified. It is a working-tree image, not a clean committed release.

Current full Recovery/V6: **877 passed,0 failures,0 errors,0 skipped**, PostgreSQL,608.356s child/634.55s observed process. Source unchanged, final child result received and owned process/workdir cleanup verified.

Corrected full Linux backend: **3917 passed,45 skipped,0 failures/errors**,27 warnings,2367.77s,Python3.11.18/two workers ([result](../launch/evidence/neon-linux-native-corrected-20261208.json), [XML](../launch/evidence/neon-linux-native-corrected-20261208.xml)). JUnit reports3962 cases and3962 testcase elements; xdist collection count is unavailable. All108 locked distributions match;1441 frozen files and harness verified, no source mismatches, source unchanged, external networking/DNS denied,0 provider requests. Owned container/fill helper/source volume/temp workspace removed. The45 skips require dedicated PG/Redis/vector/worker/ClamAV or live-provider fixtures; exact per-test reasons are retained in result JSON. They are not passes. Focused PG and Recovery suites provide separately scoped PostgreSQL evidence, not replacement certification for every skipped test.

Completed baseline:3911 passed,2 failed,45 skipped; both stale deployment/provider assertions were corrected without changing product gates. Earlier Windows collection/resource-stop and interrupted Docker attempts remain INCOMPLETE; no totals inferred. Existing27 pytest/deprecation/mark warnings include an aiosqlite thread notifying a closed test event loop; these are retained test-harness debt, not suppressed or represented as production acceptance. Frontend hook warnings remain. Counts from overlapping focused/backend/Recovery runs must not be added into a unique-test total.

## K. Infrastructure cost assessment

Use [provider-and-cost.md](provider-and-cost.md) for verified official limits, five explicit workload scenarios, assumptions and review triggers. Free is a candidate for intermittent synthetic work, not certified for pilots/production. Existing database readiness probes may prevent suspension; continuous0.25CU operation would exceed the published compute allowance. No account billing state or resources were changed.

## L. Remaining issues

- Hosted identity/credentials, region/residency, roles/grants, pooled/direct TLS, migration, cold-start/failure, data restore and Chrome staging are BLOCKED by pending access.
- Exact schema/metadata contract and broad historical call-site semantic review remain unresolved; destructive auto-reconciliation is prohibited.
- 45 dedicated-fixture/live integration skips and existing test/deprecation/React-hook warnings remain explicit limits; current completed local suites do not certify every historical workflow or worker/provider lane.
- Offsite/provider restoration, final RPO/RTO, active topology/capacity, real load/cost and all current product release gates remain open.

## M. Setup instructions for the founder

Use [runbook](runbook.md) for exact venv/npm commands, isolated local services/rehearsal, secure `.env.neon.local` provisioning, direct Alembic initialization, API/frontend startup and optional API+Redis-only Compose. Existing tests intentionally refuse hosted database targets; do not disable guards to point them at Neon. Never provision paid infrastructure or move real data as part of synthetic testing.

## N. Rollback instructions

Keep the original DB. Restore a verified checksum-matched backup into a **new** destination and validate data/schema/sequences/grants before routing traffic. Existing migrations may refuse destructive downgrade. Before Neon writes, a coordinated configuration rollback is possible after consistency checks. After Neon writes, freeze both sides and reconcile the authoritative write set before resuming; merely switching the URL back loses new writes. Full backup, recovery, credential rotation and cutover abort procedures are in the runbook. Local restoration does not certify offsite/provider disaster recovery.

## O. Production readiness

| Scope | Status | Meaning |
| --- | --- | --- |
| Local development | PARTIALLY VERIFIED | Named backend/PG/Recovery/web/image/Chrome/restore checks pass; exact schema contract and dedicated-fixture coverage remain open. |
| Neon development | BLOCKED | Access/identity/grants/live TLS/pooling not yet tested. |
| Synthetic Neon staging | BLOCKED | No authorized provisioned destination. |
| Production migration | BLOCKED | No real-data authorization, privacy/region decisions, full rehearsal or production recovery evidence. |
| Existing product release | UNCHANGED | L0 RED, L1 BLOCKED, L2 EXTERNAL_BLOCKED; migration work does not grant release authorization. |

## P. Founder actions required

1. Have an authorized account administrator provision/identify a disposable synthetic Neon PostgreSQL16 destination and provide only the ignored local credential-file path after secure provisioning.
2. Confirm backend hosting region and customer data-residency requirements; approve runtime/migration/reporting role grants and actual capacity/budget expectations.
3. Before any real-data migration, separately authorize privacy review, source/destination identities, downtime/write coordination, backup retention/RPO/RTO and production cutover. No paid plan or live capability is implicitly authorized.

Continuation closure reviewed9 December: [all closing checks pass](evidence/continuation-closure-20261209.json), including89 task/catalog files with no credential-shape findings,89 resolved local document links, runtime-role cleanup and1146 unchanged application source bytes. The earlier full application test counts remain historical executions at the same application bytes; the continuation adds the separate restricted-login proof. Overall verdict and release gates remain unchanged.
