# V6 quality gates

L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. Local tests are not production verification. Updated 8 November 2026. Owner: V6 engineering. Source head: ba7dde19d55b1c0b54bb0d411de33d8e048a7f05; working increment is not committed yet. New evidence records also include a source hash.

| Gate | Scope | Evidence state | Gate | Actual result / command | Artifact | Residual risk / next proof |
|---|---|---|---|---|---|---|
| G01 | Workspace/source | TEST_VERIFIED | PASS | git status / rev-parse; ba7dde1 and working increment | [WORKLOG.md](WORKLOG.md) | Unrelated settings/audit files preserved; current source hashes added to new runs |
| G02 | Tenant/role boundaries | PARTIAL | OPEN | 37 V6 synthetic regressions pass, real JWT HTTP and PostgreSQL where named | [evidence/v6-communication-checkpoint.json](evidence/v6-communication-checkpoint.json) | Only named matching/inventory/compliance/calendar/contact surfaces; whole API matrix remains |
| G03 | Hard filters/FX | TEST_VERIFIED | PASS scoped | Strict eligibility and dated/missing/stale FX cases pass | [evidence/p0-calendar-membership-postgres.json](evidence/p0-calendar-membership-postgres.json) | No market/provider FX feed live verified; other recommendation engine contracts pending |
| G04 | Security/erasure truth | TEST_VERIFIED | PASS scoped | UNKNOWN certifications and PARTIAL erasure assertions pass | [evidence/v6-communication-checkpoint.json](evidence/v6-communication-checkpoint.json) | Complete erasure across linked records/providers remains open |
| G05 | All-path STOP/consent | PARTIAL | OPEN | Signed STOP, queued manual suppression, claim-gap STOP and restart pass | [evidence/send-fence-crash-v2.json](evidence/send-fence-crash-v2.json) | Remaining legacy send/notification entry points and policy adapters require audit |
| G06 | Provider/receipt contracts | PARTIAL | OPEN | Missing IDs/timeouts conservative; tenant/provider receipt binding tested | [evidence/provider-outcomes.json](evidence/provider-outcomes.json) | Latest broader suite in progress; live provider verification external |
| G07 | PostgreSQL migrations/parity | PARTIAL | OPEN | Fresh pgvector PostgreSQL16 migrated to0059;410model tables | [evidence/postgres-schema.json](evidence/postgres-schema.json) | 493schema differences; defaults not compared |
| G08 | Visit/unit races | PARTIAL | OPEN | Separate PG connections prove single calendar hold winner | [evidence/calendar-after-v2.json](evidence/calendar-after-v2.json) | Unit reservations and full booking lifecycle still require proof |
| G09 | Entitlements/quotas | UNKNOWN | OPEN | Not currently verified | [TASKS.csv](TASKS.csv) | Billing truth, reservations and caps |
| G10 | Outcome evidence | PARTIAL | OPEN | Booking labels do not assert buyer confirmation; no-show disabled | [evidence/calendar-boundary-after.json](evidence/calendar-boundary-after.json) | Independent buyer attendance and honest cohort report |
| G11 | Frontend/browser workflow | UNKNOWN | OPEN | V5 frontend baseline is historical only | [TASKS.csv](TASKS.csv) | Current browser/API/worker/PG E2E and typecheck/lint/build |
| G12 | Honest controls/metrics | PARTIAL | OPEN | Disabled Telegram/copilot/legacy sends return no fake IDs | [WORKLOG.md](WORKLOG.md) | Four screens, metrics and unfinished capability hiding |
| G13 | Import/export/privacy | PARTIAL | OPEN | Local erasure suppression tested | [TASKS.csv](TASKS.csv) | Permissioned reversible import/export and linked erasure |
| G14 | Mobile/accessibility | UNKNOWN | OPEN | Not currently verified | [TASKS.csv](TASKS.csv) | Responsive keyboard/a11y checks |
| G15 | Restore/rollback | UNKNOWN | OPEN | Not currently executed | [TASKS.csv](TASKS.csv) | Disposable backup/restore and rollback drills |
| G16 | Security/dependencies | PARTIAL | OPEN | Named P0 repairs; scoped F lint passes | [WORKLOG.md](WORKLOG.md) | Full current suite/security scan and shipping route scope |
| G17 | Repeatable setup | PARTIAL | OPEN | Owned loopback PG/Redis bootstrap; pinned vector image | [../..//scripts/launch/local_services.py](../..//scripts/launch/local_services.py) | Clean clone/setup rehearsal and schema parity |
| G18 | Usage/cost economics | UNKNOWN | OPEN | No measured customer/provider usage | [TASKS.csv](TASKS.csv) | Synthetic quotas and explicit scenario assumptions |
| G19 | Rights/legal/provider readiness | EXTERNAL_BLOCKED | BLOCKED | No authorization/credentials/counsel proof | [BLOCKERS.md](BLOCKERS.md) | Real permissions, provider acceptance, selected-market legal review |
| G20 | Live launch | EXTERNAL_BLOCKED | BLOCKED | No deployment/customer contact/payment authorized | [BLOCKERS.md](BLOCKERS.md) | Separate explicit authorization after independent local work |

Latest matching milestone:52V6 tests on PostgreSQL and50existing related tests pass.0059 nullable evidence bootstrap/roundtrip verified; NULL evidence downgrade is refused. Inventory widget aliases now use canonical ranking. Durable human approval and the end-to-end workflow remain open; L0 stays RED.

Current approval milestone:69V6 PostgreSQL regressions pass (approval-final-postgres.json), including17review/queue lifecycle tests. Full frozen backend baseline3744passed/132failed/6errors/44skipped is RED; initial shared-fixture correction108passed/5failed. Four-screen/API/worker/Redis scenario remains open. Source identity is embedded in each evidence JSON.

Final direct-argument/worker provider-field boundary check:70V6 PostgreSQL tests pass (approval-final-boundary-postgres.json), including18approval lifecycle tests. Direct custom body substitution is blocked; worker provider subject/template fields derive from the persisted review.

Recovery increment:91V6 PG tests and113related existing tests pass.0060 visit evidence migration/empty guarded roundtrip executed;412model tables,493legacy schema differences. Frozen frontend typecheck/130specs/lint/build pass at recorded sourcehash; browser/worker/Redis E2E is still OPEN. Buyer reports are self-report, simulated evidence excluded; independent attendance remains UNKNOWN. L0 remains RED.
