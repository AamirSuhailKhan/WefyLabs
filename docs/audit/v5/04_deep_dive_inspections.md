# Stage 4 — Deep-dive inspections

## Bottom line

- **Decision: current recommendation output ko trustworthy hard-filtered matching kehna supported nahi hai. Paid pilot se pehle correctness gates fix/test karne honge.**
- Five isolated regression tests ran successfully. Four reproduce current defects/unsafe fallbacks; one proves Google missing-token failure. Passing reproduction means bug observed, **not fixed**.
- Legacy recommendations return rejected inventory, fixed 95% confidence and unconverted “AED” amounts; direct real service/hard-filter reproduction uses mocked retrieval, scoring, explanation and persistence.
- Newer generic property hard filter still admits raw numeric prices after FX error; unknown currency silently converts at parity. Do not designate an engine canonical based only on its newer name.
- Microsoft adapter fabricates confirmed events without credentials, but default calendar factory does **not** select it. This is a component defect, not a demonstrated live customer path.
- Inventory price-book parent ownership and legacy recommendation comparison/profile scope need Stage 5 HTTP/DB authorization tests; findings remain `SUSPECTED` until reproduced.
- No production, real messaging/calendar, model API or payment calls executed.

## Executed evidence

Command: `python scripts/audit/v5_run_tests.py`.

Actual summary: **`Ran 5 tests in 0.594s` / `OK`**. Import/startup time additional. JSON: `test_v5_regressions.json`; full log: `test_v5_regressions.log`; source: `tests/audit/test_v5_regressions.py`.

First attempt had a wrong test assumption that simulated Microsoft IDs contain “sim”; inspection showed IDs are `ms_graph_*` with ordinary `status=confirmed`. Assertion was corrected to the actual unlabeled false-success contract and all five executed. No application code changed.

## 1. Matching, currency and inventory constraints

**Verdict `BROKEN` on reproduced legacy path; newer generic filter `BROKEN` for injected FX failure.**

- `recommendation/service.py:89-100` runs real hard filters, then substitutes raw candidates when none pass. Reproduction input INR 200 property, INR 100 hard budget, zero flexibility: filtered count zero but one returned result. Scoring/explanations mocked only to isolate the failure; no provider involved.
- Same real DTO construction `:133-137` returns confidence `0.95` and `normalized_price_aed=200`, preserving original INR amount. No calibration or FX conversion is performed in that assignment.
- `property_recommendation/hard_filter.py:76-80` catches FX errors and compares raw incompatible currency magnitudes. Injected unavailable FX with USD 90 listing and INR 100 cap accepts listing. No claim about current market exchange rates is needed: unavailable conversion must fail closed.
- `property_recommendation/currency_converter.py:48-49` uses fallback rate one for unsupported codes; actual synthetic `XYZ 100` became `AED 100.00`. Codes accepted syntactically by `Money` do not establish a verified ISO currency/rate.
- Old hard constraints check availability, bedrooms and explicit exclusions, but no freshness TTL is visible in `constraint_engine/hard_constraints.py:37-80`. Absence in this function alone does not prove all inventory truth services lack freshness.
- `services/property_matcher_service.py:17-35` permits budget flex via multipliers and scores type/location bonuses; do not expose it as hard-constraint matching without explicit buyer permission.

**Minimal fix:** consolidate one engine contract after tests; empty eligible set stays empty; FX unknown/expired errors block eligibility; compute truthful currency normalization; confidence omitted or labeled heuristic; explicit flexible alternatives require separate approval. Lakh/crore/unit parsing, mixed currency and sqm/sqft comparisons remain targeted test requirements, not verified by these five tests. Fair-housing/protected-class steering assessment requires grounded field/prompt review and jurisdiction rules; no global compliance conclusion.

## 2. Revenue intelligence, autonomous loop and estimates

**Verdict `CODE_IMPLEMENTED` for accounting distinctions; runtime financial reconciliation `UNKNOWN`.**

`revenue_intelligence/service.py:24-33` reads lead/opportunity/meeting/transaction funnel sources. Build 09 `service_b09.py:43-58,77,227-229` separately aggregates booking, received-payment and refund event types. Both routers are mounted, so “canonical revenue” remains a contract decision. Property receipts must never be renamed brokerage collections. Attribution is observational unless randomized proof exists.

`autonomous_loop/guard_chain.py:111-168` fails closed for lifecycle/consent/quiet-hours and exception paths. `sales_action/action_executor.py:89-116` calls Phase 2 governance before dispatch. `loop_protection.py:47-70,99-105` maintains daily action counters and resets. These code paths do not prove durable cross-worker budgets or exact model-dollar caps. Shadow/approval defaults and global stop behavior require actual effective policy tests; a daily action cap is not a tenant monetary cap.

**Minimal fix:** one metric dictionary with denominator, evidence source, currency and state; prefix all forecasts/heuristics; durable atomic budget reservations before each billable call; append-only action receipts. No unsupported “recovered revenue” or causal lift.

## 3. Communication, consent and provider truth

**Verdict `CODE_IMPLEMENTED`, live delivery `UNKNOWN`.**

`canonical_service.py:114-179` has constant-time Meta signature verification and rejects unconfigured/invalid verification; `:231-258,393-405` processes status receipts. `real_delivery_engine.py:206-317` implements deterministic replay plus lifecycle, approval and consent gates. `sales_action/guards/consent_guard.py:51-60` checks global opt-out before first-party exceptions; `:63-95` resolves channel/purpose. `communication/automation_policy.py:28-78` rechecks persisted tenant/lifecycle/conversation control before automated contact.

