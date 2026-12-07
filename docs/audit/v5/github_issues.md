# GitHub-ready issues — proposed, not created remotely

Evidence: fresh stages 4, 5 and 8. BROKEN means reproduced only within each recorded test scope. UNKNOWN tasks require reproduction first. All effort/cash estimates are assumptions. Stage 32 approval required.

## ISSUE-001 — Scope legacy property comparison to authenticated tenant
Labels: P0, fix, evidence: BROKEN

Problem/customer value: Real A/B rows and JWT: all-foreign and mixed-ID comparisons reveal zero foreign fields.

Target: `apps/api/app/modules/recommendation/service.py`. Owner: engineering, proposed. Effort: 1–2 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Real A/B rows and JWT: all-foreign and mixed-ID comparisons reveal zero foreign fields; own authorized comparison remains functional; deleted/private rows respect visibility.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-002 — Enforce price-book and unit parent ownership on entry writes
Labels: P0, fix, evidence: BROKEN

Problem/customer value: A valid A token adding to B book or referencing B unit gets 403/404 and DB remains unchanged.

Target: `apps/api/app/modules/inventory/router.py`. Owner: engineering, proposed. Effort: 1–2 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: A valid A token adding to B book or referencing B unit gets 403/404 and DB remains unchanged; own draft book accepts valid entry.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-003 — Keep no-match result empty after hard rejection
Labels: P0, fix, evidence: BROKEN

Problem/customer value: All candidates exceed explicit hard constraints: zero returned items, reasons recorded.

Target: `apps/api/app/modules/recommendation/service.py`. Owner: engineering, proposed. Effort: 1–2 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: All candidates exceed explicit hard constraints: zero returned items, reasons recorded; an eligible positive-control listing still returns.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-004 — Reject unknown and stale FX instead of parity conversion
Labels: P0, fix, evidence: BROKEN

Problem/customer value: Unknown source/target currency or expired/missing authoritative rate returns structured FX-unavailable, never 1: 1.

Target: `apps/api/app/modules/property_recommendation/currency_converter.py`. Owner: engineering, proposed. Effort: 1–2 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Unknown source/target currency or expired/missing authoritative rate returns structured FX-unavailable, never 1: 1; dated supported conversion rounds deterministically.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-005 — Fail closed when hard-filter FX conversion fails
Labels: P0, fix, evidence: BROKEN

Problem/customer value: Injected FX failure for USD property and INR budget excludes property with explicit unavailable evidence.

Target: `apps/api/app/modules/property_recommendation/hard_filter.py`. Owner: engineering, proposed. Effort: 1–1 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Injected FX failure for USD property and INR budget excludes property with explicit unavailable evidence; no raw magnitude fallback; supported same-currency case succeeds.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-006 — Return true normalized currency and dated FX provenance
Labels: P0, fix, evidence: BROKEN

Problem/customer value: INR listing result never labels original amount AED.

Target: `apps/api/app/modules/recommendation/service.py`. Owner: engineering, proposed. Effort: 1–2 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: INR listing result never labels original amount AED; normalized value references a dated approved rate; unavailable conversion stays null/error, not guessed.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-031 — Remove hardcoded certification and strict-RLS assertions
Labels: P0, fix, evidence: BROKEN

Problem/customer value: Prevent misleading customer trust/privacy response.

Target: `apps/api/app/presentation/api/v1/compliance.py`. Owner: engineering, proposed. Effort: 0.5–1 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: GET security-status cannot assert SOC 2/ISO certification or strict RLS without current auditable evidence; unavailable evidence is UNKNOWN; preserve authorized health information.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-007 — Remove unsupported confidence and label heuristic risk
Labels: P0, improve, evidence: PARTIAL

Problem/customer value: No fixed 95% recommendation confidence exposed as calibrated.

Target: `apps/api/app/modules/recommendation/service.py`. Owner: engineering, proposed. Effort: 1–2 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: No fixed 95% recommendation confidence exposed as calibrated; no-show heuristic labeled heuristic and unvalidated probability hidden; API and UI agree on evidence semantics.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-008 — Verify legacy buyer-profile ownership and soft deletion
Labels: P0, fix, evidence: UNKNOWN

Problem/customer value: A cannot obtain/create/use B profile or deleted lead through any mounted recommendation alias.

Target: `apps/api/app/modules/recommendation/buyer_profile/profile_builder.py`. Owner: engineering, proposed. Effort: 1–2 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: A cannot obtain/create/use B profile or deleted lead through any mounted recommendation alias; existing own/authorized-member legacy profile remains available.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-009 — Verify project ownership before price-book creation
Labels: P0, fix, evidence: UNKNOWN

Problem/customer value: A cannot create book under B project or infer B version sequence.

