"""
Part 11 — Revenue Intelligence Router
=======================================
7 FastAPI endpoints providing the Revenue Intelligence Layer.

All endpoints:
  - Require authenticated broker (JWT)
  - Are scoped to the authenticated broker's organization_id
  - Return safe empty state when no data exists (never 500 on zero rows)
  - Label all estimate fields clearly in response bodies
"""
from __future__ import annotations

import uuid
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import TenantContext, get_current_broker, get_current_tenant
from app.infrastructure.security.lead_read_access import require_workspace
from app.models.broker import Broker
from app.modules.revenue_intelligence.access import require_report
from app.modules.revenue_intelligence.service import RevenueIntelligenceService
from app.modules.revenue_intelligence.dto import (
    FunnelSummaryDTO,
    LeakageReportDTO,
    OutcomeSummaryDTO,
    AttributionReportDTO,
    LearningLoopSummaryDTO,
    SnapshotCaptureRequestDTO,
    FunnelSnapshotDTO,
    SnapshotListDTO,
    RevenueOverviewDTO,
    DataQualityReportDTO,
    LeadRevenueJourneyDTO,
    PropertyRevenueJourneyDTO,
    TeamIntelligenceDTO,
    UnavailableEvidenceDTO,
)

logger = logging.getLogger("wefylabs.revenue_intelligence.router")

router = APIRouter(
    prefix="/api/v1/revenue-intelligence",
    tags=["Revenue Intelligence"],
)


async def get_revenue_org_id(
    response: Response,
    db: AsyncSession = Depends(get_db),
    tenant: TenantContext = Depends(get_current_tenant),
) -> uuid.UUID:
    """Resolve a current member's selected, nondeleted workspace without fallback."""
    response.headers['Cache-Control'] = 'no-store'
    organization_id, _, _ = await require_workspace(db, tenant.organization_id, tenant.broker_id)
    return organization_id


async def get_revenue_report_org_id(
    org_id: uuid.UUID = Depends(get_revenue_org_id),
    db: AsyncSession = Depends(get_db),
    tenant: TenantContext = Depends(get_current_tenant),
) -> uuid.UUID:
    await require_report(db, org_id, tenant.broker_id)
    return org_id


def _parse_date(raw: Optional[str], field_name: str) -> Optional[datetime]:
    """Parse ISO date string to datetime. Raises 422 on bad format."""
    if raw is None:
        return None
    try:
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid date format for '{field_name}'. Use ISO 8601 (e.g. 2026-01-01 or 2026-01-01T00:00:00Z).",
        )


def _snap_to_dto(snap) -> dict:
    return {
        "id": str(snap.id),
        "organization_id": str(snap.organization_id),
        "period_type": snap.period_type,
        "snapshot_date": snap.snapshot_date.isoformat(),
        "total_leads": snap.total_leads,
        "leads_new": snap.leads_new,
        "leads_contacted": snap.leads_contacted,
        "leads_qualified": snap.leads_qualified,
        "leads_site_visit": snap.leads_site_visit,
        "leads_negotiation": snap.leads_negotiation,
        "leads_converted": snap.leads_converted,
        "leads_lost": snap.leads_lost,
        "active_opportunities": snap.active_opportunities,
        "estimated_pipeline_value_estimate": snap.estimated_pipeline_value,
        "confirmed_revenue": snap.confirmed_revenue,
        "metrics": snap.metrics or {},
        "created_at": snap.created_at.isoformat() if snap.created_at else None,
        "updated_at": snap.updated_at.isoformat() if snap.updated_at else None,
    }


# ──────────────────────────────────────────────────────────────────────────────
# 1. Funnel Summary
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/funnel",
    response_model=FunnelSummaryDTO,
    summary="Recorded Contact Status Counts",
    description=(
        "Stage-by-stage lead counts and conversion rates for the authenticated organisation. "
        "All conversion rates are computed from real data — if a stage has zero leads, "
        "the rate to the next stage is returned as null."
    ),
)
async def get_funnel_summary(
    date_from: Optional[str] = Query(None, description="ISO 8601 start date filter"),
    date_to: Optional[str] = Query(None, description="ISO 8601 end date filter"),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    df = _parse_date(date_from, "date_from")
    dt = _parse_date(date_to, "date_to")
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        result = await svc.funnel.get_funnel_summary(
            organization_id=org_id,
            date_from=df,
            date_to=dt,
        )
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:funnel] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Revenue funnel computation failed.")