WhatsApp `provider_adapters/whatsapp_provider.py:121-127` requires explicit enablement; `:250-266` normalizes provider failures. This is not evidence that an approved WhatsApp account, template, lawful contact policy or live webhook is active. Legacy routers and Celery replay need equivalent send-time guarantees. Delivery idempotency must hold across processes, not just an `asyncio.Lock`.

**Minimal fix:** preserve accepted/sent/delivered/read/replied states, reconcile failed/unknown receipts, enforce centralized STOP and quiet-hours at execution, and bound retries. Test provider failure with fake transport; do not send real messages. AI identity/disclosure is reviewed in Stages 8/26.

## 4. Calendar, holds, predictions and attendance

**Verdict `PARTIAL`; Google no-token guard `TEST_VERIFIED`; Microsoft simulated confirmation reproduced.**

Google `providers/google_provider.py:65-94` raises `CalendarNotConnected` before network with no token; regression verifies this. Microsoft `providers/microsoft_provider.py:39-41,89-98,134-137` returns empty availability and fabricated confirmed IDs/URLs with missing credentials or fallback failure. However `providers/calendar_provider_factory.py:11-12,29-45` selects Mock in test/dev and real Google in configured production; it does not import Microsoft. Microsoft is **not a proven mounted production exploit**, and should stay unavailable until repaired and explicitly wired/tested.

`booking_lock/lock_manager.py:43-107` does read-check then insert/commit; this method alone does not prove concurrency safety. PostgreSQL exclusion/unique constraints and actual simultaneous attempts remain `UNKNOWN` while Docker is unavailable. Unit holds and meeting holds are different models; passing one cannot certify the other.

`no_show/no_show_service.py:46-78` uses baseline 0.15 plus hand-set increments, caps 0.95 and fixed confidence 0.88. Label heuristic risk and remove calibrated probability claims pending labeled cohort evaluation. Attendance evidence needs actor, event time, source and independent confirmation; coordinates alone are not proof of presence.

## 5. Inventory, onboarding and ownership

**Verdict `SUSPECTED` parent ownership gaps; secure methods also present.**

`inventory/service.py:96-102,185-191,294-300` scopes developer/project/unit reads by organization. These positives do not certify all writes. `PriceBookService.create_price_book:482-504` takes supplied project ID and scopes version lookup only by that ID; `publish_price_book:516-537` scopes requested book, then supersedes books by project without org condition. `add_entry:546` has no org argument. Router/parent checks may mitigate; Stage 5 must test real mounted requests before exploit claims.

CSV preview/commit routes exist (Stage 2), but reversible imports, consent provenance, safe spreadsheet-cell handling and idempotent row rejection require local tests. No real business CSV/customer records were imported. Inventory truth needs per-unit source permission/timestamp/TTL and before-send revalidation, not an “available” string alone.

## 6. Global module

**Verdict `CODE_IMPLEMENTED` regional primitives, global operating readiness `UNKNOWN`.**

`global_/currencies/money.py` uses immutable Decimal money and blocks cross-currency arithmetic; currency converter bug shows this alone is insufficient. `global_/consent/consent_service.py:35-70` reads another consent model (`ConsentRecord`); execution guard reads `CommunicationConsent`. These need one authoritative suppression/revocation contract. Separate tables do not automatically prove a bypass.

`global_/data_residency/region_router.py:238-268` resolves region/validates operations; this is not evidence that separate regional databases or legal transfer mechanisms are deployed. Region metadata comments do not establish effective law. IN/UAE/US/UK phone/address/timezone/currency primitives exist, but each jurisdiction's actual provider, data routing, payments and required disclosures must be verified before launch.

## 7. Billing and entitlement enforcement

**Verdict `CODE_IMPLEMENTED` multiple contracts; commercial price authority pending reconciliation.**

Legacy `routers/billing.py:86-97` returns catalog from `PLANS`; `:323-339` delegates signed/idempotent webhook processing; `:344-388` retains legacy subscriptions and plan validation. New payment order DTOs forbid client-authoritative amounts (`modules/billing/dto/payment_dto.py` source types); server catalog and entitlement transaction require runtime tests. Existing price docs are hypotheses until actual approved contracts/payment evidence establish a commercial source of truth.

**Minimal fix:** reconcile all route amounts against one database catalog, prevent tenant/order mismatch, verify duplicate webhook/refund limits locally, enforce entitlements server-side. Razorpay code does not prove Stripe/global settlement support. No gateway calls were made.

## 8. AI layer

**Verdict `CODE_IMPLEMENTED` guards; reliability/calibration/provider spend `UNKNOWN`.**

`ai_agent/response_generator/safety_guard.py:35-75` includes price/PII/policy regex patterns and fallback. Regexes alone do not prove grounding or multilingual prompt-injection resistance. `ai_agent/safety/runtime_governor.py:39-51` uses process-local concurrency controls; `:141-186` records token/cost estimates with static coefficients, rather than provider/model-specific verified invoices and a durable monetary reservation.

**Minimal fix:** deterministic tool authorization; source IDs and freshness for claims; structured extraction schema; multilingual adversarial fixtures; global/tenant token and spend budget reservation; safe fallback/human takeover. Never use generated money, availability or legal conclusions as authoritative facts. Stage 22 supplies concrete synthetic evaluation contracts.

## Findings and exit

`V5-S4-001..005` are appended with full source, reproduction, impact, severity, confidence, proposed effort/dependencies. Application changes remain unapproved and unperformed. Stage 5 will strengthen tenant verification with real local rows and mounted APIs, then Stage 6 runs the full safely isolated test baseline.
