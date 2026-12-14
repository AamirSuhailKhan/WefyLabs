# V9 execution results

All dates are 10 December 2026 (Asia/Calcutta). The source is the actual dirty worktree at HEAD d264e9bfa9c8a7fa3c8e50bf3e20d9b66ddae5e7, not an isolated clean release. Runners record source manifests, runtime, deadline, exit status and owned cleanup in uniquely labelled JSON. Test children receive no private application env file. External Python socket and DNS calls are blocked by the inherited guard; native subprocess I/O is not universally sandboxed. The API/role/image probes additionally use owned internal or network-none Docker networking.

| Execution | Observed result | Evidence |
| --- | --- | --- |
| Initial database/migration/safety baseline | 57 passed, 6 skipped; 2 Alembic deprecation warnings | docs/neon/evidence/v9-neon-baseline-20261210.{json,xml,log} |
| Local PostgreSQL baseline | 56 passed, 0 skips; 1 Alembic deprecation warning | docs/neon/evidence/v9-neon-postgres-20261210.{json,xml,log} |
| New absolute-host regressions before fix | 4 failed, 0 skips, expected reproduction | docs/neon/evidence/v9-neon-host-before-20261210.{json,xml,log} |
| Post-fix combined local PostgreSQL selection | 60 passed, 0 skips; 1 Alembic deprecation warning | docs/neon/evidence/v9-neon-host-after-20261210.{json,xml,log} |
| Preview contract gates | 41 test functions passed plus 57 subtests; 0 failures/skips | docs/neon/evidence/v9-neon-preview-gates-20261210.{json,xml,log} |
| Fresh post-fix migration and restore | PASS: 55 revisions; 414 tables match counts/hashes/constraints/extensions; vector 0.8.7 | docs/neon/evidence/v9-local-final-20261210-{result,integrity,process}.json |
| Initial restored ORM probe | Failed 3 Unicode checks because PowerShell sent expected literals as ASCII; no database mutation | restored-orm-20261210.json; restored-orm-encoding-diagnosis.json |
| Corrected restored ORM probe | PASS: 11 forced-read-only checks through actual application session/ORM/driver; UTF-8 input | restored-orm-final-20261210.json |
| Current schema catalog | COMPLETED_READ_ONLY: 413 ORM / 414 DB tables; no missing mapped tables/columns; 483 structural comparisons | docs/launch/evidence/v9-neon-schema-20261210*.json |
| Current production Dockerfile build | PASS: 1148 current source files; nonroot; context removed | docs/launch/evidence/v9-neon-api-build-20261210.json |
| Image dependencies | PASS: Python 3.11.18, all 99 pins match, pip check exit 0, network none, owned cleanup | image-dependencies-20261210.json |
| Restricted role | PASS: 17 child capability checks + 2 preservation checks; owned cleanup complete | docs/neon/evidence/v9-neon-role-20261210.json |
| Actual API startup | PASS: 9 HTTP checks; source hashes unchanged; cleanup complete | api-runtime-20261210.json |
| Optional Neon Compose | PASS: config --no-env-resolution --quiet, exit 0 | Execution ledger / tool invocation |
| Full backend compatibility suite | FAIL: 3981 passed, 1 failed, 53 skipped, 30 warnings; unchanged source and cleanup verified | backend-full-20261210.{json,log,xml} |

Selections overlap; do not add them into a unique-test total. Pytest 9 reports 98 suite-level JUnit tests for the preview run, but there are 41 actual testcase elements and 57 subtests. This report preserves that distinction.

Initial baseline skips: two tests require the owned real PostgreSQL runner and were subsequently run in the PostgreSQL selection. Four bootstrap tests require the distinct dedicated local acceptance database (127.0.0.1:55432 / wefylabs_master_test). That database was not configured or impersonated. The fresh Alembic clone rehearsal is separate migration evidence; it is not a passing result for those skipped tests.

Reproduction commands (from repository root):

```powershell
python scripts/neon/verify.py --label <fresh-label> --max-seconds 180 apps/api/tests/test_neon_endpoint_boundaries.py
python scripts/neon/verify.py --label <fresh-label> --postgres --max-seconds 300 apps/api/tests/test_neon_endpoint_boundaries.py apps/api/tests/test_neon_database.py apps/api/tests/test_migration_lock.py apps/api/tests/test_database_safety_guards.py
python scripts/neon/rehearse.py --label <fresh-label>
python scripts/research/v6_schema/inspect_schema.py --label <fresh-label>
python scripts/research/v6_runtime/build_shipping_image.py --working-tree --label <fresh-build-label> --max-seconds 600
python scripts/neon/verify_runtime_role.py --label <fresh-role-label> --build-label <fresh-build-label> --rehearsal-label <fresh-rehearsal-label>
python scripts/audit/v9_neon_runtime.py --build-label <fresh-build-label> --label <fresh-smoke-label>
docker compose -f compose.neon.yml config --no-env-resolution --quiet
```

Use fresh labels; existing evidence must not be overwritten. Prerequisite: Docker and the owned synthetic local services established by scripts/launch/local_services.py. Do not point these local harnesses at hosted Neon.

The full backend run uses python -m pytest -v -n 2 --dist loadfile --tb=short --timeout=60 with durable JUnit, explicit empty ENV_FILE, clean_environment() and an inherited sitecustomize socket/DNS guard. Its exact command/source/runtime are in backend-full-20261210.json. One-hour owned-process deadline; an incomplete/deadline result must never be counted as a pass.

Hosted direct/pooler/TLS/permissions/cold start/provider usage/restore and actual Chrome remain BLOCKED or NOT TESTED as documented in VERIFICATION_MATRIX.csv. No historical result is relabelled as a V9 pass.

Full regression failure/root-cause evidence and all skip reasons: FAILURE_AND_WARNING_REVIEW.md, full-regression-summary.json, SKIPPED_TESTS.csv. Isolated current and original-normalizer runs both reproduce the same finance-role failure. No unrelated policy/test edits were made.