# ──────────────────────────────────────────────────────────────────────────────
# 2. Leakage Report
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/leakage",
    response_model=LeakageReportDTO,
    summary="Recorded Lost-Status / Old-Update Candidates",
    description=(
        "Counts current recorded lost labels or old update timestamps. "
        "These are not verified loss events, stage durations or missed contact. "
        "No historical writes; financial and loss evidence are unavailable."
    ),
)
async def get_leakage_report(
    staleness_days: int = Query(14, ge=1, le=365, description="Days without update before a lead is considered stale"),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    df = _parse_date(date_from, "date_from")
    dt = _parse_date(date_to, "date_to")
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        result = await svc.leakage.get_leakage_report(
            organization_id=org_id,
            staleness_days=staleness_days,
            date_from=df,
            date_to=dt,
        )
        await db.commit()
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:leakage] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Leakage detection failed.")


# ──────────────────────────────────────────────────────────────────────────────
# 3. Outcome Summary
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/outcomes",
    response_model=OutcomeSummaryDTO,
    summary="Recorded Feedback Labels and Commission Stages",
    description=(
        "Counts recorded feedback labels and eligible commission-stage rows. "
        "Win rates, verified positive/negative outcomes, completed deals and score-at-win are unavailable."
    ),
)
async def get_outcome_summary(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    df = _parse_date(date_from, "date_from")
    dt = _parse_date(date_to, "date_to")
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        result = await svc.outcomes.get_outcome_summary(
            organization_id=org_id,
            date_from=df,
            date_to=dt,
        )
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:outcomes] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Outcome summary computation failed.")


# ──────────────────────────────────────────────────────────────────────────────
# 4. Source Attribution Report
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/attribution",
    response_model=AttributionReportDTO,
    summary="Recorded Source and Status Labels",
    description=(
        "Counts stored source/status labels, with missing, blank and unknown text in the unknown bucket. "
        "Field presence does not verify acquisition provenance; conversion and financial evidence are unavailable."
    ),
)
async def get_attribution_report(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    df = _parse_date(date_from, "date_from")
    dt = _parse_date(date_to, "date_to")
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        result = await svc.attribution.get_attribution_report(
            organization_id=org_id,
            date_from=df,
            date_to=dt,
        )
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:attribution] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Attribution report computation failed.")


@router.get(
    "/sources",
    response_model=AttributionReportDTO,
    summary="Recorded Source Labels (Alias)",
    description="Alias to recorded source/status counts; conversion and financial evidence are unavailable.",
)
async def get_sources_report(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    return await get_attribution_report(date_from, date_to, db, current_broker, org_id)


# ──────────────────────────────────────────────────────────────────────────────
# 5. Learning Loop Summary
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/learning-loop",
    response_model=LearningLoopSummaryDTO,
    summary="Recorded Opportunity Label Counts",
    description=(
        "Current scoped opportunity type/status counts, without evaluation, performance or learning evidence. "
        "No winning source, improvement, positive signal or evaluated cohort is inferred."
    ),
)
async def get_learning_loop_summary(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    df = _parse_date(date_from, "date_from")
    dt = _parse_date(date_to, "date_to")
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        result = await svc.learning.get_learning_summary(
            organization_id=org_id,
            date_from=df,
            date_to=dt,
        )
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:learning] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Learning loop summary failed.")


