# V9 Neon preparation and prerequisite report

10 December 2026, Asia/Calcutta. Status: PARTIAL. Focused local Neon preparation is verified; the full backend suite has one unrelated financial role/test mismatch. Hosted prerequisite and the general audit remain blocked.

## A. Executive technical verdict

The V9 request was executed through repository preservation and independent Neon migration preparation. The user explicitly selected **Continue Neon preparation; hosted access pending**. Section 8 therefore prevents beginning the general full-stack audit. This report does not certify the full application or every feature.

One P1 Neon configuration boundary defect was reproduced and repaired. The final full backend result is **3,981 passed / 1 failed / 53 skipped / 30 warnings** (4,035 collected); the suite is not green. The single financial fixture failure reproduces with the preserved original normalizer and is deferred under the Neon-first scope. Absolute DNS hostnames ending in a dot previously bypassed Neon suffix recognition. Explicit TLS disabling and pooled migration selection were accepted, and transaction-pooler startup options were emitted incorrectly. Central normalization now preserves these protections. Four tests failed before the fix; the post-fix configuration/local PostgreSQL selection passed all 60 tests.

Hosted status: **HOSTED_NEON_ACCESS_BLOCKED**. Production/commercial authorization is absent. Existing release state remains **L0 RED / L1 BLOCKED / L2 EXTERNAL_BLOCKED**; no gate was promoted.

## B. Repository baseline

Branch `fix/batch-1-1-security-hardening`, HEAD `d264e9bfa9c8a7fa3c8e50bf3e20d9b66ddae5e7`, with ten tracked modifications and substantial untracked work before this task. No staged changes. Founder work was preserved. See [checkpoint](SOURCE_CHECKPOINT.json) and [checkpoint notes](SOURCE_CHECKPOINT_NOTES.md).

The ignored `backups/v9-20261210/worktree.zip` preserves 6,135 non-ignored files, with a SHA-256 manifest and tracked/staged binary patches. ZIP CRC verification found no corrupt entry. Private environment/runtime files were identified using metadata only and excluded by Git ignore rules. No credentials were requested in chat or loaded from private application environment files.

Host versions: Python 3.14.6, Node 24.14.1, npm 11.11.0, Git 2.53.0.windows.2, Docker engine 29.6.2. The owned database server is PostgreSQL 16.15 and Redis executable is 7.4.10. Docker Desktop was initially stopped and was started; only independently labelled owned synthetic PG/Redis containers were reused. No existing container/data replacement occurred.

## C. Neon backend verification

The shared SQLAlchemy/asyncpg TLS adapter, direct migration selection, bounded timeouts, session lock and transaction-local pooler settings were executed in offline configuration/local PostgreSQL tests. These are preparation evidence, not hosted connectivity proof. Direct/pooled hosted connections, real TLS negotiation, provider grants, actual PgBouncer behavior, hosted migrations, suspend/wake, provider usage and hosted restore remain blocked.

Fresh post-fix local rehearsal applied 55 migrations through `0062_unknown_cost_evidence`. Local vector 0.8.7 is present. The restricted-login smoke passed 17 child checks plus two preservation checks against the exact rebuilt working-source image; ORM DML was rolled back, DDL/temp/revision writes/escalation/catalog access denied, and temporary role/private environment/container removed. This does not certify every table privilege or database tenant RLS.

## D. Architecture

The inspected database path remains Next.js -> FastAPI -> SQLAlchemy/asyncpg -> PostgreSQL, with Redis and Celery preserved. Neon is a hosting destination selected by server configuration. Migrations use a separate direct connection purpose; the runtime image does not receive the migration role in the optional Neon Compose configuration. No architecture replacement was introduced.

The six-line normalizer correction feeds the existing TLS adapter, migration selector and actual engine URL, keeping provider detection consistent. A full architecture/dependency audit is deferred by the prerequisite gate.

## E. Feature inventory

The current machine-readable [verification matrix](VERIFICATION_MATRIX.csv) inventories 23 prerequisite capabilities. This is not an exhaustive product feature/function inventory. Historical V7 inventories were preserved and not relabelled as current operational proof. Product routes, controls, services and all-feature coverage remain deferred.

## F. Defect register

[V9-NEON-001](BUG_REGISTER.csv): P1 SECURITY_DEFECT / CONFIGURATION_DEFECT in `normalize_database_url`. Root cause: raw `.neon.tech` suffix matching without canonicalizing an absolute DNS name. Change: lowercase and remove the terminal DNS dot for Neon endpoints before downstream checks. Regression: four endpoint-boundary tests fail before and pass afterward, alongside existing database/lock/safety tests. No observed hosted exploit or real TLS handshake is claimed.

