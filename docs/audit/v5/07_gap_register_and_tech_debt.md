# Stage 7 — Gap register aur technical debt

## Bottom line

- **Production readiness: NOT READY. Supervised 14-day paid-pilot readiness: NOT READY.**
- Confirmed tenant read/write defects and hard-matching/currency defects take priority over features or branding.
- Top 30 engineering work items below include both reproduced defects and explicit verification gaps; they are not 30 proven vulnerabilities.
- Top 20 customer-impact priorities reuse those contracts and retain evidence status. No customer interviews or financial losses observed.
- Every effort estimate is an **ASSUMPTION**, depends on shared canonical contracts and review, and is not a promised schedule.
- Safe implementation remains scoped Stage 32 approval. No application changes, outbound calls or production actions authorized by this backlog.

## Priority, dependencies and readiness gates

Prioritize confidentiality/integrity and truthful eligibility first: ISSUE-001/002 tenant boundaries; ISSUE-003–007 hard constraints, FX and confidence/estimate semantics. ISSUE-008–012 are high-risk verification work, not demonstrated exploits. Resolve conflicting router selection before declaring all aliases safe. Passing tests of the newer engine do not protect legacy endpoints.

For a supervised pilot, require: confirmed P0 fixes with failing-before/passing-after tests; scoped import and access review; one usable four-screen workflow; honest outcome evidence; approved channel or explicit no-send mode; effective consent/retention terms; rollback/export and support owner; safe full baseline with triaged failures. Production additionally needs PostgreSQL bootstrap/race proof, Redis/task/retry/receipt verification, backup restore, dependency exposure review and incident/secret management. Docker and live-provider limitations must not be hidden behind SQLite/mocked test success.

## Top 30 engineering tasks

All task paths were checked to exist. `tech_debt_register.csv` and `issue_catalog.json` add effort ranges, acceptance, owner proposal, dependencies and cash-cost unknowns. Source and exact line/test evidence for reproduced findings remain in Stages 4/5 and the append-only finding register. Unknown tasks ask for specific verification before implementation; they do not assert a vulnerability merely from a missing keyword.