Target: `apps/api/app/modules/inventory/service.py`. Owner: engineering, proposed. Effort: 1–2 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: A cannot create book under B project or infer B version sequence; input date validated; all failure cases leave zero partial rows.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-010 — Verify organization scope when superseding price books
Labels: P0, fix, evidence: UNKNOWN

Problem/customer value: Publishing A book changes only authorized A lineage.

Target: `apps/api/app/modules/inventory/service.py`. Owner: engineering, proposed. Effort: 1–2 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Publishing A book changes only authorized A lineage; B book versions never mutate, including malformed cross-linked parent fixtures; rollback is atomic.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-011 — Prove STOP suppression across queues and legacy sends
Labels: P0, improve, evidence: UNKNOWN

Problem/customer value: Queue before STOP then execute every legacy/modular/task retry with fake providers: zero provider calls.

Target: `apps/api/app/modules/communication/automation_policy.py`. Owner: engineering, proposed. Effort: 2–4 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Queue before STOP then execute every legacy/modular/task retry with fake providers: zero provider calls; status blocked; reply/takeover cancel pending execution atomically.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-012 — Revalidate sold or stale inventory at action execution
Labels: P0, improve, evidence: UNKNOWN

Problem/customer value: Sell/expire referenced unit after approval, before send: no availability pitch.

Target: `apps/api/app/modules/communication/delivery_engine/real_delivery_engine.py`. Owner: engineering, proposed. Effort: 2–3 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Sell/expire referenced unit after approval, before send: no availability pitch; report stale inventory and require reviewed replacement; no stale cache bypass.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-017 — Define canonical cash, commission and forecast states
Labels: P0, improve, evidence: UNKNOWN

Problem/customer value: Fixtures with booking, cancellation, refund, earned commission and received brokerage reconcile distinctly.

Target: `apps/api/app/modules/revenue_intelligence/service_b09.py`. Owner: engineering, proposed. Effort: 2–4 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Fixtures with booking, cancellation, refund, earned commission and received brokerage reconcile distinctly; unknown denominator is null; no property budget counted as cash.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-018 — Reconcile both consent stores into one suppression contract
Labels: P0, merge, evidence: UNKNOWN

Problem/customer value: Revocation through either legacy/global surface blocks every eligible send gate immediately.

Target: `apps/api/app/modules/global_/consent/consent_service.py`. Owner: engineering, proposed. Effort: 2–4 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Revocation through either legacy/global surface blocks every eligible send gate immediately; channel-purpose provenance preserved; retention/erasure and re-consent versioned.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-019 — Verify receipt signature, replay and account-to-tenant binding
Labels: P0, improve, evidence: UNKNOWN

Problem/customer value: Forged/unsigned/cross-account/replayed/out-of-order fake receipts cannot advance another tenant message or regress delivered state.

Target: `apps/api/app/modules/communication/canonical_service.py`. Owner: engineering, proposed. Effort: 2–3 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Forged/unsigned/cross-account/replayed/out-of-order fake receipts cannot advance another tenant message or regress delivered state; duplicates acknowledge without duplicate effects.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-026 — Triage key-shaped fixtures without disclosing or validating keys
Labels: P0, improve, evidence: UNKNOWN

Problem/customer value: Owner determines whether four path/type candidates are real.

Target: `apps/api/smoke_test_ai_ocr.py`. Owner: engineering, proposed. Effort: 0.5–1 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Owner determines whether four path/type candidates are real; real credentials revoked/rotated and safely replaced; no provider validation, leaked values or unapproved history rewrite.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-032 — Return honest erasure status and implement approved deletion scope
Labels: P0, fix, evidence: PARTIAL

Problem/customer value: Prevent misleading customer trust/privacy response.

Target: `apps/api/app/presentation/api/v1/compliance.py`. Owner: engineering, proposed. Effort: 2–4 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Forget request never reports completed anonymization while email and linked in-scope identifiers remain; scope, legal hold, downstream status and incomplete reasons are explicit; tenant boundaries tested.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-013 — Resolve duplicate recommendation endpoint contracts
Labels: P1, merge, evidence: CODE_IMPLEMENTED

Problem/customer value: Effective route inventory has one selected handler per public method/path.

Target: `apps/api/app/main.py`. Owner: engineering, proposed. Effort: 2–3 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Effective route inventory has one selected handler per public method/path; all existing client contracts tested; deprecated aliases deliberate and documented.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-014 — Prove clean PostgreSQL migration and schema parity
Labels: P1, improve, evidence: UNKNOWN

Problem/customer value: Brand-new local PostgreSQL DB upgrades to single head and expected tables.

Target: `apps/api/alembic/env.py`. Owner: engineering, proposed. Effort: 2–4 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Brand-new local PostgreSQL DB upgrades to single head and expected tables; schema compare recorded; irreversible baseline rollback strategy is a restore plan, never falsely called downgrade-safe.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-015 — Prove slot and unit hold races on PostgreSQL
Labels: P1, improve, evidence: UNKNOWN

