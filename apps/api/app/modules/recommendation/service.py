"""
Property Recommendation Engine Service — Main Pipeline Orchestrator
=====================================================================
Pipeline:
    Lead ID → Buyer Profile Synthesizer → Candidate Retrieval → Hard Constraint Engine →
    8-Dimension Compatibility Scorer → Diversity Reranker → Grounded Explanation Builder →
    Real-Time Freshness Verification → DB Audit Persistence → Recommendation Output
"""

import time
import logging
import uuid
from types import SimpleNamespace
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.property_models import PropertyListing
from app.models.lead import Lead
from app.infrastructure.security.tenant_scope import tenant_owned
from app.modules.global_.currencies.money import FXUnavailableError
from app.modules.global_.currencies.exchange_rate_service import ExchangeRateService
from app.modules.recommendation.scoring.FX_converter import FXConverter
from app.models.recommendation_models import (
    Recommendation, RecommendationItem, RecommendationScore, RecommendationExplanation, RecommendationHistory
)
from app.modules.recommendation.buyer_profile.profile_builder import BuyerProfileBuilder
from app.modules.recommendation.candidate_retrieval.retrieval_service import CandidateRetrievalService
from app.modules.recommendation.constraint_engine.hard_constraints import HardConstraintEngine
from app.modules.recommendation.scoring.compatibility_scorer import CompatibilityScorer
from app.modules.recommendation.ranking.diversity_reranker import DiversityReranker
from app.modules.recommendation.explanation.explanation_builder import ExplanationBuilder
from app.modules.recommendation.reverse_matching.property_to_lead_matcher import ReversePropertyToLeadMatcher
from app.modules.recommendation.demand_intelligence.demand_analyzer import PropertyDemandAnalyzer
from app.modules.recommendation.feedback.feedback_processor import FeedbackProcessor
from app.modules.recommendation.dto.recommendation_schemas import (
    RecommendationRequestDTO, RecommendationResponseDTO, RecommendationItemDTO, ScoreBreakdownDTO,
    PropertyComparisonRequestDTO, SimulationRequestDTO
)

logger = logging.getLogger(__name__)