V9-TEST-001 remains OPEN: a financial test creates an unsupported finance tenant membership, then expects settlement-validation HTTP 400. Existing auth rejects that membership first with 403 INVALID_ORGANIZATION_ROLE. Both current and preserved original-normalizer runs reproduce it. No authorization guard was weakened or unrelated financial fixture rewritten. See [failure/warning review](FAILURE_AND_WARNING_REVIEW.md).

## G. Code changes

- [validated_settings.py](../../../apps/api/app/common/config/validated_settings.py): six added lines for central Neon hostname normalization.
- [test_neon_endpoint_boundaries.py](../../../apps/api/tests/test_neon_endpoint_boundaries.py): four new network-free regressions.
- [v9_neon_runtime.py](../../../scripts/audit/v9_neon_runtime.py): reproducible manifest-verified working-tree API startup/HTTP smoke using the existing owned runtime helper.
- New scoped reports and uniquely labelled evidence. No existing migrations, schema/defaults, product gates or founder hunks changed by V9.

Rollback is limited to these new normalizer lines/test/tool, preserving pre-existing work. No database rollback is needed. See [change log](CHANGELOG.md). No commit, push or deployment occurred. The rebuilt image reports Python 3.11.18, matches all 99 runtime lockfile pins, and passes pip check on network none; its probe container was removed.

## H. Google Chrome

**NOT TESTED in V9.** The general frontend/Chrome audit is deferred under the explicit Neon-first gate and the user's follow-up selection. Chrome availability/version was not asserted. Historical Chrome results are not current V9 passes.

## I. Backend

The production Dockerfile built 1,148 verified working-tree files into image `sha256:6704e9bef5abde5e5419ecb114f1bbfdba278b1fb1c996ca466b61aa117e300e`. This is a local dirty-working-tree image, not a committed release artifact or production deployment.

Actual default-entrypoint API startup with owned PostgreSQL/Redis passed nine HTTP checks: liveness/readiness 200, five exact preview exclusions 503 `FEATURE_OUTSIDE_ACTIVE_SURFACE`, and workspace/queue authentication 401. The API was nonroot, read-only and on an internal network; owned API/relay/network/private temporary files were removed afterward. These checks do not prove authenticated feature workflows. [Runtime evidence](api-runtime-20261210.json).

## J. Database

An additional forced-read-only application ORM probe against the restored clone passed 11 checks: database/head identity, tenant/broker relationships, Unicode name/array/JSON, NULL, timestamp and status. Its initial Unicode assertions failed because PowerShell sent expected literals as ASCII; the failure and diagnosis were retained, and explicit UTF-8 input produced the passing result without modifying database data. See [restored ORM evidence](restored-orm-final-20261210.json).

The current read-only catalog has **413 mapped tables / 414 database tables, zero missing mapped tables or columns**. It records **483 structural comparison operations + 543 database-only defaults = 1,026 combined entries**. These are review candidates, not 1,026 bugs. There are 23 separate textual-default differences; semantic default expressions were not evaluated.

Historical arithmetic is authenticated: 182 + 30 + 243 + 9 + 26 = 490; plus 543 = 1,033. Current arithmetic is 182 + 30 + 243 + 9 + 19 = 483; plus 543 = 1,026. Exact before/after preserved-column sets prove the seven-entry difference matches seven pre-existing ORM field mappings. All historical columns remain present; 19 are still database-only. No automatic reconciliation, removal of defaults or deletion of legacy columns was performed. [Reconciliation evidence](schema-reconciliation.json).

## K. Security

The demonstrated Neon configuration boundary was repaired without relaxing TLS. Tests retain certificate and hostname verification and deny plaintext Neon settings and pooled DDL. Test runners use explicit empty environment files, synthetic credentials and external Python DNS/socket denial; hosted targets were not contacted. The local role smoke proves selected least-privilege capabilities, not tenant RLS or complete hosted grant policy. Tracked credential-shape scan inspected 5,860 files with zero findings/unreadable files. Final closure scanned 74 V9 source/evidence files with zero credential/JWT-shape findings or unreadable files, verified 17 documentation links, and confirmed source preservation and owned cleanup. See [closure](closure.json).

## L. Recovery workflow

Actual HTTP smoke verified selected preview exclusions and authentication requirements. The consent/booking/worker/profile selection passed 41 test functions and 57 subtests, with no failures or skips. Full login/import/queue/review/visits/results/export workflows were not exercised in V9. Intentionally unavailable booking/providers/workers were not activated. No real customers, bookings, payments or external communications were used.

## M. Other features

Deferred by the Neon prerequisite. Running the existing full backend regression is a compatibility check for the shared configuration change, not a source-backed full feature audit or browser certification.

## N. Performance