Problem/customer value: Two simultaneous overlapping meeting/unit reservations admit exactly one winner.

Target: `apps/api/app/modules/calendar/booking_lock/lock_manager.py`. Owner: engineering, proposed. Effort: 2–4 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Two simultaneous overlapping meeting/unit reservations admit exactly one winner; retry/expiry/cancellation safe; tenant cannot release another tenant's hold.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-020 — Reconcile all billing displays with database catalog
Labels: P1, merge, evidence: CODE_IMPLEMENTED

Problem/customer value: Plan listing, checkout, legacy subscription and entitlement use same active effective currency/version.

Target: `apps/api/app/routers/billing.py`. Owner: engineering, proposed. Effort: 2–3 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Plan listing, checkout, legacy subscription and entitlement use same active effective currency/version; client amount tampering rejected; signed customer contracts preserved.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-021 — Verify entitlement and billing tenant authorization
Labels: P1, improve, evidence: UNKNOWN

Problem/customer value: Own paid/test plan permits only entitled actions.

Target: `apps/api/app/modules/billing/services/razorpay_service.py`. Owner: engineering, proposed. Effort: 2–4 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Own paid/test plan permits only entitled actions; expired plan and foreign order/refund fail; duplicate webhook has one ledger effect; no live gateway call.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-022 — Verify outbound URL checks at actual integration call sites
Labels: P1, improve, evidence: UNKNOWN

Problem/customer value: All user-configured outbound URLs reject private/metadata/loopback and redirect/DNS-rebinding targets at connection.

Target: `apps/api/app/common/security/ssrf_protection.py`. Owner: engineering, proposed. Effort: 2–3 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: All user-configured outbound URLs reject private/metadata/loopback and redirect/DNS-rebinding targets at connection; DNS failure blocks; synthetic local transport only.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-023 — Verify upload content, scan failure and file ownership
Labels: P1, improve, evidence: UNKNOWN

Problem/customer value: Polyglot/MIME mismatch/oversize/AV-unavailable fixtures fail according to policy.

Target: `apps/api/app/modules/communication/media_handler/media_service.py`. Owner: engineering, proposed. Effort: 2–4 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Polyglot/MIME mismatch/oversize/AV-unavailable fixtures fail according to policy; A cannot download B object; signed URL expiry and consent deletion tested.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-024 — Reserve durable tenant model and messaging budgets
Labels: P1, improve, evidence: PARTIAL

Problem/customer value: Two workers competing for final budget unit permit one call.

Target: `apps/api/app/modules/ai_agent/safety/runtime_governor.py`. Owner: engineering, proposed. Effort: 3–5 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Two workers competing for final budget unit permit one call; failures release/reconcile reservations; currency/model-specific dated prices and override audit provided.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-029 — Verify scoped export, retention and erasure propagation
Labels: P1, improve, evidence: UNKNOWN

Problem/customer value: Authenticated user exports/erases only authorized records.

Target: `apps/api/app/infrastructure/security/tenant_guard.py`. Owner: engineering, proposed. Effort: 3–5 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Authenticated user exports/erases only authorized records; legal hold and retention policy honored; downstream deletion receipts reconciled; no cross-tenant delete.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-030 — Prove import reconciliation and reversible onboarding
Labels: P1, improve, evidence: UNKNOWN

Problem/customer value: CSV dry-run shows row counts/field mapping/errors/consent provenance.

Target: `apps/api/app/modules/onboarding/router.py`. Owner: engineering, proposed. Effort: 2–4 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: CSV dry-run shows row counts/field mapping/errors/consent provenance; replay is idempotent, unauthorized rows rejected and rollback restores imported changes with receipts.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-016 — Keep simulated Microsoft calendar capability unavailable
Labels: P2, hide, evidence: BROKEN

Problem/customer value: Unconfigured Microsoft operations produce configuration-required or remain unreachable.

Target: `apps/api/app/modules/calendar/providers/microsoft_provider.py`. Owner: engineering, proposed. Effort: 1–2 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Unconfigured Microsoft operations produce configuration-required or remain unreachable; no fabricated confirmed IDs/URLs; Google production path unchanged.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.

## ISSUE-028 — Narrow four MVP screens and verify mobile/accessibility states
Labels: P2, hide, evidence: UNKNOWN

Problem/customer value: Owner queue, lead detail, visits and evidence/results have working controls, honest loading/error/empty/permissions states and keyboard/mobile task checks.

Target: `apps/web/src/app/dashboard`. Owner: engineering, proposed. Effort: 3–6 dev-days, assumed. Dependencies: Stage 32 scoped approval; relevant source/tenant contract; baseline tests.

Acceptance: Owner queue, lead detail, visits and evidence/results have working controls, honest loading/error/empty/permissions states and keyboard/mobile task checks; unrelated routes stay dark.

Failure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.
