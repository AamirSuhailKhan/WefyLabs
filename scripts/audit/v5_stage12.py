"""Static catalog reconciliation and explicit hypothetical unit economics.

No active customer prices, subscriptions, invoices or payment providers are touched.
"""
import ast
import json
import math
from decimal import Decimal

from v5_ledger import finish
from v5_stage1 import OUT, ROOT, csv_write


def static_value(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, (ast.List, ast.Tuple)):
        return [static_value(item) for item in node.elts]
    if isinstance(node, ast.Dict):
        return {static_value(k): static_value(v) for k, v in zip(node.keys, node.values)}
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Decimal":
        return str(Decimal(ast.literal_eval(node.args[0])))
    if isinstance(node, ast.Attribute):
        return ast.unparse(node).replace(".value", "").split(".")[-1]
    return "UNKNOWN_EXPRESSION"


def unit_model(name, leads, ai_calls, templates, retry, infra, storage_ops, maintenance, onboarding_hours, support_hours, visits):
    # All quantities, FX, labor, Meta unit price and allocations are ASSUMPTIONS.
    price, fx, wage = Decimal(4999), Decimal(90), Decimal(300)
    retry = Decimal(str(retry))
    input_tokens, output_tokens = Decimal(ai_calls * 2000), Decimal(ai_calls * 400)
    # Published Developer API standard SKU benchmark through 2026-12-31 only.
    ai_usd = (input_tokens * Decimal("0.75") + output_tokens * Decimal("3.75")) / 1_000_000 * retry
    ai_inr = ai_usd * fx
    whatsapp = Decimal(templates) * Decimal("0.50") * retry
    payment = price * Decimal("0.02")
    refund_reserve = price * Decimal("0.01")
    direct_nonlabor = Decimal(infra + storage_ops + maintenance) + ai_inr + whatsapp + payment + refund_reserve
    support = Decimal(support_hours) * wage
    onboarding = Decimal(onboarding_hours) * wage
    recurring_cogs = direct_nonlabor + support
    contribution = price - recurring_cogs
    first_period_contribution = contribution - onboarding
    return {"scenario": name, "provenance_label": "ASSUMPTION", "observed_customer_economics": False,
            "price_INR": str(price), "price_period": "candidate recurring month; separate 14-day paid-pilot offer requires its own scope",
            "eligible_leads": leads, "ai_calls": ai_calls, "input_tokens_per_call": 2000, "output_tokens_per_call": 400,
            "retry_multiplier": str(retry), "whatsapp_template_messages": templates,
            "hypothetical_Meta_cost_INR_per_template": "0.50 (NOT a verified country rate)",
            "AI_input_USD_per_1M": "0.75", "AI_output_USD_per_1M": "3.75",
            "AI_price_validity": "Developer API benchmark through 2026-12-31; source primary search; account terms unverified",
            "AI_cost_USD": str(ai_usd.quantize(Decimal("0.01"))), "USD_INR": "90 (ASSUMPTION; not current FX quote)",
            "AI_cost_INR": str(ai_inr.quantize(Decimal("0.01"))), "WhatsApp_cost_INR": str(whatsapp.quantize(Decimal("0.01"))),
            "API_DB_Redis_worker_allocation_INR": infra, "storage_monitoring_backup_allocation_INR": storage_ops,
            "connector_maintenance_allocation_INR": maintenance, "support_hours": support_hours,
            "support_INR": str(support), "onboarding_hours": onboarding_hours, "onboarding_INR": str(onboarding),
            "payment_fee_INR": str(payment.quantize(Decimal("0.01"))), "refund_reserve_INR": str(refund_reserve.quantize(Decimal("0.01"))),
            "SMS_voice_transcription_embeddings_INR": "0 in this scenario because disabled; not free service claims",
            "provider_handling_fee_INR": "0 assumes direct Meta route; add actual BSP/Twilio fee if used",
            "recurring_direct_COGS_INR": str(recurring_cogs.quantize(Decimal("0.01"))),
            "recurring_contribution_INR": str(contribution.quantize(Decimal("0.01"))),
            "recurring_contribution_margin_pct": str((contribution / price * 100).quantize(Decimal("0.01"))),
            "first_period_contribution_after_onboarding_INR": str(first_period_contribution.quantize(Decimal("0.01"))),
            "hypothetical_verified_visits": visits,
            "cost_per_hypothetical_verified_visit_INR": str((recurring_cogs / Decimal(visits)).quantize(Decimal("0.01"))) if visits else "NOT_ESTIMABLE",
            "fixed_monthly_overhead_INR": "100000 (ASSUMPTION; excludes already-allocated direct costs)",
            "arithmetic_breakeven_accounts": math.ceil(Decimal(100000) / contribution) if contribution > 0 else "NO_BREAKEVEN_AT_THIS_PRICE",
            "hypothetical_CAC_INR": "3000 (ASSUMPTION; no acquisition observed)",
            "CAC_payback_months": str((Decimal(3000) / contribution).quantize(Decimal("0.01"))) if contribution > 0 else "NOT_ESTIMABLE",
            "taxes": "NOT_ESTIMATED; quote/accountant review; do not treat zero as tax exemption",
            "LTV_churn_renewals": "UNKNOWN; no measured retention or attributable ROI",
            "formulas": "AI=(input_tokens*input_rate+output_tokens*output_rate)/1M*retry*FX; WhatsApp=templates*rate*retry; contribution=price-direct_nonlabor-support; first_period=contribution-onboarding; break_even=ceil(fixed/contribution) if positive"}