@router.get(
    "/actions",
    response_model=LearningLoopSummaryDTO,
    summary="Recorded Opportunity Labels (Alias)",
    description="Alias to recorded opportunity type/status counts; action effectiveness and learning are unavailable.",
)
async def get_actions_summary(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    return await get_learning_loop_summary(date_from, date_to, db, current_broker, org_id)


@router.get(
    "/opportunities",
    summary="Recorded Opportunity Rows",
    description="Counts recorded opportunity rows/type/status labels; evaluation, performance and learning evidence are unavailable.",
)
async def get_opportunities_summary(
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    df = _parse_date(date_from, "date_from")
    dt = _parse_date(date_to, "date_to")
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        learning = await svc.learning.get_learning_summary(org_id, df, dt)
        return {
            "organization_id": str(org_id),
            "total_opportunities": learning["recorded_opportunities"],
            "recorded_opportunities": learning["recorded_opportunities"],
            "recorded_opportunity_types": learning["recorded_opportunity_types"],
            "evidence_status": "RECORDED_UNVERIFIED",
            "learning_evidence_status": "UNAVAILABLE",
            "top_opportunity_types": learning.get("top_opportunity_types", []),
            "computation_method": "RECORDED_LABEL_COUNTS",
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:opportunities] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Revenue opportunities retrieval failed.")


@router.post(
    "/recompute",
    summary="Recompute Derived Revenue Intelligence",
    description="Unavailable until historical record provenance and retention are established.",
)
async def recompute_intelligence(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        await svc.snapshots.capture(org_id, period_type="DAILY")
        await svc.leakage.get_leakage_report(org_id)
        await db.commit()
        return {
            "status": "success",
            "organization_id": str(org_id),
            "recomputed_at": datetime.now(timezone.utc).isoformat(),
            "message": "Revenue intelligence derived state recomputed successfully."
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:recompute] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Recomputation failed.")



# ──────────────────────────────────────────────────────────────────────────────
# 6. Capture Snapshot (POST)
# ──────────────────────────────────────────────────────────────────────────────

@router.post(
    "/snapshots/capture",
    response_model=FunnelSnapshotDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Capture Funnel Snapshot",
    description=(
        "Unavailable until historical record provenance and retention are established. "
        "Existing snapshot rows are neither exposed nor rewritten."
    ),
)
@router.post(
    "/snapshot",
    response_model=FunnelSnapshotDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Capture Funnel Snapshot (Frontend Alias)",
)
async def capture_snapshot(
    body: SnapshotCaptureRequestDTO,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    valid_period_types = {"DAILY", "WEEKLY", "MONTHLY"}
    if body.period_type not in valid_period_types:
        raise HTTPException(
            status_code=422,
            detail=f"period_type must be one of {valid_period_types}",
        )
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        snap = await svc.snapshots.capture(
            organization_id=org_id,
            period_type=body.period_type,
        )
        await db.commit()
        await db.refresh(snap)
        return _snap_to_dto(snap)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:snapshot:capture] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Snapshot capture failed.")


# ──────────────────────────────────────────────────────────────────────────────
# 7. List Snapshots (GET)
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/snapshots",
    response_model=SnapshotListDTO,
    summary="List Funnel Snapshots",
    description="Unavailable until historical record provenance and retention are established.",
)
async def list_snapshots(
    period_type: Optional[str] = Query(None, description="Filter by DAILY | WEEKLY | MONTHLY"),
    limit: int = Query(30, ge=1, le=90, description="Max snapshots to return"),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        snaps, total = await svc.snapshots.list_snapshots(
            organization_id=org_id,
            period_type=period_type,
            limit=limit,
        )
        return {
            "organization_id": str(org_id),
            "total": total,
            "snapshots": [_snap_to_dto(s) for s in snaps],
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:snapshot:list] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Snapshot listing failed.")


# ──────────────────────────────────────────────────────────────────────────────
# 8. Revenue Overview (GET)
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/overview",
    response_model=RevenueOverviewDTO,
    summary="Recorded Workspace Overview",
    description="Scoped contact/opportunity counts and recorded source-field presence. No historical writes; currency, revenue, verified attribution and forecasts are unavailable.",
)
async def get_overview(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        return await svc.overview.get_overview(org_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:overview] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Revenue overview failed.")


# ──────────────────────────────────────────────────────────────────────────────
# 9. Extended 15-Category Leakage Items (GET)
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/leakage/items",
    response_model=UnavailableEvidenceDTO,
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    response_description="Operational classification evidence is unavailable.",
    summary="Legacy Operational Classification Unavailable",
    description="Unavailable after current report permission: criteria, response/consent history and monetary impact are not validated.",
)
async def get_leakage_items(
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        return await svc.leakage.get_extended_leakage_items(org_id, limit=limit)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:leakage:items] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Extended leakage retrieval failed.")


# ──────────────────────────────────────────────────────────────────────────────
# 10. Data Quality Audit Panel (GET)
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/data-quality",
    response_model=DataQualityReportDTO,
    summary="Recorded Field Presence",
    description="Counts selected recorded lead/deal fields. Presence does not certify accuracy, receipt evidence or data quality; health and severity are unavailable.",
)
async def get_data_quality(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        return await svc.data_quality.get_data_quality_report(org_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:data-quality] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Data quality audit failed.")


# ──────────────────────────────────────────────────────────────────────────────
# 11. Lead Revenue Journey (GET)
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/journey/lead/{lead_id}",
    response_model=LeadRevenueJourneyDTO,
    summary="Lead Revenue Journey",
    description="Reconstructs chronological touchpoints, actions, AI recommendations, and deal outcomes for an individual lead.",
)
async def get_lead_journey(
    lead_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_org_id),
):
    try:
        lid = uuid.UUID(lead_id)
    except ValueError:
        raise HTTPException(status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", status.HTTP_422_UNPROCESSABLE_ENTITY), detail="Invalid lead UUID format.")

    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        journey = await svc.journeys.get_lead_journey(org_id, lid, actor_id=current_broker.id)
        if not journey:
            raise HTTPException(status_code=404, detail="Lead not found.")
        return journey
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:journey:lead] org={org_id} lead={lead_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Lead journey reconstruction failed.")


@router.get(
    "/journey/{lead_id}",
    response_model=LeadRevenueJourneyDTO,
    summary="Lead Revenue Journey (Direct Alias)",
)
async def get_lead_journey_alias(
    lead_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_org_id),
):
    return await get_lead_journey(lead_id, db, current_broker, org_id)



