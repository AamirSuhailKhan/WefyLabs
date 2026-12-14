# WefyLabs V11 engineering report

**Latest verification, 13 December 2026.** The [reliability report](reliability/REPORT.md) supersedes earlier packaging and test results. The final serial backend passed 3,986 with 53 skips and 25 warnings. The same 4,039 cases under grouped parallel execution had one timeout. Both npm audits reported zero findings. Windows standalone packaging passed along with 157 specs, 112 Recovery browser checks and 15 SQL checks. Parallel timing and a delayed SQLite warning remain open. Hosted Neon is blocked.

**Earlier 13 December 2026 update.** The [commission and packaging continuation](continuation/REPORT.md) supersedes the counts below. The updated serial run passed 3,986 tests with 53 skips, 25 warnings and zero failures. The frontend passed 157 specs. Recovery passed 112 Chrome checks and 15 SQL checks. The Linux standalone image served the login page and 17 assets. Parallel stability, Windows packaging and hosted Neon remain unresolved. Release gates are unchanged.

## Original baseline

12 December 2026, Asia/Calcutta. Local synthetic scope. [Ledger](EXECUTION_LEDGER.md) | [Issue register](DIFFICULT_PROBLEM_REGISTER.csv) | [Checkpoint](checkpoint.json) | [Source changes](changed-source.json)

## A. Executive technical verdict

The [full serial backend run](../../launch/evidence/v11-backend-serial.json) passed with 3,985 passed, 53 skipped and 25 warnings. Both parallel runs failed. The latest Chrome journey passed 112 browser checks and 15 SQL checks. Hosted Neon and general release acceptance remain blocked. The largest unresolved questions are historical financial evidence, complete tenant ownership across domains and database contract drift.

## B. Difficult problems discovered

Highest impact findings were false provider confirmation, foreign parent references and negative deductions. Next came receipt races, conflicting retries and unavailable shared locks. The [register](DIFFICULT_PROBLEM_REGISTER.csv) distinguishes evidence, assumptions and residual risk.

## C. Difficult problems solved

A synthetic provider claim reached HTTP 200 without provider evidence. The human settlement entry point now rejects it before mutation. A foreign lead and negative deduction both failed their initial negative tests. Deal creation now scopes lead and property and locks them for the transaction. Recording validates deductions and automatic splits. Retries check committed evidence. Redis strict acquisition denies a missing client. See [deal tests](../../neon/evidence/v11-deals.xml), [competing sessions](../../neon/evidence/v11-pg-deals.xml) and the ledger.

## D. Architecture before and after

Next.js, FastAPI, SQLAlchemy/asyncpg, PostgreSQL, Redis and Celery remain in place. The financial service owns transactional validation. HTTP authentication owns role admission. Preview policy still excludes the general deal service. No new platform, table, applied migration or public endpoint.

## E. Backend engineering

The service shares its session across business, revenue, audit and outbox writes. An injected exception before outbox insertion followed by rollback left the receipt pending. The tests make no guarantee about external execution or interrupted commits.

## F. Database engineering

[Read-only catalog](../../launch/evidence/v11-schema.json) found 413 mapped tables, 414 database tables and no missing mapped columns or tables. The [review matrix](DATABASE_SCHEMA_CONTRACT.csv) records 483 structural operations, 543 database-only defaults and 23 separate textual differences. All 19 remaining legacy columns were preserved. Writer-level semantic review is incomplete.

[Migration and restore](../../neon/evidence/v11-rehearsal-result.json) applied 55 revisions through 0062_unknown_cost_evidence in 90.31 s. Restore took 33.34 s. All 414 table counts and content hashes matched, as did constraints after deparser normalization, extensions and sequence inventory. [Additional comparison](../../neon/evidence/v11-catalog-parity.json) matched 2,240 indexes and 114 functions in public. No noninternal triggers, ordinary views or policies were returned by the selected queries. Dump checksum verified. Source and restore retained. A separate disposable child clone hosted the transaction drills. No offsite recovery, point-in-time objective, full service recovery time or operator rehearsal is certified.

## G. Hosted Neon

