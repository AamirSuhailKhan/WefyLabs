# Executed tests and remaining failures

9 November 2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. Counts below are separate, overlapping suites; do not add them together. Evidence source hashes identify each tested increment.

| Scope | Actual result | Evidence | Limits |
|---|---|---|---|
| Complete frozen backend baseline |3744passed,132failed,6errors,44skipped,41warnings;1406.99seconds | [backend-current-full.xml](evidence/backend-current-full.xml), [failure index](evidence/backend-current-full-failures.json) | Earlier source; full current suite has not been rerun after all repairs. RED remains authoritative until that happens. |
| Current combined V6 regression suite |125passed,0failures/errors/skips;148.144seconds | [recovery-complete-current-postgres.json](evidence/recovery-complete-current-postgres.json) | Real local PostgreSQL; real JWT/HTTP where named; planner/time/provider doubles where specified; synthetic only. |
| Existing qualification suites |71passed | [qualification-existing-current.xml](evidence/qualification-existing-current.xml) | Frozen source, synthetic SQLite; real organization/member fixtures; no live models. |
| Existing intake/import suites |55passed | [intake-import-current.xml](evidence/intake-import-current.xml) | Earlier import increment; frozen synthetic source. |
| Approval/template policy |24passed | [template-policy-current.json](evidence/template-policy-current.json) | Exact review, old-policy denial/cancellation, known429retry, ambiguous no-repeat and persisted scheduling policy; provider/planner/time doubles. |
| Billing subscription lifecycle |8passed after7baseline failures | [subscription-period-before.json](evidence/subscription-period-before.json), [after](evidence/subscription-period-after.json) | Actual PostgreSQL subscriptions/periods; no catalog overwrite, gateway or payment. |
| Quota consumption |4passed after5baseline assertions failed | [entitlement-boundaries-before.json](evidence/entitlement-boundaries-before.json), [after](evidence/entitlement-boundaries-after.json) | Separate PostgreSQL connections prove one last-unit winner; primitive only, not all provider/AI pipeline enforcement. |
| Existing billing/sales subset |56passed,1failed in intermediate snapshot | [billing-sales-current.xml](evidence/billing-sales-current.xml) | The failure caught shell encoding loss in a new multilingual draft. Source corrected; that pair then passed. The later full subset rerun passes57tests. |
| Current existing billing/sales subset |57passed | [billing-sales-final-current.xml](evidence/billing-sales-final-current.xml) | Frozen current source; corrected multilingual output and stricter lifecycle/period checks. |
| Existing multilingual/known-price pair |2passed | [message-encoding-current.xml](evidence/message-encoding-current.xml) | Deterministic text/encoding checks, not native-language quality proof. |
| Current frontend checks |Typecheck,130specs,lint and production build pass | [recovery-final-ui.json](evidence/recovery-final-ui.json) | Latest timeout/cleanup edits included; existing warnings are not a clean broad-lint claim. |
| Production browser workflow |25checks passed;179.99seconds | [recovery-browser.json](evidence/recovery-browser.json) | Real API/PG/Redis/Celery; synthetic consent/reply/JWT and simulated ACCEPTED transport. No real delivery or independent attendance. |
| Automated accessibility |6rendered states;0violations/incomplete findings;320/375px overflow probes pass | [recovery-accessibility.json](evidence/recovery-accessibility.json) | axe-core4.14.0; manual/assistive-device checks still open. |
| Logical restore and actual service recovery |413table counts/content fingerprints match; clone transaction rollback passes; missing synthetic containers recovered from verified dump | [restore drill](evidence/restore-drill.json), [actual recovery](evidence/local-service-recovery.json) | Same local Docker engine; Redis started empty; later unbacked synthetic writes not restored. No offsite/production proof. |

## Reproduction commands

```powershell
python scripts/launch/run_tests.py --pattern 'test_v6_*.py' --label recovery-complete-current-postgres --postgres
python scripts/launch/run_pytest.py --label backend-current-full-rerun --workers 2
python scripts/launch/run_web_checks.py --label recovery-final-ui typecheck test lint build
python scripts/launch/local_demo.py --mode launch --production
node scripts/launch/browser_recovery.mjs
node scripts/launch/browser_accessibility.mjs
python scripts/launch/local_demo.py --mode stop
```

The root regression runner rejects non-testing/non-owned database configuration, clears inherited provider credentials and denies external Python sockets. The backend/frontend runners freeze source and exclude private environment files. Pytest source snapshots require new application modules to be staged so new code cannot be silently omitted. Runtime credentials and complete local logs are ignored; never print or commit them.

Known remaining release failures include the earlier full backend failures/setup errors,493schema differences with defaults unexamined, all-path quota reservation/release and AI/provider wiring, legacy send-path and privacy propagation coverage, unit/booking compensation races, load/latency, persistent-service restart/Redis durability, full accessibility, security/dependency review, operator packaging and external provider/legal/data-rights proofs. Passing focused tests does not close those gates.