Post-fix local rehearsal measured 100 sequential pool checkout + SELECT 1 + rollback/return samples: median **4.758 ms**, p95 **6.524 ms**, zero errors. A fresh migration took **47.433 s** and restore **10.922 s**. Actual API startup-to-ready took **24.839 s** in one observation. These workloads differ and are not combined. No optimization benefit, production throughput, hosted cold-start or capacity claim is made.

## O. Accessibility and UX

Not tested; frontend and actual browser work are deferred. No visual/accessibility certification is inferred from API results.

## P. Background processing and integrations

Owned Redis connectivity passed actual readiness. Worker/Beat/live-provider startup remains restricted; no worker or external provider was started. The selected consent/booking/worker/profile gate regressions passed. Background processing correctness and real external integration availability remain unverified.

## Q. Build and CI/CD

Current-source API build passed with source hashes unchanged; temporary build context removed. Optional Neon Compose parsed using `--no-env-resolution --quiet` without private environment output. The full backend suite uses host Python 3.14.6 and installed test dependencies; it is not a full pinned Linux/Python 3.11 test certification. The rebuilt Python 3.11 image has separate dependency, role and actual startup evidence. The full backend command is `python -m pytest -v -n 2 --dist loadfile --tb=short --timeout=60 --junitxml=<V9 evidence path>` under a credential-free guarded environment; result **FAIL: 3,981 passed, 1 failed, 53 skipped, 30 warnings**. Source hashes stayed unchanged and owned process cleanup passed. The run completed in 2,829.54 pytest seconds (2,837.55 with runner overhead). The original-normalizer reproduction confirms the financial role/test mismatch is unrelated to the Neon fix. Frontend build/lint/type checks and broader CI certification are deferred. One existing Alembic `path_separator` deprecation warning occurred in the focused selection. Full-run warnings also include aiosqlite callback to a closed event loop, dependency deprecations, test marker warnings and a deliberately wrong-algorithm JWT test key-length warning. The SQLite cleanup warning needs isolation; none were suppressed for V9. All warnings and 53 exact skip reasons are retained in FAILURE_AND_WARNING_REVIEW.md and SKIPPED_TESTS.csv.

## R. Verification matrix and evidence

See [matrix](VERIFICATION_MATRIX.csv), [execution ledger](EXECUTION_LEDGER.md), [test results](TEST_RESULTS.md) and the unique `v9-*20261210` artifacts under `docs/neon/evidence` / `docs/launch/evidence`. Overlapping selections are never added as a unique-test total. Initial skipped tests remain explicitly skipped, not passed. An initial API-smoke invocation's source-kind assertion failed before any allocation; retained [failure record](api-runtime-invocation-before-20261210.json). The corrected reproducible invocation then passed.

## S. Remaining issues

1. Hosted Neon identity/configuration/authorization/usage limit unavailable.
2. Exact schema/default/constraint/index contract review incomplete; no destructive reconciliation is justified.
3. Full backend regression fails V9-TEST-001; reconcile the financial fixture/canonical-role contract during the deferred audit. The separate selected safety regressions passed. The SQLite thread/closed-loop warning remains an unisolated test-infrastructure observation (V9-OBS-001).
4. Full frontend, Chrome, complete feature/function/control inventory, all workflows, accessibility, broader security and CI audit deferred.
5. Local restore proves neither offsite recovery nor Neon provider disaster recovery.

## T. Founder actions required

An authorized administrator must provision an approved disposable synthetic Neon target and Git-ignored configuration/authorization records, with project/branch/database/role identity and usage ceiling, then provide their **paths only**. Credentials must not be pasted into chat. No further approval is requested for completed local work. Production cutover, real-data use and commercial launch require separate authorization.

## U. Independent readiness verdicts

| Area | V9 verdict |
| --- | --- |
| Local API runtime | PASS for nine startup/HTTP boundary checks only |
| Frontend | NOT TESTED |
| Backend | Focused checks pass; full suite FAILS one financial role/test mismatch, 53 skips |
| Architecture | Existing architecture preserved; complete audit deferred |
| Local database | Fresh migrations / selected integrity / recovery pass; exact semantic schema contract unresolved |
| Hosted Neon | BLOCKED |
| Security | One configuration defect repaired; full security/tenant coverage unverified |
| Feature correctness | Full inventory/verification deferred |
| Browser workflows | NOT TESTED |
| Recovery | Selected boundary checks only; full workflow deferred |
| Backup/restore | PASS for 414-table local synthetic restore; hosted/offsite blocked |
| CI/CD | Local API build/Compose validation pass; full CI certification unverified |
| Production authorization | NOT GRANTED |
| Commercial authorization | NOT GRANTED |

This is a scoped prerequisite report. The overall V9 audit remains incomplete behind the hosted Neon gate.