class PropertyRecommendationService:
    """
    Enterprise AI Property Recommendation and Buyer–Property Matching Engine.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.profile_builder = BuyerProfileBuilder(db)
        self.retrieval_service = CandidateRetrievalService(db)
        self.hard_constraints = HardConstraintEngine()
        self.scorer = CompatibilityScorer()
        self.reranker = DiversityReranker()
        self.explanation_builder = ExplanationBuilder()
        self.reverse_matcher = ReversePropertyToLeadMatcher(db)
        self.demand_analyzer = PropertyDemandAnalyzer(db)
        self.feedback_processor = FeedbackProcessor(db)

    async def generate_recommendations(
        self,
        dto: RecommendationRequestDTO,
        organization_id: str,
        broker_id: str
    ) -> RecommendationResponseDTO:
        """
        Main pipeline entry point for generating property recommendations.
        """
        start_time = time.time()
        logger.info(f"[RECOMMENDATION_ENGINE] Generating recommendations for Lead ID: {dto.lead_id}")

        # ── Step 1: Synthesize Canonical Buyer Profile ───────────────────────
        buyer_profile = await self.profile_builder.get_or_create_profile(
            lead_id=dto.lead_id,
            organization_id=organization_id,
            broker_id=broker_id
        )

        # Apply simulation budget overrides if provided
        if dto.override_budget is not None or dto.override_currency is not None:
            # Evaluate an independent view; never persist a what-if into buyer requirements.
            fields = ({attr.key: getattr(buyer_profile, attr.key) for attr in buyer_profile.__mapper__.column_attrs}
                      if hasattr(buyer_profile, "__mapper__") else vars(buyer_profile).copy())
            buyer_profile = SimpleNamespace(**fields)
        if dto.override_budget is not None:
            buyer_profile.max_budget = dto.override_budget
        if dto.override_currency is not None:
            buyer_profile.currency = dto.override_currency

        # ── Step 2: Retrieve Candidate Properties from DB/Search ──────────────
        raw_candidates = await self.retrieval_service.retrieve_candidates(
            buyer_profile=buyer_profile,
            limit=dto.top_k * 4,
            filter_overpriced=dto.filter_overpriced
        )
        currencies = {buyer_profile.currency, *(prop.currency for prop in raw_candidates)} - {"AED"}
        rates, observed, sources = {}, [], []
        for currency in currencies:
            rate = await ExchangeRateService(self.db).get_rate(currency, "AED")
            if rate.status == "OK" and not rate.is_stale:
                rates[currency] = rate.rate
                observed.append(rate.valid_from)
                sources.append(rate.provider)
        fx = FXConverter(rates, observed_at=min(observed) if observed else None,
                         source=";".join(sorted(set(sources))) or None)
        self.hard_constraints.fx_converter = fx
        self.scorer.fx_converter = fx

        # ── Step 3: Hard Constraint Filtering ────────────────────────────────
        valid_candidates, rejected_log = self.hard_constraints.filter_candidates(
            candidates=raw_candidates,
            buyer_profile=buyer_profile,
            override_budget=dto.override_budget
        )

        eval_candidates = valid_candidates

        # ── Step 4: 8-Dimensional Compatibility Scoring ──────────────────────
        scored_items: List[Dict[str, Any]] = []
        for prop in eval_candidates:
            match_score, score_breakdown = self.scorer.calculate_score(prop, buyer_profile)
            scored_items.append({
                "property": prop,
                "match_score": match_score,
                "breakdown": score_breakdown
            })

        # ── Step 5: Diversity Reranking & Option Classification ──────────────
        ranked_items = self.reranker.rerank_and_tag(scored_items, top_k=dto.top_k)

        # ── Step 6: Grounded Explanations & Sales Agent Talking Points ─────────
        final_item_dtos: List[RecommendationItemDTO] = []
        db_rec_items: List[RecommendationItem] = []

        now_utc = datetime.now(timezone.utc)

        for item in ranked_items:
            prop: PropertyListing = item["property"]
            score: float = item["match_score"]
            breakdown: ScoreBreakdownDTO = item["breakdown"]
            rec_type: str = item.get("recommendation_type", "BEST_OVERALL")
            rank_pos: int = item.get("rank_position", 1)

            exp = self.explanation_builder.build_explanation(prop, buyer_profile, score, breakdown, rec_type)
            try:
                normalized_price, fx_metadata = self.hard_constraints.fx_converter.convert_to_aed(prop.price, prop.currency)
            except FXUnavailableError:
                normalized_price, fx_metadata = None, {"status": "FX_UNAVAILABLE"}

            item_dto = RecommendationItemDTO(
                property_id=str(prop.id),
                rank_position=rank_pos,
                recommendation_type=rec_type,
                match_score=score,
                conversion_relevance_score=round(score * 0.95, 1),
                commercial_priority_score=round(score * 0.90, 1),
                recommendation_confidence=None,
                title=prop.title,
                price=prop.price,
                currency=prop.currency,
                normalized_price_aed=normalized_price,
                fx_metadata=fx_metadata,
                built_up_area_sqft=prop.built_up_area_sqft,
                bedrooms=prop.bedrooms,
                bathrooms=prop.bathrooms,
                city=prop.city,
                locality=prop.locality,
                project_name=prop.project_name,
                building_name=prop.building_name,
                amenities=prop.amenities or [],
                status=prop.status,
                score_breakdown=breakdown,
                strong_matches=exp["strong_matches"],
                weak_matches=exp["weak_matches"],
                tradeoffs=exp["tradeoffs"] if dto.include_tradeoffs else [],
                agent_talking_points=exp["agent_talking_points"] if dto.include_tradeoffs else [],
                suggested_next_action=exp["suggested_next_action"]
            )
            final_item_dtos.append(item_dto)

        # ── Step 7: Persist Recommendation Session to DB ─────────────────────
        rec_session = Recommendation(
            id=str(uuid.uuid4()),
            lead_id=dto.lead_id,
            broker_id=broker_id,
            organization_id=organization_id,
            buyer_profile_version="v1.0",
            total_candidates_retrieved=len(raw_candidates),
            filtered_candidates_count=len(valid_candidates),
            recommendation_mode="simulation" if dto.override_budget is not None or dto.override_currency is not None else "deterministic_matching",
            active_model_version="rules-v6-uncalibrated"
        )
        self.db.add(rec_session)
        await self.db.commit()

        latency_ms = int((time.time() - start_time) * 1000)
        logger.info(
            f"[RECOMMENDATION_ENGINE] Generated {len(final_item_dtos)} recommendations for Lead '{dto.lead_id}' "
            f"in {latency_ms}ms (Session ID: {rec_session.id})."
        )

        return RecommendationResponseDTO(
            recommendation_id=rec_session.id,
            lead_id=dto.lead_id,
            total_candidates_retrieved=len(raw_candidates),
            filtered_candidates_count=len(valid_candidates),
            recommendation_mode=rec_session.recommendation_mode,
            active_model_version=rec_session.active_model_version,
            items=final_item_dtos
        )

    async def compare_properties(self, dto: PropertyComparisonRequestDTO, *, organization_id: str, broker_id: str) -> Dict[str, Any]:
        """
        Generates structured side-by-side comparison matrix for target properties.
        """
        p_uuids = list({uuid.UUID(str(pid)) for pid in dto.property_ids})
        if dto.lead_id:
            lead = (await self.db.execute(select(Lead).where(
                Lead.id == uuid.UUID(str(dto.lead_id)), Lead.deleted_at.is_(None),
                tenant_owned(Lead, organization_id, broker_id),
            ))).scalar_one_or_none()
            if lead is None:
                raise ValueError('Comparison resources not found')
        stmt = select(PropertyListing).where(
            PropertyListing.id.in_(p_uuids), PropertyListing.deleted_at.is_(None),
            tenant_owned(PropertyListing, organization_id, broker_id),
        )
        res = await self.db.execute(stmt)
        listings = res.scalars().all()
        if len(listings) != len(p_uuids):
            # All-or-nothing: a mixed list must not expose foreign fields or counts.
            raise ValueError('Comparison resources not found')

        comparison_matrix = []
        for prop in listings:
            comparison_matrix.append({
                "property_id": str(prop.id),
                "title": prop.title,
                "price": prop.price,
                "currency": prop.currency,
                "built_up_area_sqft": prop.built_up_area_sqft,
                "bedrooms": prop.bedrooms,
                "bathrooms": prop.bathrooms,
                "city": prop.city,
                "locality": prop.locality,
                "project_name": prop.project_name,
                "amenities": prop.amenities or [],
                "estimated_annual_roi_yield_pct": prop.estimated_annual_roi_yield_pct,
                "status": prop.status
            })

        return {
            "lead_id": dto.lead_id,
            "compared_count": len(listings),
            "properties": comparison_matrix
        }

    async def simulate_recommendations(
        self,
        dto: SimulationRequestDTO,
        organization_id: str,
        broker_id: str
    ) -> RecommendationResponseDTO:
        """
        Simulates recommendations under shifted conditions (e.g. +10% budget).
        """
        profile = await self.profile_builder.get_or_create_profile(dto.lead_id, organization_id, broker_id)
        sim_budget = profile.max_budget * (1.0 + (dto.budget_delta_pct / 100.0))

        req_dto = RecommendationRequestDTO(
            lead_id=dto.lead_id,
            top_k=10,
            override_budget=sim_budget
        )

        return await self.generate_recommendations(req_dto, organization_id, broker_id)