def main():
    path = ROOT / "apps/api/app/modules/billing/services/catalog_service.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "DEFAULT_CATALOG" for t in n.targets))
    plans = static_value(node.value)
    rows = []
    for plan in plans:
        for version in plan["versions"]:
            row = {"plan": plan["code"], "version": version["version"], "interval": version["interval"],
                   "price_INR_seed": version["price"], "currency": version.get("currency", "UNKNOWN"),
                   "trial_days": version.get("trial_days", "UNKNOWN"), "entitlements": json.dumps(version.get("entitlements", [])),
                   "status_label": "CODE_IMPLEMENTED seed, not active production catalog", "source": str(path.relative_to(ROOT))}
            rows.append(row)
    csv_write("catalog_seed_inventory.csv", rows)
    models = [unit_model("low_volume", 50, 100, 100, 1.05, 800, 100, 200, 2, 1, 5),
              unit_model("base_volume", 200, 600, 500, 1.20, 1800, 250, 500, 5, 4, 20),
              unit_model("stress_unbounded", 1000, 4000, 4000, 1.50, 5000, 1000, 2000, 10, 12, 80)]
    csv_write("unit_economics.csv", models)
    catalog_table = "\n".join(f"| {r['plan']} | {r['interval']} | {r['price_INR_seed']} {r['currency']} | {r['trial_days']} |" for r in rows)
    model_table = "\n".join(f"| {r['scenario']} | {r['recurring_direct_COGS_INR']} | {r['recurring_contribution_INR']} | {r['recurring_contribution_margin_pct']} | {r['first_period_contribution_after_onboarding_INR']} | {r['arithmetic_breakeven_accounts']} |" for r in models)
    text = f"""# Stage 12 — Pricing reconciliation aur unit economics

## Bottom line

- **Decision: no validated WTP, margin, CAC, churn or LTV is established. Price and cost scenarios must stay hypotheses.**
- Keep versioned database catalog as the technical checkout authority; seed constants and docs are not active customer contracts.
- Current seed includes INR4999 custom pilot, INR2999/29999 starter monthly/annual and INR4999/49999 pro monthly/annual. Docs quote different annual totals and entitlements.
- Candidate offer: **INR4999 paid 14-day supervised scoped pilot**, then test a separate team subscription/usage cap. This is an unvalidated price experiment, not an authorized charge or catalog change.
- At the illustrative recurring INR4999 price, direct labor/support and integration maintenance materially change contribution; stress volume is loss-making.
- Published Gemini 3.6 Flash introductory Developer API rates expire after 31 December 2026; future budgets need effective-date pricing, not an old generic Flash coefficient.
- No provider charges, subscription changes, active-catalog DB reads or customer billing actions occurred.

## Internal price and entitlement reconciliation

`catalog_seed_inventory.csv` is extracted statically from `DEFAULT_CATALOG` in `apps/api/app/modules/billing/services/catalog_service.py:32` onward without importing settings or reading a DB. This is source truth about default seed, not deployed state.

| Seed plan | Interval | Seed amount | trial_days field |
|---|---|---:|---|
{catalog_table}

`BILLING_SOURCE_OF_TRUTH.md` has an embedded 28 Sep 2026 date; both it and `docs/billing/WEFYLABS_PRICING_MODEL.md` were last committed 28 Sep 2026. The docs list annual starter 29990/pro 49990, while seed lists 29999/49999. Docs differ on pro seats (5 vs 10), WhatsApp quotas (2000 vs 2500), free-channel allowance and enterprise/unlimited terms. Exact source rows and entitlements are retained in the CSV. Enterprise monthly availability must not be invented from a document if not seeded. `ai_messages_per_month` combined with AI_TOKEN_LIMIT type also needs an explicit usage-unit contract.

The older executive summary's INR9999, fixed COGS, margin, CAC and LTV statements are historical claims, not observed business evidence. The new scenarios do not validate or simply replace those numbers as facts.

**Authority recommendation:** effective immutable `PlanVersion` + entitlement rows, currency and interval determine checkout; signed customer contracts preserved. UI/legacy `PLANS` dictionary and docs are presentation only. Actual local deterministic catalog-resolution test passed in the full baseline; it does not prove every legacy route or production catalog. Reconcile displayed/list/order/subscription/entitlement contracts before sales. Pilot `trial_days=14` alone does not prove paid-upfront duration/license semantics; verify actual activation and contract behavior. No migration or price update created.

## External benchmarks — published offers, not WefyLabs demand

See Stage 9 `competitors.csv` for 33 offer observations and all source URLs. Sell.Do requests a team/module/usage quote with five-user minimum; LeadSquared displays INR2500/5000 per-user monthly rates billed annually; FUB displays a $69 user/month tier and calling add-on; other vendors mix seat/team/credit/message/contact/implementation pricing. Not all displayed currencies/fees/term conditions are comparable. No claim of globally cheapest pricing.

Cost sources checked 7 Nov 2026:

- [Google Developer API pricing](https://ai.google.dev/gemini-api/docs/pricing.md), official search-readable Markdown, lists Gemini 3.6 Flash paid standard input/output **USD0.75/3.75 per million tokens through 31 Dec 2026**, **USD1.50/7.50 from 1 Jan 2027**. Browser open returned unsupported Markdown; primary search excerpt preserved. Cloud/Agent Platform global/non-global, batch/flex and negotiated routes show different SKU tables; do not mix them or select the cheapest row. Account entitlement/invoice unverified.
- `validated_settings.py:90` selects `gemini-3.6-flash`; `ai_agent/llm_router/adapters/google_adapter.py:26` has corresponding per-1K token rates. `ai_agent/safety/runtime_governor.py:155-166` has a different old static estimate. Trace which accounting path is actually used before claiming real tenant spend; no production underbilling or invoice discrepancy demonstrated.
- [Twilio WhatsApp pricing](https://www.twilio.com/en-us/whatsapp/pricing) lists a USD0.005 handling fee per inbound/outbound message plus applicable Meta template fees. This is not a direct Meta Cloud API platform fee and is included only if that route is chosen.
- [Meta platform pricing](https://business.whatsapp.com/products/platform-pricing) is country/category/volume dependent; actual tenant rate card and account route remain `UNKNOWN`. Model's INR0.50 template input is an explicit scenario assumption, **not a verified Meta tariff**.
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
|---|---:|---:|---:|---:|---|
{model_table}

Stress volume may exceed any proposed plan's quota and must be blocked/throttled or explicitly priced, not silently accepted. Break-even arithmetic does not prove acquisition capacity: support hours/account × accounts must fit staffing, and onboarding backlog/CAC/cash runway can prevent reaching it. Fixed overhead INR100000 and CAC INR3000 are hypothetical sensitivity inputs, not company financial data. LTV, retention, CAC payback quality and attributable ROI need actual cohorts/receipts; never present a one-over-churn formula as measured lifetime value.

Sensitivity priorities: onboarding/support hours, messages/retries per eligible lead, provider and FX price, actual model SKU/effective date, paid renewal/retention, acquisition cost, integration maintenance and hosting capacity. Recompute after Jan 2027 model-rate change and any provider/region change. Actual current-price uncertainty should widen bounds, not be replaced with confident invented COGS.

## WTP and offer validation

Test fixed-price pilot with explicit scope/caps, optional team subscription, and usage pass-through with a transparent cap. Per-seat may fit regular agents but penalize occasional coordinators; flat team price risks unbounded support; outcome fee requires verifiable attribution and legal/contract collectability. Do not start with outcome guarantees or closing-based fees.

Before recording WTP: written offer to the actual budget owner, signed scope, real paid deposit through an authorized process, activation, observed repeat use, independent outcome evidence and renewal at target price. Compliments, demo interest, survey preferences and published competitor prices are not WefyLabs WTP. No outreach, contract sending, deposit collection or billing was performed in this audit.
"""
    (OUT / "12_pricing_and_unit_economics.md").write_text(text, encoding="utf-8")
    finish(12, "docs/audit/v5/12_pricing_and_unit_economics.md", limitations=["No active contracts/catalog/customer cost or WTP evidence", "Most model inputs explicit assumptions", "Provider/FX/tax/account terms unverified"])
    print(json.dumps({"seed_versions": len(rows), "modeled_scenarios": [{"name": r["scenario"], "contribution_pct": r["recurring_contribution_margin_pct"]} for r in models]}))


if __name__ == "__main__":
    main()
