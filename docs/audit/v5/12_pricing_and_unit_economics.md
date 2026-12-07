# Stage 12 — Pricing reconciliation aur unit economics

## Bottom line

- **Decision: no validated WTP, margin, CAC, churn or LTV is established. Price and cost scenarios must stay hypotheses.**
- Keep versioned database catalog as the technical checkout authority; seed constants and docs are not active customer contracts.
- Current seed includes INR 4999 custom pilot, INR 2999/29999 starter monthly/annual and INR 4999/49999 pro monthly/annual. Docs quote different annual totals and entitlements.
- Candidate offer: **INR 4999 paid 14-day supervised scoped pilot**, then test a separate team subscription/usage cap. This is an unvalidated price experiment, not an authorized charge or catalog change.
- At the illustrative recurring INR 4999 price, direct labor/support and integration maintenance materially change contribution; stress volume is loss-making.
- Published Gemini 3.6 Flash introductory Developer API rates expire after 31 December 2026; future budgets need effective-date pricing, not an old generic Flash coefficient.
- No provider charges, subscription changes, active-catalog DB reads or customer billing actions occurred.

## Internal price and entitlement reconciliation

`catalog_seed_inventory.csv` is extracted statically from `DEFAULT_CATALOG` in `apps/api/app/modules/billing/services/catalog_service.py:32` onward without importing settings or reading a DB. This is source truth about default seed, not deployed state.

| Seed plan | Interval | Seed amount | trial_days field |
|---|---|---: |---|
| free | MONTHLY | 0.0 INR | 0 |
| pilot | CUSTOM | 4999.00 INR | 14 |
| starter | MONTHLY | 2999.00 INR | 7 |
| starter | ANNUAL | 29999.00 INR | 7 |
| pro | MONTHLY | 4999.00 INR | 14 |
| pro | ANNUAL | 49999.00 INR | 14 |
| enterprise | ANNUAL | 149999.00 INR | 30 |

`BILLING_SOURCE_OF_TRUTH.md` has an embedded 28 Sep 2026 date; both it and `docs/billing/WEFYLABS_PRICING_MODEL.md` were last committed 28 Sep 2026. The docs list annual starter 29990/pro 49990, while seed lists 29999/49999. Docs differ on pro seats (5 vs 10), WhatsApp quotas (2000 vs 2500), free-channel allowance and enterprise/unlimited terms. Exact source rows and entitlements are retained in the CSV. Enterprise monthly availability must not be invented from a document if not seeded. `ai_messages_per_month` combined with AI_TOKEN_LIMIT type also needs an explicit usage-unit contract.

The older executive summary's INR 9999, fixed COGS, margin, CAC and LTV statements are historical claims, not observed business evidence. The new scenarios do not validate or simply replace those numbers as facts.

**Authority recommendation:** effective immutable `PlanVersion` + entitlement rows, currency and interval determine checkout; signed customer contracts preserved. UI/legacy `PLANS` dictionary and docs are presentation only. Actual local deterministic catalog-resolution test passed in the full baseline; it does not prove every legacy route or production catalog. Reconcile displayed/list/order/subscription/entitlement contracts before sales. Pilot `trial_days=14` alone does not prove paid-upfront duration/license semantics; verify actual activation and contract behavior. No migration or price update created.

## External benchmarks — published offers, not WefyLabs demand

See Stage 9 `competitors.csv` for 33 offer observations and all source URLs. Sell.Do requests a team/module/usage quote with five-user minimum; LeadSquared displays INR 2500/5000 per-user monthly rates billed annually; FUB displays a $69 user/month tier and calling add-on; other vendors mix seat/team/credit/message/contact/implementation pricing. Not all displayed currencies/fees/term conditions are comparable. No claim of globally cheapest pricing.

Cost sources checked 7 Nov 2026:

- [Google Developer API pricing](https://ai.google.dev/gemini-api/docs/pricing.md), official search-readable Markdown, lists Gemini 3.6 Flash paid standard input/output **USD 0.75/3.75 per million tokens through 31 Dec 2026**, **USD 1.50/7.50 from 1 Jan 2027**. Browser open returned unsupported Markdown; primary search excerpt preserved. Cloud/Agent Platform global/non-global, batch/flex and negotiated routes show different SKU tables; do not mix them or select the cheapest row. Account entitlement/invoice unverified.
- `validated_settings.py:90` selects `gemini-3.6-flash`; `ai_agent/llm_router/adapters/google_adapter.py:26` has corresponding per-1K token rates. `ai_agent/safety/runtime_governor.py:155-166` has a different old static estimate. Trace which accounting path is actually used before claiming real tenant spend; no production underbilling or invoice discrepancy demonstrated.
- [Twilio WhatsApp pricing](https://www.twilio.com/en-us/whatsapp/pricing) lists a USD 0.005 handling fee per inbound/outbound message plus applicable Meta template fees. This is not a direct Meta Cloud API platform fee and is included only if that route is chosen.
- [Meta platform pricing](https://business.whatsapp.com/products/platform-pricing) is country/category/volume dependent; actual tenant rate card and account route remain `UNKNOWN`. Model's INR 0.50 template input is an explicit scenario assumption, **not a verified Meta tariff**.
- [Razorpay pricing](https://razorpay.com/pricing/) contains a 0%-promotion headline and a general 2%+GST FAQ. Merchant eligibility, method, international charges and promotion conditions require a written quote. Scenario 2% is a modeling input, not an approved merchant contract or universal tax conclusion.
- [Render pricing](https://render.com/pricing) is a public infrastructure benchmark. Actual topology, allocated compute/DB/Redis/backup cost and tenant capacity are not measured; no recommendation that the cheapest instance fits this app.

## Hypothetical unit economics — formulas, low/base/stress

All demand, retry rates, FX, labor, support, infrastructure allocation, Meta rate, refund reserve, CAC, fixed overhead and attended-visit values below are **ASSUMPTIONS**. USD/INR=90 is **not a current exchange-rate quote**. Taxes/credits/accounting treatment not estimated. Voice/SMS/transcription/embeddings are zero only because disabled in this proposed narrow scenario, not because those services are free. API/DB/Redis/worker allocation is separate from storage/monitoring/backup and connector maintenance; do not double-count those again in fixed overhead.

`unit_economics.csv` contains all quantities, source/price validity, components and formulas. Main formulas:

```text
AI_USD = (input_tokens*input_USD_per_1M + output_tokens*output_USD_per_1M)/1_000_000 * retry_multiplier
AI_INR = AI_USD * assumed_USD_INR
WhatsApp = template_messages * assumed_template_rate * retry_multiplier + applicable_BSP_handling
recurring_direct_COGS = AI + channels + payment_fee + refund_reserve + allocated_infra/storage + connector_maintenance + direct_support
recurring_contribution = net_subscription_price_excluding_tax - recurring_direct_COGS
first_period_contribution = recurring_contribution - onboarding_labor
cost_per_verified_visit = recurring_direct_COGS / independently_verified_visits (not estimable if no observed denominator)
arithmetic_break_even_accounts = ceil(fixed_overhead / positive_recurring_contribution)
```

Here recurring contribution equals direct gross profit under the explicitly defined cost buckets, before product-engineering/sales/general overhead and tax. Definitions matter more than a flattering gross-margin label. Actual operational margin and cost per verified visit remain `UNKNOWN`.

| Hypothetical scenario | Recurring direct COGS INR | Contribution INR | Contribution % | First-period contribution after setup INR | Arithmetic break-even accounts |
|---|---: |---: |---: |---: |---|
| low_volume | 1630.82 | 3368.18 | 67.38 | 2768.18 | 30 |
| base_volume | 4394.37 | 604.63 | 12.10 | -895.37 | 166 |
| stress_unbounded | 16369.97 | -11370.97 | -227.46 | -14370.97 | NO_BREAKEVEN_AT_THIS_PRICE |

Stress volume may exceed any proposed plan's quota and must be blocked/throttled or explicitly priced, not silently accepted. Break-even arithmetic does not prove acquisition capacity: support hours/account × accounts must fit staffing, and onboarding backlog/CAC/cash runway can prevent reaching it. Fixed overhead INR 100000 and CAC INR 3000 are hypothetical sensitivity inputs, not company financial data. LTV, retention, CAC payback quality and attributable ROI need actual cohorts/receipts; never present a one-over-churn formula as measured lifetime value.

Sensitivity priorities: onboarding/support hours, messages/retries per eligible lead, provider and FX price, actual model SKU/effective date, paid renewal/retention, acquisition cost, integration maintenance and hosting capacity. Recompute after Jan 2027 model-rate change and any provider/region change. Actual current-price uncertainty should widen bounds, not be replaced with confident invented COGS.

## WTP and offer validation

Test fixed-price pilot with explicit scope/caps, optional team subscription, and usage pass-through with a transparent cap. Per-seat may fit regular agents but penalize occasional coordinators; flat team price risks unbounded support; outcome fee requires verifiable attribution and legal/contract collectability. Do not start with outcome guarantees or closing-based fees.

Before recording WTP: written offer to the actual budget owner, signed scope, real paid deposit through an authorized process, activation, observed repeat use, independent outcome evidence and renewal at target price. Compliments, demo interest, survey preferences and published competitor prices are not WefyLabs WTP. No outreach, contract sending, deposit collection or billing was performed in this audit.