1. **ISSUE-001 [P0, BROKEN] Scope legacy property comparison to authenticated tenant** — `apps/api/app/modules/recommendation/service.py`. REPAIR; 1–2 assumed dev-days. Acceptance: Real A/B rows and JWT: all-foreign and mixed-ID comparisons reveal zero foreign fields; own authorized comparison remains functional; deleted/private rows respect visibility.
2. **ISSUE-002 [P0, BROKEN] Enforce price-book and unit parent ownership on entry writes** — `apps/api/app/modules/inventory/router.py`. REPAIR; 1–2 assumed dev-days. Acceptance: A valid A token adding to B book or referencing B unit gets 403/404 and DB remains unchanged; own draft book accepts valid entry.
3. **ISSUE-003 [P0, BROKEN] Keep no-match result empty after hard rejection** — `apps/api/app/modules/recommendation/service.py`. REPAIR; 1–2 assumed dev-days. Acceptance: All candidates exceed explicit hard constraints: zero returned items, reasons recorded; an eligible positive-control listing still returns.
4. **ISSUE-004 [P0, BROKEN] Reject unknown and stale FX instead of parity conversion** — `apps/api/app/modules/property_recommendation/currency_converter.py`. REPAIR; 1–2 assumed dev-days. Acceptance: Unknown source/target currency or expired/missing authoritative rate returns structured FX-unavailable, never 1: 1; dated supported conversion rounds deterministically.
5. **ISSUE-005 [P0, BROKEN] Fail closed when hard-filter FX conversion fails** — `apps/api/app/modules/property_recommendation/hard_filter.py`. REPAIR; 1–1 assumed dev-days. Acceptance: Injected FX failure for USD property and INR budget excludes property with explicit unavailable evidence; no raw magnitude fallback; supported same-currency case succeeds.
6. **ISSUE-006 [P0, BROKEN] Return true normalized currency and dated FX provenance** — `apps/api/app/modules/recommendation/service.py`. REPAIR; 1–2 assumed dev-days. Acceptance: INR listing result never labels original amount AED; normalized value references a dated approved rate; unavailable conversion stays null/error, not guessed.
7. **ISSUE-007 [P0, PARTIAL] Remove unsupported confidence and label heuristic risk** — `apps/api/app/modules/recommendation/service.py`. VERIFY/ACTIVATE; 1–2 assumed dev-days. Acceptance: No fixed 95% recommendation confidence exposed as calibrated; no-show heuristic labeled heuristic and unvalidated probability hidden; API and UI agree on evidence semantics.
8. **ISSUE-008 [P0, UNKNOWN] Verify legacy buyer-profile ownership and soft deletion** — `apps/api/app/modules/recommendation/buyer_profile/profile_builder.py`. VERIFY/ACTIVATE; 1–2 assumed dev-days. Acceptance: A cannot obtain/create/use B profile or deleted lead through any mounted recommendation alias; existing own/authorized-member legacy profile remains available.
9. **ISSUE-009 [P0, UNKNOWN] Verify project ownership before price-book creation** — `apps/api/app/modules/inventory/service.py`. VERIFY/ACTIVATE; 1–2 assumed dev-days. Acceptance: A cannot create book under B project or infer B version sequence; input date validated; all failure cases leave zero partial rows.
10. **ISSUE-010 [P0, UNKNOWN] Verify organization scope when superseding price books** — `apps/api/app/modules/inventory/service.py`. VERIFY/ACTIVATE; 1–2 assumed dev-days. Acceptance: Publishing A book changes only authorized A lineage; B book versions never mutate, including malformed cross-linked parent fixtures; rollback is atomic.
11. **ISSUE-011 [P0, UNKNOWN] Prove STOP suppression across queues and legacy sends** — `apps/api/app/modules/communication/automation_policy.py`. VERIFY/ACTIVATE; 2–4 assumed dev-days. Acceptance: Queue before STOP then execute every legacy/modular/task retry with fake providers: zero provider calls; status blocked; reply/takeover cancel pending execution atomically.
12. **ISSUE-012 [P0, UNKNOWN] Revalidate sold or stale inventory at action execution** — `apps/api/app/modules/communication/delivery_engine/real_delivery_engine.py`. VERIFY/ACTIVATE; 2–3 assumed dev-days. Acceptance: Sell/expire referenced unit after approval, before send: no availability pitch; report stale inventory and require reviewed replacement; no stale cache bypass.
13. **ISSUE-013 [P1, CODE_IMPLEMENTED] Resolve duplicate recommendation endpoint contracts** — `apps/api/app/main.py`. CONSOLIDATE; 2–3 assumed dev-days. Acceptance: Effective route inventory has one selected handler per public method/path; all existing client contracts tested; deprecated aliases deliberate and documented.
14. **ISSUE-014 [P1, UNKNOWN] Prove clean PostgreSQL migration and schema parity** — `apps/api/alembic/env.py`. VERIFY/ACTIVATE; 2–4 assumed dev-days. Acceptance: Brand-new local PostgreSQL DB upgrades to single head and expected tables; schema compare recorded; irreversible baseline rollback strategy is a restore plan, never falsely called downgrade-safe.
15. **ISSUE-015 [P1, UNKNOWN] Prove slot and unit hold races on PostgreSQL** — `apps/api/app/modules/calendar/booking_lock/lock_manager.py`. VERIFY/ACTIVATE; 2–4 assumed dev-days. Acceptance: Two simultaneous overlapping meeting/unit reservations admit exactly one winner; retry/expiry/cancellation safe; tenant cannot release another tenant's hold.
16. **ISSUE-016 [P2, BROKEN] Keep simulated Microsoft calendar capability unavailable** — `apps/api/app/modules/calendar/providers/microsoft_provider.py`. REPAIR; 1–2 assumed dev-days. Acceptance: Unconfigured Microsoft operations produce configuration-required or remain unreachable; no fabricated confirmed IDs/URLs; Google production path unchanged.
17. **ISSUE-017 [P0, UNKNOWN] Define canonical cash, commission and forecast states** — `apps/api/app/modules/revenue_intelligence/service_b09.py`. VERIFY/ACTIVATE; 2–4 assumed dev-days. Acceptance: Fixtures with booking, cancellation, refund, earned commission and received brokerage reconcile distinctly; unknown denominator is null; no property budget counted as cash.
18. **ISSUE-018 [P0, UNKNOWN] Reconcile both consent stores into one suppression contract** — `apps/api/app/modules/global_/consent/consent_service.py`. VERIFY/ACTIVATE; 2–4 assumed dev-days. Acceptance: Revocation through either legacy/global surface blocks every eligible send gate immediately; channel-purpose provenance preserved; retention/erasure and re-consent versioned.
19. **ISSUE-019 [P0, UNKNOWN] Verify receipt signature, replay and account-to-tenant binding** — `apps/api/app/modules/communication/canonical_service.py`. VERIFY/ACTIVATE; 2–3 assumed dev-days. Acceptance: Forged/unsigned/cross-account/replayed/out-of-order fake receipts cannot advance another tenant message or regress delivered state; duplicates acknowledge without duplicate effects.
20. **ISSUE-020 [P1, CODE_IMPLEMENTED] Reconcile all billing displays with database catalog** — `apps/api/app/routers/billing.py`. CONSOLIDATE; 2–3 assumed dev-days. Acceptance: Plan listing, checkout, legacy subscription and entitlement use same active effective currency/version; client amount tampering rejected; signed customer contracts preserved.
21. **ISSUE-021 [P1, UNKNOWN] Verify entitlement and billing tenant authorization** — `apps/api/app/modules/billing/services/razorpay_service.py`. VERIFY/ACTIVATE; 2–4 assumed dev-days. Acceptance: Own paid/test plan permits only entitled actions; expired plan and foreign order/refund fail; duplicate webhook has one ledger effect; no live gateway call.
22. **ISSUE-022 [P1, UNKNOWN] Verify outbound URL checks at actual integration call sites** — `apps/api/app/common/security/ssrf_protection.py`. VERIFY/ACTIVATE; 2–3 assumed dev-days. Acceptance: All user-configured outbound URLs reject private/metadata/loopback and redirect/DNS-rebinding targets at connection; DNS failure blocks; synthetic local transport only.
23. **ISSUE-023 [P1, UNKNOWN] Verify upload content, scan failure and file ownership** — `apps/api/app/modules/communication/media_handler/media_service.py`. VERIFY/ACTIVATE; 2–4 assumed dev-days. Acceptance: Polyglot/MIME mismatch/oversize/AV-unavailable fixtures fail according to policy; A cannot download B object; signed URL expiry and consent deletion tested.
24. **ISSUE-024 [P1, PARTIAL] Reserve durable tenant model and messaging budgets** — `apps/api/app/modules/ai_agent/safety/runtime_governor.py`. VERIFY/ACTIVATE; 3–5 assumed dev-days. Acceptance: Two workers competing for final budget unit permit one call; failures release/reconcile reservations; currency/model-specific dated prices and override audit provided.
25. **ISSUE-025 [P2, PARTIAL] Patch compatible frontend advisory dependency path** — `apps/web/package-lock.json`. VERIFY/ACTIVATE; 1–2 assumed dev-days. Acceptance: Review GHSA-g3hv-75 wg-m249 dependency exposure; compatible lock update removes advisory; typecheck/lint/spec/build pass without force-upgrading unrelated packages.
26. **ISSUE-026 [P0, UNKNOWN] Triage key-shaped fixtures without disclosing or validating keys** — `apps/api/smoke_test_ai_ocr.py`. VERIFY/ACTIVATE; 0.5–1 assumed dev-days. Acceptance: Owner determines whether four path/type candidates are real; real credentials revoked/rotated and safely replaced; no provider validation, leaked values or unapproved history rewrite.
27. **ISSUE-027 [P2, BROKEN] Triage backend Ruff gate by canonical customer impact** — `.github/workflows/ci.yml`. REPAIR; 2–5 assumed dev-days. Acceptance: Record baseline 23225 findings; group canonical code/tests/scratch and risky unused/shadowed definitions; small reviewed fixes preserve behavior; avoid mass unsafe fixes.
28. **ISSUE-028 [P2, UNKNOWN] Narrow four MVP screens and verify mobile/accessibility states** — `apps/web/src/app/dashboard`. VERIFY/ACTIVATE; 3–6 assumed dev-days. Acceptance: Owner queue, lead detail, visits and evidence/results have working controls, honest loading/error/empty/permissions states and keyboard/mobile task checks; unrelated routes stay dark.
29. **ISSUE-029 [P1, UNKNOWN] Verify scoped export, retention and erasure propagation** — `apps/api/app/infrastructure/security/tenant_guard.py`. VERIFY/ACTIVATE; 3–5 assumed dev-days. Acceptance: Authenticated user exports/erases only authorized records; legal hold and retention policy honored; downstream deletion receipts reconciled; no cross-tenant delete.
30. **ISSUE-030 [P1, UNKNOWN] Prove import reconciliation and reversible onboarding** — `apps/api/app/modules/onboarding/router.py`. VERIFY/ACTIVATE; 2–4 assumed dev-days. Acceptance: CSV dry-run shows row counts/field mapping/errors/consent provenance; replay is idempotent, unauthorized rows rejected and rollback restores imported changes with receipts.

