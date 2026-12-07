"""Record confirmed component reproductions without claiming fixed behavior."""
from v5_ledger import finding, finish

CASES = [
    ("001", "Rejected candidates re-enter legacy recommendation output", "apps/api/app/modules/recommendation/service.py", "PropertyRecommendationService.generate_recommendations", "89-100", "P0", "FIX", "ASSUMPTION 1-2", "Real service/filter: INR 200 property with INR 100 budget yields filtered_candidates_count=0 and one returned item. Retrieval/scoring/explanation/DB mocked.", "Buyer may receive a property outside stated hard constraints.", "test_reproduces_rejected_candidate_returned_with_false_confidence_and_fx"),
    ("002", "Legacy recommendation confidence and AED normalization misrepresent output", "apps/api/app/modules/recommendation/service.py", "RecommendationItemDTO construction", "133-137", "P0", "FIX", "ASSUMPTION 1-2", "Same regression returns recommendation_confidence=0.95 and normalized_price_aed=200 for INR 200 input, without conversion.", "User-visible estimates can look calibrated and converted when they are not.", "test_reproduces_rejected_candidate_returned_with_false_confidence_and_fx"),
    ("003", "Unknown currency silently converts to AED at parity", "apps/api/app/modules/property_recommendation/currency_converter.py", "DecimalCurrencyConverter.convert_to_aed", "42-50", "P0", "FIX", "ASSUMPTION 1", "Real converter: Money.of('100','XYZ') returns AED 100.00 without rejecting unavailable FX.", "Hard-budget eligibility can use unsupported conversions.", "test_reproduces_unknown_currency_silently_converted_at_parity"),
    ("004", "FX error falls back to comparing incompatible currency magnitudes", "apps/api/app/modules/property_recommendation/hard_filter.py", "HardConstraintEngine.filter_candidates", "76-80", "P0", "FIX", "ASSUMPTION 1", "Real hard filter with injected FX RuntimeError accepts USD 90 listing under INR 100 cap using raw comparison; no provider called.", "Unavailable conversion can silently admit ineligible inventory.", "test_reproduces_fx_error_fallback_accepts_wrong_currency_numeric_budget"),
    ("005", "Unconfigured Microsoft adapter returns unlabeled confirmed simulated event", "apps/api/app/modules/calendar/providers/microsoft_provider.py", "MicrosoftGraphCalendarProvider.create_event", "89-98;134-137", "P2", "HIDE", "ASSUMPTION 1-2", "Real adapter without token returns status=confirmed and ms_graph_* fabricated ID. Factory currently selects Mock/Google, not Microsoft; mounted production path not demonstrated.", "Future activation could mislead users about external appointment confirmation; no current customer exploitation claimed.", "test_reproduces_microsoft_without_token_returns_free_and_simulated_event"),
]

for suffix, title, path, symbol, lines, severity, action, effort, evidence, impact, test in CASES:
    finding({"id": f"V5-S4-{suffix}", "stage": 4, "title": title, "file_path": path, "symbol_or_route": symbol,
             "line_range": lines, "status_label": "BROKEN", "evidence": evidence + f" Executed tests/audit/test_v5_regressions.py::{test}; log docs/audit/v5/test_v5_regressions.log.",
             "customer_impact": impact, "severity": severity, "confidence": "H", "recommended_action": action,
             "effort_dev_days": effort, "dependencies": ["Stage 32 scoped approval", "Fail-before/pass-after behavior regression"],
             "reproduction_scope": "local component; doubles disclosed; no production/provider access"})

finish(4, "docs/audit/v5/04_deep_dive_inspections.md", limitations=["Ownership hypotheses awaiting Stage 5 tests", "PostgreSQL races and live providers unverified"])