HOSTED_NEON_ACCESS_BLOCKED. No approved disposable project, branch, database, role details or usage ceiling. No hosted connection, grants, pooler, migration, wake time, cost or restore evidence. The [official Neon plan table](https://neon.com/docs/introduction/plans) reviewed on 12 December lists Free limits of 100 CU-hours per project, 1 GB storage per project and 5 GB public transfer per project, with suspension after five idle minutes. No specific account allowance was verified.

## H. Concurrency and distributed consistency

Distinct PostgreSQL sessions with preloaded state converged on one settlement. A competing reference on different deals allowed one winner. Concurrent commission creation returned one ID and left one audit entry and one outbox event. These guarantees depend on the participating service writers and READ COMMITTED. Raw writers, key reuse after reversals and ambiguous external outcomes need separate review.

## I. Authentication and tenant isolation

Unsupported finance membership returned 403. An admin reached validation. An ordinary agent could not approve a reviewed receipt. Explicit lead and listing ownership prevails over a matching broker. Legacy unassigned records require the same broker. These are application-level checks. They establish neither RLS nor exhaustive historical ownership.

## J. Financial correctness

Negative deductions and inconsistent generated splits are rejected. A net amount of zero survives JSON serialization. Gross cannot substitute for net on replay. The service recovers recorded provenance and checks actor, amount, mode, reference and evidence. Legacy rows may lack full request metadata. Manual notes and URLs remain human attestations. Historical receipts, custom split formats, refunds, subscription and reporting semantics require further review.

## K. Workflow architecture

The Recovery journey used provisioned synthetic login, explicit workspace selection, import validation, duplicate reconciliation, identical and changed replay, queue and detail, draft and pause, simulated visits, corrections, results, exports and logout. SQL independently checked consent, outbound queues, audit and simulated evidence. Booking stayed unavailable with 503 RECOVERY_BOOKING_UNAVAILABLE. No real contact, booking or payment occurred.

## L. AI and background processing

[Preview checks](../../neon/evidence/v11-preview.xml) cover worker denial, consent and import boundaries. Redis token ownership was exercised after forced expiry. No worker, Beat or live model/provider was activated. AI cost reconciliation, interruption recovery and task-by-task delivery correctness remain unverified.

## M. Security

No additional privileges or provider capabilities were granted. No production data, hosted credentials or production services used. This is scoped verification of owned synthetic workflows. It does not certify every security boundary.

## N. Performance and scalability

[Paired service measurements](replay-cost.json) used one connection, a rolled-back receipt, a fresh session per call, two warmups and 30 alternating samples per version. Service replay median / p95 / max in ms was 65.85 / 303.30 / 400.31 before and 72.49 / 275.94 / 1786.89 after, zero errors. Browser activity overlapped. No speedup or capacity conclusion. Separately 100 sequential local pool checks recorded 9.946 ms median, 11.405 ms p95 and zero errors. Production sizing needs isolated concurrency, CPU, memory, pool demand and hosted measurements.

## O. Google Chrome

[First Chrome journey](../../launch/evidence/v11-chrome-invocation.json) passed 112 checks and 15 SQL checks on Chrome 158.0.8127.108. One intermediate retry missed the API readiness deadline. The [current image journey](../../launch/evidence/v11-deals-chrome-invocation.json) subsequently passed all [112 browser and 15 SQL checks](CHROME_VERIFICATION.csv) with cleanup verified. Frontend type checking, lint, 155 specs and build exited successfully. There were 22 lint warnings and a Windows EPERM warning copying a traced node_modules symlink. The harness used installed dependencies and next start. A self-contained standalone distribution remains unverified.

## P. Testing infrastructure

The [initial pinned run](../../launch/evidence/v11-backend.json) had 3,982 passed, one timeout, 53 skipped and 28 warnings. The isolated financial selection passed seven on Python 3.11.18. [Sprint cleanup checks](../../neon/evidence/v11-sqlite-after.xml) passed 31 tests after fixing an open pooled SQLite connection. The specific late callback in V9 remains unattributed. The [updated two-worker run](../../launch/evidence/v11-backend-final.json) had 3,980 passed, three failures, two setup errors, 53 skipped and 28 warnings. Five timeout traces plus the earlier OpenAPI case [passed serially](../../launch/evidence/v11-timeouts.json) on the same application and test manifest, under the original 45-second limit. The full serial run subsequently completed in 4,131.52 seconds with zero failures or errors and no closed-loop warning. [All 53 skip reasons](SKIPPED_TESTS.csv) are retained. The two-worker run, focused replay and serial run have identical 1,456-file source manifests. The exact cause of the timing variation remains open. See [closure](closure.json).

## Q. Code changes

[Source manifest](changed-source.json) lists each added and edited implementation, fixture, runner and probe. No removed files. Original founder edits and untracked evidence were preserved. The ignored archive and patches are in backups/v11. No commit, push or deployment.

## R. Architectural decisions

[Decision notes](EXECUTION_LEDGER.md) explain tenant filters, parent and commission row locks, transaction-scoped reference locking, retained audit evidence and denial on unavailable required shared locks. A global uniqueness change would require prior historical and disputed-payment policy review. Automatic schema reconciliation would risk losing legacy information.

## S. Remaining difficult problems

Review historical commercial ownership and provider-marked receipts, direct SQL writers, cross-operation idempotency and ambiguous outcomes. Reconcile schema candidates against actual consumers. Finish the complete role, feature, task and browser matrix, inspect AI and usage invariants, and repeat recovery with restricted runtime credentials. No exhaustive V10 artifact was found in the audit directories.

## T. Acceptance matrix

| Area | Verdict |
| --- | --- |
| Pinned backend, serial | PASS with 53 skips and 25 warnings |
| Pinned backend, two workers | FAIL with three failures and two setup errors on the latest run |
| Local migration, synthetic restore and parity | PASS within selected comparisons |
| Financial and tenant boundaries | PASS on named regressions |
| PostgreSQL contention, rollback and Redis expiry | PASS on named scenarios |
| Frontend and Chrome | PASS for selected flows with packaging caveat |
| Full schema semantics, broad integration and CI | INCOMPLETE |
| Live providers, workers and actual delivery | NOT TESTED, activation restricted |
| Neon and offsite recovery | BLOCKED |

## U. Founder decisions

An eligible administrator must provide an approved disposable Neon target, identity and budget through Git-ignored configuration and authorization records. Share paths only. Separate authorization remains necessary for production, customer data and commercial launch.

## V. Final readiness

Local engineering is partial. Hosted Neon is blocked. Synthetic staging and operator readiness remain uncertified. Production and commercial launch are unauthorized. L0 RED / L1 BLOCKED / L2 EXTERNAL_BLOCKED.
