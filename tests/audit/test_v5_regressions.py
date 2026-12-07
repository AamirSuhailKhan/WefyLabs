"""Local reproductions of observed defects; a passing reproduction is not a fix.

Run through scripts/audit/v5_run_tests.py so no application env is inherited.
"""
import os
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

if os.environ.get("ENV") != "testing" or os.environ.get("DATABASE_URL") != "sqlite+aiosqlite:///:memory:":
    raise RuntimeError("Use the isolated v5_run_tests.py audit runner")

from app.modules.calendar.exceptions import CalendarNotConnected
from app.modules.calendar.providers.google_provider import GoogleCalendarProvider
from app.modules.calendar.providers.microsoft_provider import (
    MicrosoftGraphCalendarProvider,
)
from app.modules.global_.currencies.money import Money
from app.modules.property_recommendation.currency_converter import (
    DecimalCurrencyConverter,
)
from app.modules.property_recommendation.dto import NormalizedRequirementsDTO
from app.modules.property_recommendation.hard_filter import (
    HardConstraintEngine as NewHardFilter,
)
from app.modules.recommendation.dto.recommendation_schemas import (
    RecommendationRequestDTO,
    ScoreBreakdownDTO,
)
from app.modules.recommendation.service import PropertyRecommendationService


def database_double():
    db = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    return db


class MatchingAndCalendarReproductions(unittest.IsolatedAsyncioTestCase):
    async def test_reproduces_rejected_candidate_returned_with_false_confidence_and_fx(self):
        # Real service + real hard filter; retrieval/scoring/explanation/DB are doubles.
        service = PropertyRecommendationService(database_double())
        profile = SimpleNamespace(max_budget=100, budget_flexibility_pct=0, currency="INR",
                                  min_bedrooms=1, max_bedrooms=3, excluded_developers=[], excluded_locations=[])
        prop = SimpleNamespace(id=uuid.uuid4(), title="Synthetic over-budget unit", price=200, currency="INR",
                               status="available", bedrooms=2, bathrooms=2, built_up_area_sqft=800,
                               city="Synthetic city", locality="Synthetic locality", project_name="Synthetic project",
                               building_name="Synthetic building", amenities=[])
        service.profile_builder.get_or_create_profile = AsyncMock(return_value=profile)
        service.retrieval_service.retrieve_candidates = AsyncMock(return_value=[prop])
        breakdown = ScoreBreakdownDTO(**dict.fromkeys(ScoreBreakdownDTO.model_fields, 0.0))
        service.scorer.calculate_score = MagicMock(return_value=(50.0, breakdown))
        service.reranker.rerank_and_tag = MagicMock(side_effect=lambda values, **kwargs: values)
        service.explanation_builder.build_explanation = MagicMock(return_value={
            "strong_matches": [], "weak_matches": [], "tradeoffs": [], "agent_talking_points": [], "suggested_next_action": "review"})
        response = await service.generate_recommendations(RecommendationRequestDTO(lead_id=str(uuid.uuid4())), str(uuid.uuid4()), str(uuid.uuid4()))
        self.assertEqual(response.filtered_candidates_count, 0)
        self.assertEqual(len(response.items), 1, "Current bug reproduction: rejected inventory returns to results")
        self.assertEqual(response.items[0].recommendation_confidence, 0.95)
        self.assertEqual(response.items[0].normalized_price_aed, 200)
        self.assertNotEqual(response.items[0].normalized_price_aed, 200 * 0.0442)

    def test_reproduces_unknown_currency_silently_converted_at_parity(self):
        result = DecimalCurrencyConverter().convert_to_aed(Money.of("100", "XYZ"))
        self.assertEqual(result.currency_code, "AED")
        self.assertEqual(result.amount, Decimal("100.00"))

    def test_reproduces_fx_error_fallback_accepts_wrong_currency_numeric_budget(self):
        fx = MagicMock()
        fx.convert.side_effect = RuntimeError("Synthetic missing FX evidence")
        prop = SimpleNamespace(id=uuid.uuid4(), title="Synthetic USD unit", status="available", price=90,
                               currency_code="USD", bedrooms=2, locality="Synthetic", project_name="Synthetic")
        requirements = NormalizedRequirementsDTO(max_budget=100, currency="INR", min_bedrooms=1, max_bedrooms=3)
        accepted, rejected = NewHardFilter(fx).filter_candidates([prop], requirements, flexibility_pct=0)
        self.assertEqual(rejected, [])
        self.assertEqual(accepted, [prop], "Current bug: unavailable FX falls back to raw incompatible currencies")

    async def test_reproduces_microsoft_without_token_returns_free_and_simulated_event(self):
        provider = MicrosoftGraphCalendarProvider()
        start = datetime.now(UTC) + timedelta(days=1)
        self.assertEqual(await provider.get_availability("synthetic@example.invalid", start, start + timedelta(hours=1)), [])
        event = await provider.create_event("synthetic@example.invalid", "Synthetic visit", start, start + timedelta(hours=1))
        self.assertTrue(event, "Current unconfigured provider returns an event result")
        self.assertIsInstance(event, dict)
        self.assertEqual(event["status"], "confirmed")
        self.assertTrue(event["external_event_id"].startswith("ms_graph_"))
        self.assertNotIn("simulated", event, "Current response does not label the simulated confirmation")

    async def test_google_without_token_fails_before_network_call(self):
        start = datetime.now(UTC)
        with self.assertRaises(CalendarNotConnected):
            await GoogleCalendarProvider().get_availability("synthetic@example.invalid", start, start + timedelta(hours=1))
