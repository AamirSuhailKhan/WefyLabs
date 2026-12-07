"""Compile cited competitor observations; never infer missing features from omission."""
from v5_competitor_data import competitors, complaints
from v5_ledger import finish
from v5_stage1 import OUT, csv_write


def main():
    vendors, reports = competitors(), complaints()
    csv_write("competitors.csv", vendors)
    csv_write("complaints.csv", reports)
    table = "\n".join(f"| {v['Competitor']} | {v['type']} | {v['ICP_and_country_context']} | {v['price_observed']} | [Official source]({v['source_url']}) |" for v in vendors)
    observed = "\n".join(f"- **{r['id']} {r['Competitor']} — {r['Complaint']}**. {r['Date']}; one observed report; customer identity/version unverified. [Source]({r['Source URL']}). Counterpoint: {r['counter_evidence']}." for r in reports)
    text = f"""# Stage 9 — Competitors aur weakness evidence

## Bottom line

- **Decision: generic AI/CRM, instant follow-up, property matching aur visit booking unique positioning nahi hain.**
- {len(vendors)} current named product/substitute offers researched through official pages; these are not {len(vendors)} independently owned companies or independently tested deployments.
- All capability/pricing descriptions below are `VENDOR_CLAIMED`; current page observation is not proof of actual customer outcomes or regulatory go-live.
- Eight limited customer-report observations recorded separately, including one category-level report. They do not establish market-wide complaint rates or WefyLabs superiority.
- We have not verified five widespread incumbent weaknesses. Available observations support five discovery hypotheses, not aggressive competitive claims.
- WefyLabs currently has reproduced tenant/trust defects; moving a satisfied incumbent customer now has no convincing risk-adjusted switching case.

## Evidence and comparability

Access date **7 November 2026**. `competitors.csv` contains ICP, scope, sources, pricing conditions and all requested dossier fields; unknown operational/API/contract/support/data-evidence details are explicitly `UNKNOWN`. Numeric tariffs are used only where official page text was readable. Dynamic or blocked price extraction remains unknown, not “feature absent” or “no public price”. Never convert page currency or equate seat, firm, contact, credit and message pricing without scope.

Research artifacts under `web_evidence/competitors_*`, `vendor_prices_final.txt`, `competitor_reviews_*` and `reviews_*` preserve captured source context and failed accesses. Some pages changed rendered length between opens; no stability/accuracy guarantee is inferred from a single scrape. No trial accounts, demos, sales requests or outbound contact were created.

## Current landscape and price observations

| Product/substitute | Type | Buyer/context | Price observation, not WTP | Source |
|---|---|---|---|---|
{table}

### Ownership and scope corrections

BoldTrail says it combines the Inside Real Estate portfolio. BoomTown's current site links to Inside Real Estate, and a [company-issued 20 January 2023 announcement](https://www.prweb.com/releases/inside-real-estate-announces-the-acquisition-of-boomtown-892381427.html) describes its acquisition. Treat them as related offers, not independent firms for market-share counting. Propertybase now presents [Lone Wolf branding](https://propertybase.lwolf.com/); do not assume it shares that same owner merely because it is another real-estate CRM. Farvision's no-www official domain worked after the www root failed; Freshsales' current `/crm/pricing/` page worked after an older sales-pricing URL redirected to a corporate home page.

Published prices are commercial benchmarks, not willingness to buy an additional WefyLabs subscription. Annual display rates, promotional Starter prices, minimum five-user Sell.Do quotes, communication fees, AI credits, onboarding and overlapping contracts materially affect comparison. No “cheaper worldwide” conclusion is supportable.

## Customer evidence and why users stay

Every row in `complaints.csv` records date/access context, source, one observed report, impacted buyer, confidence, unestablished frequency and counterevidence. The count **one** describes what was seen; reviewer identity/customer status, version and independence are unverified. Several exact dates are unknown; relative ages vary across renders. Do not invent dates or counts to meet a report format. Review platforms and Reddit can contain promotional or selectively dissatisfied content.

{observed}

### Five hypotheses with the best available reported support

1. Some teams may pay for **predictable onboarding and a narrow acceptance contract**, rather than another broad feature bundle (LeadSquared dated setup/service reports). Observe their last actual implementation before proposing a product.
2. Some users may value **faster accountable support**, but isolated Lofty/FUB reports conflict with positive experiences; WefyLabs has no demonstrated service advantage.
3. **Mobile update/dedup correctness** may matter for field users; one LeadSquared report is a test lead, not a proven current defect. Benchmark the same device/network workflow.
4. **Transparent total seat/usage/provider cost** may matter; FUB add-on objections coexist with praise for its integrated workflow. A small overlay can increase total spend and fail this test.
5. **Reversible short pilots** may reduce perceived switching risk; a historical Lofty contract complaint does not establish current universal terms. Obtain current written terms and actual buyer preferences.

No credible evidence here says incumbents universally lack verified visits, human approval, AI, WhatsApp, dedup or attribution. “Not found on the reviewed page” remains `UNKNOWN`. Product opportunity exists only if the exact workflow beats a correctly configured incumbent at matched buyer/market/price, and buyers pay for incremental value.

## Switching barriers, incumbent response and next research

`INFERRED` barriers: historical conversations, field mappings, portal/telephony permissions, listings, mobile habits, brokerage training, contracts, data exports and trust. Incumbents can bundle a visible workflow or have integrators implement it. Price discount alone does not compensate data risk, especially while WefyLabs has known P0 flaws.

Before battlecards become sales claims: obtain permissioned demo/trial access, run identical synthetic failure and export tasks, inspect actual entitlements/API contracts, validate support/onboarding promises and compare observed outcomes. These are unavailable today. Stage 18/19 will extend the feature matrix and hypothesis/claim register, retaining honest unknowns.
"""
    (OUT / "09_competitors_and_weaknesses.md").write_text(text, encoding="utf-8")
    finish(9, "docs/audit/v5/09_competitors_and_weaknesses.md", limitations=["No competitor trial/independent performance benchmark", "Customer reports sparse/identity and frequency unverified", "Dynamic/quote pricing and country rights remain unknown"])
    print(f"Stage 9: {len(vendors)} offers, {len(reports)} reported observations; no unsupported missing-feature claims")


if __name__ == "__main__":
    main()