## Top 20 customer-impact priorities

These are impact hypotheses derived from the engineering evidence, not reported customer complaints. Actual lost money, complaint frequency and willingness to pay remain `UNKNOWN` until interviews/authorized observations. Acceptance tests in the engineering list define how each priority exits.

| Rank | Task | Customer-impact gap | Class | Evidence status | Assumed dev-days |
|---|---|---|---|---|---|
| 1 | ISSUE-001 | Scope legacy property comparison to authenticated tenant | REPAIR | BROKEN | 1–2 |
| 2 | ISSUE-002 | Enforce price-book and unit parent ownership on entry writes | REPAIR | BROKEN | 1–2 |
| 3 | ISSUE-003 | Keep no-match result empty after hard rejection | REPAIR | BROKEN | 1–2 |
| 4 | ISSUE-004 | Reject unknown and stale FX instead of parity conversion | REPAIR | BROKEN | 1–2 |
| 5 | ISSUE-005 | Fail closed when hard-filter FX conversion fails | REPAIR | BROKEN | 1–1 |
| 6 | ISSUE-006 | Return true normalized currency and dated FX provenance | REPAIR | BROKEN | 1–2 |
| 7 | ISSUE-007 | Remove unsupported confidence and label heuristic risk | VERIFY/ACTIVATE | PARTIAL | 1–2 |
| 8 | ISSUE-008 | Verify legacy buyer-profile ownership and soft deletion | VERIFY/ACTIVATE | UNKNOWN | 1–2 |
| 9 | ISSUE-009 | Verify project ownership before price-book creation | VERIFY/ACTIVATE | UNKNOWN | 1–2 |
| 10 | ISSUE-010 | Verify organization scope when superseding price books | VERIFY/ACTIVATE | UNKNOWN | 1–2 |
| 11 | ISSUE-011 | Prove STOP suppression across queues and legacy sends | VERIFY/ACTIVATE | UNKNOWN | 2–4 |
| 12 | ISSUE-012 | Revalidate sold or stale inventory at action execution | VERIFY/ACTIVATE | UNKNOWN | 2–3 |
| 13 | ISSUE-013 | Resolve duplicate recommendation endpoint contracts | CONSOLIDATE | CODE_IMPLEMENTED | 2–3 |
| 14 | ISSUE-014 | Prove clean PostgreSQL migration and schema parity | VERIFY/ACTIVATE | UNKNOWN | 2–4 |
| 15 | ISSUE-015 | Prove slot and unit hold races on PostgreSQL | VERIFY/ACTIVATE | UNKNOWN | 2–4 |
| 16 | ISSUE-016 | Keep simulated Microsoft calendar capability unavailable | REPAIR | BROKEN | 1–2 |
| 17 | ISSUE-017 | Define canonical cash, commission and forecast states | VERIFY/ACTIVATE | UNKNOWN | 2–4 |
| 18 | ISSUE-018 | Reconcile both consent stores into one suppression contract | VERIFY/ACTIVATE | UNKNOWN | 2–4 |
| 19 | ISSUE-019 | Verify receipt signature, replay and account-to-tenant binding | VERIFY/ACTIVATE | UNKNOWN | 2–3 |
| 20 | ISSUE-020 | Reconcile all billing displays with database catalog | CONSOLIDATE | CODE_IMPLEMENTED | 2–3 |

## What to hide or defer

Keep unsupported Microsoft calendar provider unavailable; hide uncalibrated confidence/ROI/no-show claims; defer full CRM replacement, autonomous cold calls, global payment promises and simultaneous country launches. Do not mass-delete apparently dead modules: static reachability is not a safe removal proof. Preserve working imports, tenant-scoped service methods, signed receipts, deterministic catalog tests and supported Google failure semantics.

## Commercial implication

More code does not solve a reason-to-switch problem. The current safe next deliverable is a narrow, supervised workflow whose tenant boundaries, inventory truth and outcome receipts can be independently checked. Stage 9 onward must test whether a buyer will pay for that job; code volume and an earlier executive memo are not willingness-to-pay evidence.
