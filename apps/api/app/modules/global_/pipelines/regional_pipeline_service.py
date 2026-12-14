"""
RegionalPipelineService — Market-Configurable Pipeline Stage Engine
====================================================================
Replaces hardcoded pipeline stage enums with DB-driven configurable pipelines.

Example:
  India: New → Qualified → Site Visit → Negotiation → Booked → Won
  UAE:   New → Qualified → Viewing → Offer → Reservation → Closed → Won

Rules:
  - Stage transitions validated against allowed_next_stages
  - Hardcoded stage checks (e.g. `if stage == "Site Visit"`) are PROHIBITED
  - Terminal stages cannot transition further
  - Won/Lost are always terminal
  - Pipelines are versioned — historical records retain original stage
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional, Dict, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

logger = logging.getLogger(__name__)


@dataclass
class PipelineStageInfo:
    stage_key: str
    label: str
    sort_order: int
    is_terminal: bool
    is_won: bool
    allowed_next_stages: List[str]
    pipeline_id: str


@dataclass
class StageTransitionResult:
    success: bool
    from_stage: str
    to_stage: str
    message: str
    blocked_reason: Optional[str] = None


class RegionalPipelineService:
    """
    Manages pipeline stage lookups and transition validations per market.

    Usage:
        service = RegionalPipelineService(db)
        stages = await service.get_pipeline_stages(market_id="dubai", org_id="org-1")
        result = await service.validate_transition("new", "viewing", market_id="dubai", org_id="org-1")
    """

    def __init__(self, db: AsyncSession):
        self._db = db
        self._stage_cache: Dict[Tuple[str, str, Optional[str]], List[PipelineStageInfo]] = {}

    async def get_default_pipeline(
        self,
        market_id: Optional[str] = None,
        organization_id: Optional[str] = None,
    ) -> Optional[str]:
        """Return the default pipeline ID for a market/org."""
        from app.models.global_models import RegionalPipeline
        # Current pipelines require organization ownership; no public templates exist.
        if not organization_id:
            return None
        conditions = [RegionalPipeline.is_default == True, RegionalPipeline.is_active == True]
        conditions.append(RegionalPipeline.organization_id == UUID(str(organization_id)))
        if market_id:
            conditions.append(RegionalPipeline.market_id == UUID(str(market_id)))

        stmt = select(RegionalPipeline).where(and_(*conditions)).limit(1)
        result = await self._db.execute(stmt)
        pipeline = result.scalar_one_or_none()
        return str(pipeline.id) if pipeline else None

    async def get_pipeline_stages(
        self,
        pipeline_id: Optional[str] = None,
        market_id: Optional[str] = None,
        organization_id: Optional[str] = None,
    ) -> List[PipelineStageInfo]:
        """
        Return all stages for a pipeline, ordered by sort_order.
        Falls back to default pipeline for market/org if pipeline_id not given.
        """
        if not organization_id:
            return []
        if not pipeline_id:
            pipeline_id = await self.get_default_pipeline(market_id, organization_id)

        if not pipeline_id:
            logger.warning(f"[PipelineService] No pipeline found for market={market_id} org={organization_id}. Returning empty.")
            return []

        cache_key = (str(pipeline_id), str(organization_id), str(market_id) if market_id else None)
        if cache_key in self._stage_cache:
            return self._stage_cache[cache_key]

        from app.models.global_models import RegionalPipeline, RegionalPipelineStage
        stmt = (
            select(RegionalPipelineStage)
            .join(RegionalPipeline, RegionalPipeline.id == RegionalPipelineStage.pipeline_id)
            .where(RegionalPipelineStage.pipeline_id == UUID(str(pipeline_id)),
                   RegionalPipeline.organization_id == UUID(str(organization_id)),
                   RegionalPipeline.is_active.is_(True))
            .order_by(RegionalPipelineStage.order_index)
        )
        if market_id:
            stmt = stmt.where(RegionalPipeline.market_id == UUID(str(market_id)))
        result = await self._db.execute(stmt)
        rows = result.scalars().all()

        stages = [
            PipelineStageInfo(
                stage_key=row.stage_key,
                label=row.stage_label,
                sort_order=row.order_index,
                is_terminal=row.is_terminal or row.is_won or row.stage_type in {"closed_won", "closed_lost"},
                is_won=row.is_won or row.stage_type == "closed_won",
                allowed_next_stages=list(row.allowed_next_stage_keys or []),
                pipeline_id=str(row.pipeline_id),
            )
            for row in rows
        ]

        self._stage_cache[cache_key] = stages
        return stages

    async def validate_transition(
        self,
        from_stage_key: str,
        to_stage_key: str,
        pipeline_id: Optional[str] = None,
        market_id: Optional[str] = None,
        organization_id: Optional[str] = None,
    ) -> StageTransitionResult:
        """
        Validate whether a stage transition is permitted.

        Enforcement rules:
        - Same stage transition is always valid (no-op)
        - Terminal stages cannot transition to anything
        - Only allowed_next_stages transitions are permitted
        - Both stages must exist in the pipeline
        """
        # Same stage — no-op is always valid
        if from_stage_key == to_stage_key:
            return StageTransitionResult(
                success=True,
                from_stage=from_stage_key,
                to_stage=to_stage_key,
                message="Same stage — no-op.",
            )

        stages = await self.get_pipeline_stages(pipeline_id, market_id, organization_id)

        if not stages:
            # No pipeline configured — permissive fallback (log warning)
            logger.warning(f"[PipelineService] No stages configured — transition {from_stage_key}→{to_stage_key} not validated.")
            return StageTransitionResult(
                success=True,
                from_stage=from_stage_key,
                to_stage=to_stage_key,
                message="No pipeline configured — transition permitted (unvalidated).",
            )

        stage_map: Dict[str, PipelineStageInfo] = {s.stage_key: s for s in stages}

        # Same stage — no-op is always valid
        if from_stage_key == to_stage_key:
            return StageTransitionResult(
                success=True,
                from_stage=from_stage_key,
                to_stage=to_stage_key,
                message="Same stage — no-op.",
            )

        # from_stage must exist
        from_stage = stage_map.get(from_stage_key)
        if not from_stage:
            return StageTransitionResult(
                success=False,
                from_stage=from_stage_key,
                to_stage=to_stage_key,
                message=f"Stage '{from_stage_key}' not found in pipeline.",
                blocked_reason="INVALID_FROM_STAGE",
            )

        # to_stage must exist
        if to_stage_key not in stage_map:
            return StageTransitionResult(
                success=False,
                from_stage=from_stage_key,
                to_stage=to_stage_key,
                message=f"Stage '{to_stage_key}' not found in pipeline.",
                blocked_reason="INVALID_TO_STAGE",
            )

        # Terminal stage cannot go anywhere
        if from_stage.is_terminal:
            return StageTransitionResult(
                success=False,
                from_stage=from_stage_key,
                to_stage=to_stage_key,
                message=f"Stage '{from_stage_key}' is terminal — cannot transition.",
                blocked_reason="TERMINAL_STAGE",
            )

        # Check allowed next stages
        if from_stage.allowed_next_stages and to_stage_key not in from_stage.allowed_next_stages:
            return StageTransitionResult(
                success=False,
                from_stage=from_stage_key,
                to_stage=to_stage_key,
                message=f"Transition '{from_stage_key}' → '{to_stage_key}' not allowed. Allowed: {from_stage.allowed_next_stages}",
                blocked_reason="TRANSITION_NOT_ALLOWED",
            )

        return StageTransitionResult(
            success=True,
            from_stage=from_stage_key,
            to_stage=to_stage_key,
            message="Transition permitted.",
        )

    async def get_stage_info(
        self,
        stage_key: str,
        pipeline_id: Optional[str] = None,
        market_id: Optional[str] = None,
        organization_id: Optional[str] = None,
    ) -> Optional[PipelineStageInfo]:
        """Get metadata for a specific stage."""
        stages = await self.get_pipeline_stages(pipeline_id, market_id, organization_id)
        return next((s for s in stages if s.stage_key == stage_key), None)

    async def get_initial_stage(
        self,
        pipeline_id: Optional[str] = None,
        market_id: Optional[str] = None,
        organization_id: Optional[str] = None,
    ) -> Optional[str]:
        """Return the first (lowest sort_order) stage key for a pipeline."""
        stages = await self.get_pipeline_stages(pipeline_id, market_id, organization_id)
        return stages[0].stage_key if stages else None

    async def seed_default_pipelines(self, organization_id: Optional[str] = None):
        """
        Seed built-in market pipelines for India and UAE.
        Called during market activation for an explicitly bound organization.
        Only existing enabled market configurations are eligible; this does not
        enable a country, market, provider or release gate.
        """
        from app.models.global_models import (
            Country, Market, MarketConfiguration, RegionalPipeline, RegionalPipelineStage,
        )

        if not organization_id:
            raise ValueError("Pipeline seeding requires organization_id")
        org_uuid = UUID(str(organization_id))

        india_stages = [
            {"stage_key": "new",          "label": "New",          "sort_order": 0, "is_terminal": False, "is_won": False, "allowed_next_stages": ["qualified", "disqualified"]},
            {"stage_key": "qualified",    "label": "Qualified",    "sort_order": 1, "is_terminal": False, "is_won": False, "allowed_next_stages": ["site_visit", "disqualified"]},
            {"stage_key": "site_visit",   "label": "Site Visit",   "sort_order": 2, "is_terminal": False, "is_won": False, "allowed_next_stages": ["negotiation", "disqualified"]},
            {"stage_key": "negotiation",  "label": "Negotiation",  "sort_order": 3, "is_terminal": False, "is_won": False, "allowed_next_stages": ["booked", "disqualified"]},
            {"stage_key": "booked",       "label": "Booked",       "sort_order": 4, "is_terminal": False, "is_won": False, "allowed_next_stages": ["won", "lost"]},
            {"stage_key": "won",          "label": "Won",          "sort_order": 5, "is_terminal": True,  "is_won": True,  "allowed_next_stages": []},
            {"stage_key": "lost",         "label": "Lost",         "sort_order": 6, "is_terminal": True,  "is_won": False, "allowed_next_stages": []},
            {"stage_key": "disqualified", "label": "Disqualified", "sort_order": 7, "is_terminal": True,  "is_won": False, "allowed_next_stages": []},
        ]

        uae_stages = [
            {"stage_key": "new",         "label": "New",         "sort_order": 0, "is_terminal": False, "is_won": False, "allowed_next_stages": ["qualified", "disqualified"]},
            {"stage_key": "qualified",   "label": "Qualified",   "sort_order": 1, "is_terminal": False, "is_won": False, "allowed_next_stages": ["viewing", "disqualified"]},
            {"stage_key": "viewing",     "label": "Viewing",     "sort_order": 2, "is_terminal": False, "is_won": False, "allowed_next_stages": ["offer", "disqualified"]},
            {"stage_key": "offer",       "label": "Offer",       "sort_order": 3, "is_terminal": False, "is_won": False, "allowed_next_stages": ["reservation", "disqualified"]},
            {"stage_key": "reservation", "label": "Reservation", "sort_order": 4, "is_terminal": False, "is_won": False, "allowed_next_stages": ["closed", "lost"]},
            {"stage_key": "closed",      "label": "Closed",      "sort_order": 5, "is_terminal": True,  "is_won": True,  "allowed_next_stages": []},
            {"stage_key": "lost",        "label": "Lost",        "sort_order": 6, "is_terminal": True,  "is_won": False, "allowed_next_stages": []},
            {"stage_key": "disqualified","label": "Disqualified","sort_order": 7, "is_terminal": True,  "is_won": False, "allowed_next_stages": []},
        ]

        market_pipeline_map = [
            ("IN", "India Residential", "india-residential", india_stages),
            ("AE", "Dubai Freehold", "dubai-freehold", uae_stages),
        ]

        for country_iso, pipeline_name, slug, stage_defs in market_pipeline_map:
            # Templates are tenant-owned, never implicitly shared across tenants.
            market_stmt = (
                select(Market)
                .join(Country, Country.id == Market.country_id)
                .join(MarketConfiguration, MarketConfiguration.market_id == Market.id)
                .where(Country.iso_alpha2 == country_iso, Country.is_enabled.is_(True),
                       Market.is_enabled.is_(True), MarketConfiguration.is_enabled.is_(True),
                       MarketConfiguration.organization_id == org_uuid)
                .order_by(Market.id)
                .limit(1)
            )
            market = (await self._db.execute(market_stmt)).scalar_one_or_none()
            if market is None:
                continue
            existing = await self._db.scalar(select(RegionalPipeline.id).where(
                RegionalPipeline.organization_id == org_uuid,
                RegionalPipeline.market_id == market.id,
                RegionalPipeline.slug == slug,
            ).limit(1))
            if existing is not None:
                continue
            pipeline = RegionalPipeline(
                organization_id=org_uuid,
                market_id=market.id,
                country_id=market.country_id,
                name=pipeline_name,
                slug=slug,
                is_default=True,
                is_active=True,
            )
            self._db.add(pipeline)
            await self._db.flush()

            for sd in stage_defs:
                self._db.add(RegionalPipelineStage(
                    pipeline_id=pipeline.id,
                    stage_key=sd["stage_key"],
                    stage_label=sd["label"],
                    order_index=sd["sort_order"],
                    allowed_next_stage_keys=sd["allowed_next_stages"],
                    is_terminal=sd["is_terminal"],
                    is_won=sd["is_won"],
                    stage_type="closed_won" if sd["is_won"] else "closed_lost" if sd["is_terminal"] else "open",
                ))

        await self._db.flush()
        logger.info("[PipelineService] Eligible tenant market pipeline templates seeded.")
