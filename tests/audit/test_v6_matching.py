"""Matching invariants. Retrieval/scorer/database doubles are explicit; filters are real."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from app.modules.global_.currencies.money import FXUnavailableError, Money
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
from app.modules.recommendation.scoring.FX_converter import FXConverter
from app.modules.recommendation.service import PropertyRecommendationService


def pipeline(price):
    db=MagicMock();db.commit=AsyncMock();db.refresh=AsyncMock()
    no_rate=MagicMock();no_rate.scalar_one_or_none.return_value=None
    db.execute=AsyncMock(return_value=no_rate)
    service=PropertyRecommendationService(db)
    profile=SimpleNamespace(max_budget=100,budget_flexibility_pct=0,currency='INR',min_bedrooms=1,max_bedrooms=3,
                            excluded_developers=[],excluded_locations=[])
    prop=SimpleNamespace(id=uuid.uuid4(),title='Synthetic INR unit',price=price,currency='INR',status='available',
                         bedrooms=2,bathrooms=2,built_up_area_sqft=800,city='Synthetic',locality='Synthetic',
                         project_name='Synthetic',building_name=None,amenities=[])
    service.profile_builder.get_or_create_profile=AsyncMock(return_value=profile)
    service.retrieval_service.retrieve_candidates=AsyncMock(return_value=[prop])
    breakdown=ScoreBreakdownDTO(**dict.fromkeys(ScoreBreakdownDTO.model_fields,0.0))
    service.scorer.calculate_score=MagicMock(return_value=(50.0,breakdown))
    service.reranker.rerank_and_tag=MagicMock(side_effect=lambda values,**kwargs:values)
    service.explanation_builder.build_explanation=MagicMock(return_value={
        'strong_matches':[],'weak_matches':[],'tradeoffs':[],'agent_talking_points':[],'suggested_next_action':'review'})
    return service


class SafeMatchingTests(unittest.IsolatedAsyncioTestCase):
    async def test_rejected_candidates_never_reenter_results(self):
        service=pipeline(200)
        response=await service.generate_recommendations(RecommendationRequestDTO(lead_id=str(uuid.uuid4())),str(uuid.uuid4()),str(uuid.uuid4()))
        self.assertEqual(response.filtered_candidates_count,0)
        self.assertEqual(response.items,[])
        service.scorer.calculate_score.assert_not_called()

    async def test_same_currency_match_does_not_invent_aed_or_probability(self):
        service=pipeline(90)
        response=await service.generate_recommendations(RecommendationRequestDTO(lead_id=str(uuid.uuid4())),str(uuid.uuid4()),str(uuid.uuid4()))
        self.assertEqual(len(response.items),1)
        self.assertIsNone(response.items[0].recommendation_confidence)
        self.assertIsNone(response.items[0].normalized_price_aed)
        self.assertEqual(response.items[0].currency,'INR')
        self.assertEqual(response.items[0].fx_metadata['status'],'FX_UNAVAILABLE')

    def test_unknown_currency_never_uses_parity_in_either_converter(self):
        with self.assertRaises(FXUnavailableError):
            DecimalCurrencyConverter().convert_to_aed(Money.of('100','XYZ'))
        with self.assertRaises(FXUnavailableError):
            FXConverter().convert_to_aed(100,'XYZ')

    def test_fx_failure_excludes_cross_currency_candidate(self):
        fx=MagicMock();fx.convert.side_effect=FXUnavailableError('USD','INR')
        prop=SimpleNamespace(id=uuid.uuid4(),title='USD90',status='available',price=90,currency_code='USD',
                             bedrooms=2,locality='Synthetic',project_name='Synthetic')
        requirements=NormalizedRequirementsDTO(max_budget=100,currency='INR',min_bedrooms=1,max_bedrooms=3)
        valid,rejected=NewHardFilter(fx).filter_candidates([prop],requirements,flexibility_pct=0)
        self.assertEqual(valid,[])
        self.assertTrue(rejected)
        self.assertIn('FX',str(rejected))

    def test_dated_snapshot_conversion_and_expired_missing_invalid_rates(self):
        now=datetime.now(UTC)
        converter=FXConverter({'INR':Decimal('0.0442')},observed_at=now,source='SYNTHETIC_TEST_RATE')
        value,meta=converter.convert_to_aed(10000000,'INR')
        self.assertEqual(Decimal(str(value)),Decimal(442000))
        self.assertEqual(meta['fx_source'],'SYNTHETIC_TEST_RATE')
        self.assertEqual(meta['fx_timestamp'],now.isoformat())
        self.assertNotIn('confidence',meta)
        for service in [FXConverter({'INR':.0442},observed_at=now-timedelta(hours=2),source='SYNTHETIC'),
                        FXConverter({'INR':.0442}),FXConverter({'INR':0},observed_at=now,source='SYNTHETIC')]:
            with self.assertRaises(FXUnavailableError):
                service.convert_to_aed(100,'INR')
        with self.assertRaises(FXUnavailableError):
            converter.convert(100,'INR','USD')
        self.assertEqual(DecimalCurrencyConverter().convert(Money.of('100','INR'),'INR').amount,Decimal(100))