# ──────────────────────────────────────────────────────────────────────────────
# 12. Property Revenue Journey (GET)
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/journey/property/{property_id}",
    response_model=PropertyRevenueJourneyDTO,
    summary="Recorded Property Activity",
    description="Scoped viewing-linked meeting and recorded transaction-stage counts. Match, qualification, financial and conversion evidence is unavailable.",
)
async def get_property_journey(
    property_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    try:
        pid = uuid.UUID(property_id)
    except ValueError:
        raise HTTPException(status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", status.HTTP_422_UNPROCESSABLE_ENTITY), detail="Invalid property UUID format.")

    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        journey = await svc.journeys.get_property_journey(org_id, pid, actor_id=current_broker.id)
        if not journey:
            raise HTTPException(status_code=404, detail="Property listing not found.")
        return journey
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:journey:property] org={org_id} prop={property_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Property journey reconstruction failed.")


@router.get(
    "/property/{property_id}",
    response_model=PropertyRevenueJourneyDTO,
    summary="Property Revenue Journey (Direct Alias)",
)
async def get_property_journey_alias(
    property_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    return await get_property_journey(property_id, db, current_broker, org_id)



# ──────────────────────────────────────────────────────────────────────────────
# 13. Team Operational Intelligence (GET)
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/team",
    response_model=TeamIntelligenceDTO,
    summary="Recorded Member and Assignment Observations",
    description="Current eligible members, assignments and raw row/status counts. Qualification, bookings, completed visits, closure and active-opportunity conclusions are unavailable.",
)
async def get_team_metrics(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_report_org_id),
):
    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        return await svc.team.get_team_metrics(org_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:team] org={org_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Team intelligence retrieval failed.")


# ──────────────────────────────────────────────────────────────────────────────
# 14. Lead Propensity Heuristic (GET)
# ──────────────────────────────────────────────────────────────────────────────

@router.get(
    "/propensity/{lead_id}",
    response_model=UnavailableEvidenceDTO,
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    response_description="Propensity evidence is unavailable until validation.",
    summary="Propensity Estimates Unavailable",
    description="Unavailable after current contact access checks: purpose, outcome labels, calibration and evaluation are not validated.",
)
async def get_lead_propensity(
    lead_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    org_id: uuid.UUID = Depends(get_revenue_org_id),
):
    try:
        lid = uuid.UUID(lead_id)
    except ValueError:
        raise HTTPException(status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", status.HTTP_422_UNPROCESSABLE_ENTITY), detail="Invalid lead UUID format.")

    svc = RevenueIntelligenceService(db, actor_id=current_broker.id)
    try:
        prop = await svc.propensity.calculate_lead_propensity(org_id, lid, actor_id=current_broker.id)
        if not prop:
            raise HTTPException(status_code=404, detail="Lead not found.")
        return prop
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"[RI:propensity] org={org_id} lead={lead_id} error={exc}", exc_info=True)
        raise HTTPException(status_code=500, detail="Propensity calculation failed.")


# ── Canonical Domain Consolidation: Re-export Build 09 Router ─────────────────
from app.modules.revenue_intelligence.router_b09 import router_b09  # noqa: F401
