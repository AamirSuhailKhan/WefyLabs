# Full regression failure and warnings

The full host backend run is **FAIL**, exit 1: **3,981 passed / 1 failed / 53 skipped / 30 warnings**, 4,035 collected and physical JUnit testcase elements. It took 2,829.54 seconds in pytest (2,837.55 seconds including runner overhead). Current source hashes are unchanged; owned process cleanup passed. Never relabel this as a green full suite.

## V9-TEST-001: financial role/test contract mismatch

`apps/api/tests/test_phase9_3_financial_integrity.py:858` expects HTTP 400 when a broker with a `finance` membership self-asserts provider-confirmed settlement. `app/dependencies.py:120` accepts OWNER/ADMIN/MANAGER/AGENT/VIEWER only; `_normalize_tenant_role` returns 403 INVALID_ORGANIZATION_ROLE before the settlement handler executes. The legacy settlement service separately lists finance among financial reviewers. This is a role/test contract mismatch; it is not evidence of unauthorized settlement success.

The exact test fails in isolation with the current code (`docs/neon/evidence/v9-financial-failure-isolated-20261210.*`) and with the original normalizer loaded from the preserved archive only in child memory (`financial-original-normalizer-20261210.*`). An assertion first confirms the original normalizer behavior is active. The instrumented denial is INVALID_ORGANIZATION_ROLE. No source or permission policy changed for this diagnostic, and no hosted URL was used.

Status: **OPEN / DEFERRED BY NEON-FIRST SCOPE**. Reconcile the financial fixture with approved canonical reviewer roles and retain unknown-role rejection during the later authorized general audit. Do not add a privileged finance role or change the guard just to obtain passing results. General feature auditing is gated; the user selected Neon preparation with hosted access pending. The Neon fix is independently verified, while the full suite remains failed.

## V9-OBS-001: SQLite thread/loop cleanup warning

One PytestUnhandledThreadExceptionWarning appeared during `test_global_infrastructure.py::TestConsentService::test_get_consent_status_unknown_when_no_record`: an aiosqlite worker calls a closed event loop while returning a result. Root cause/caller attribution is not established by the warning alone; it may be a prior test's delayed cleanup. Status: **OBSERVED / NEEDS ISOLATED INVESTIGATION** in the later test-infrastructure audit. It is not suppressed or counted as an application fix.

The remaining warnings include existing Alembic path_separator and Starlette/httpx/HTTP422 deprecations, Python 3.14 Google SDK typing deprecation, an unregistered pytest unit mark, an asyncio mark on a synchronous guardrail test, and an InsecureKeyLengthWarning in a deliberately wrong-JWT-algorithm test. These do not establish production credential weakness or a Neon defect. All 30 remain in the full log.

## Skips

All 53 exact testcase names and reasons are in SKIPPED_TESTS.csv. Reasons include dedicated PostgreSQL/row-lock/vector/rehearsal environments, explicit worker/ClamAV opt-ins, Redis unavailable in the intentionally credential-free full-suite environment, and two live-model tests intentionally not authorized. Two skipped cases passed separately under the owned PostgreSQL selection. A separately passing capability does not convert a skipped full-suite testcase into a pass. No live-provider or worker gate was enabled to eliminate skips.
