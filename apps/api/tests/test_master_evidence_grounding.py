import pytest
from app.modules.prospect_intelligence.services.prospect_ai_extractor import parse_numeric_budget_heuristics, ProspectAIExtractor


@pytest.mark.parametrize("text", [
    "Lead Name: Synthetic Buyer 34068367",
    "Phone: +919234068367",
    "I need a 2 BHK apartment of 1200 sqft",
    "The community has 2 million square feet of space",
    "Our account has 2 million followers",
])
def test_identifiers_and_property_sizes_are_not_budgets(text):
    minimum, maximum, _ = parse_numeric_budget_heuristics(text)
    assert minimum is None and maximum is None


@pytest.mark.parametrize("text,expected", [
    ("My budget is 60–80 lakh", (6000000, 8000000, "INR")),
    ("My budget is AED 2 million", (2000000, 2000000, "AED")),
    ("Budget under 750000 INR", (None, 750000, "INR")),
    ("Phone +919234068367. Budget 1000000000 INR", (1000000000, 1000000000, "INR")),
])
def test_stated_budget_preserves_actual_bounds_without_invented_tolerance(text, expected):
    assert parse_numeric_budget_heuristics(text) == expected


@pytest.mark.asyncio
async def test_missing_financial_evidence_stays_unknown():
    result = await ProspectAIExtractor.extract_prospect_intelligence("Please contact me about an apartment.")
    assert result.budget_min is None and result.budget_max is None
    assert "budget" not in result.evidence_snippets
