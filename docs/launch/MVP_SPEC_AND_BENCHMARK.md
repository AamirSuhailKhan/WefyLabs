# Supervised recovery MVP specification and benchmark

16 November 2026. The verified product slice helps a permitted brokerage operator reconcile dormant contacts, review a grounded follow-up, schedule a visit and inspect honest outcomes. The working rehearsal is local and synthetic. External identity-provider login, customer consent, provider delivery, calendar writes, independent attendance, paid usage and customer value are unverified.

## Operator journey

| Screen | User task and inputs | Accepted behavior | Failure and truth boundary |
|---|---|---|---|
| Recovery queue | Select workspace; inspect assigned contacts; preview CSV; attest source permission | Reconciled parsed/valid/invalid/duplicate/imported counts; stable import key; current tenant/role checks | No implicit outreach consent or inferred currency; invalid/oversized batch denied; foreign contacts absent |
| Lead/action review | Inspect current facts/consent; review exact draft; approve and queue | Persisted human reviewer, exact body/resource/policy binding and expiry; current worker checks; recorded receipts | Changed/stale/revoked review denied; ambiguous send stays unknown; simulation labelled; ACCEPTED is not delivery |
| Visits/evidence | Select eligible recorded inventory and canonical appointment; issue a purpose-bound response link; record evidence/correction | One-use hash-only guest capability; confirmation/attendance self-report; append-only corrections and disputes | Attendance before appointment denied; reschedule invalidates old evidence; forwarded links do not establish buyer identity or independent attendance |
| Results/trust | Choose inclusive UTC cohort dates; inspect denominators/unknowns; request aggregate CSV | Simulation excluded from real outcome counts; causal ROI not inferred; finite export unit reserved/settled; exact artifact replay | Agent export403; foreign resource404; absent/exhausted finite export allowance429; unknown cost/attendance remains unknown |

Current routes are `/dashboard/recovery`, `/dashboard/recovery/leads/{id}`, `/dashboard/recovery/visits` and `/dashboard/recovery/results`. API paths use `/api/v1`. API/worker behavior is implemented in canonical onboarding, sales-action, communication, recommendation and calendar modules; the recovery module adapts them rather than introducing another CRM state machine.

## Import and export contracts

The permissioned import accepts `raw_csv`, `filename`, `authorized_source=true`, a permission note of10through500characters and UUID `idempotency_key`. The parser bounds a batch to250rows and2MiB UTF-8 content. Preserve international contact formatting, explicit known currency and quoted comma-containing cells; unknown currency stays unknown. Preview all rows and reject the entire invalid commit. Import permission and marketing consent are separate records.

The exact synthetic CSV used by the browser rehearsal is:

```csv
name,phone,email,currency,budget_max,property_type,locations
Synthetic Browser Buyer,+12025550131,browser-buyer@example.invalid,INR,900000,apartment,Synthetic Harbour
```

`GET /recovery/results` accepts `start`/`end` dates with an inclusive window of at most366days. `GET /recovery/results.csv` also requires a UUID `Idempotency-Key` header and current owner/admin/manager permission. One finite `exports` unit means one generated, persisted aggregate CSV, bounded to100000characters; it does not certify download or imply a financial charge. Request identity binds tenant, actor, dates, format and unit. An exact retry returns stored bytes and settles at most once; changed identity conflicts409. A known generation failure releases unsubmitted capacity; uncertain artifact/settlement retains the submitted hold. The server returns no CSV until its quota settlement is acknowledged. PostgreSQL is required for durable export budgets.

The form retains the key for an unchanged failed request in the mounted screen. Persistence across navigation/reload remains a UX follow-up; a fresh deliberate request uses a new key and may consume another artifact unit. No automatic retry with a fresh key is implemented. All other HTTP/model/provider/export budgets remain under review.

## Evidence and measured baseline

| Acceptance scope | Observed result | Evidence and limits |
|---|---|---|
| Broad backend | Latest complete3885passed/2failed/44skipped; newer attempt incomplete | Newer worker crashes/internal scheduler error; two affected cases pass in isolation; no complete current-source green claim |
| V6 PostgreSQL |203passed/0failures/errors/skips;141.829seconds | [source-complete run](evidence/export-budget-source-complete-postgres.json); actual synthetic rows/JWT/HTTP with explicit planner/provider doubles where named |
| Export budget |8initial cases failed;10current cases included in203passing | Missing allowance, last-unit and same-key races, snapshot replay, changed key binding, role, validation and failure/reconciliation |
| Frontend |Typecheck,130specs,lint and production build pass | [frozen checks](evidence/export-budget-ui-final.json); no hosted deployment |
| Full local journey |26browser checks pass in132.92seconds | [rehearsal](evidence/recovery-browser.json); real Edge/API/PG/Redis/Celery, synthetic JWT/consent/reply and SIM ACCEPTED only |
| Automated accessibility |Six rendered states; zero violations/incomplete findings;320/375px probes | [axe evidence](evidence/recovery-accessibility.json); manual keyboard/screen-reader/zoom/valid guest form coverage remains incomplete |

Suite counts overlap and must not be added. These are scoped test durations, not production latency/load benchmarks. The browser waits for the actual synthetic appointment start; its duration includes that wait. No competitor task timing, real-user completion time, usability score, payment, renewal, willingness to pay, conversion lift or profitable margin has been measured. Competitive/vendor claims require separate dated primary-source research and actual task comparison.

## Release acceptance still open

Require an uninterrupted complete current-source suite, all-path authorization and spend enforcement, classified schema/default differences, import reversal, reservation expiry/commercial compensation, full worker recovery, manual accessibility/task testing and accountable operations. Retain the evidence limits in [release status](EXECUTIVE_RELEASE_STATUS.md), [security review](SECURITY_REVIEW.md) and [budget notes](UNIT_ECONOMICS_AND_LIMITS.md). A local supervised demonstration does not establish L1 operational readiness or L2 external authorization.
