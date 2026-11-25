"""
Predictive Analytics & MLOps Engine REST API Router
===================================================
REST API endpoints for:
- Real-time Lead Conversion Inference & SHAP Explainability
- Expected Close Date & Sales Cycle Duration
- Multi-Horizon Pipeline Revenue & Commission Forecasting
- Locality Property Demand & Shortage Prediction
- Non-Destructive What-If Simulation Scenarios
- Ground Truth Outcome Recording
- MLOps Model Registry, Approval & Canary Deployments
- Population Stability Index (PSI) Drift Monitoring

— Part 16 Extensions —
- Data Sufficiency Audit (per-target gate report)
- Lead Intelligence Surface (conversion + all propensity + NBA)
- Prediction Target Catalog
- Per-target propensity scoring
"""

import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import TenantContext, get_current_broker, get_current_tenant
from app.modules.predictive.access import route_lead_access
from app.models.broker import Broker
from app.modules.predictive.service import PredictiveEngineService
from app.modules.predictive.dto.predictive_schemas import (
    LeadPredictionResponse, SalesCyclePredictionResponse,
    RevenueForecastResponse, DemandPredictionResponse,
    ScenarioSimulationRequest, ScenarioSimulationResponse,
    RecordOutcomeRequest, PredictionOutcomeResponse,
    PredictionModelResponse, ModelVersionResponse,
    ApproveModelRequest, DeployModelRequest
)
# Part 16 imports
from app.modules.predictive.targets.target_definitions import ALL_TARGET_DEFINITIONS
from app.modules.predictive.targets.data_sufficiency_auditor import DataSufficiencyAuditor
from app.modules.predictive.propensity.propensity_engine import PropensityEngine
from app.modules.predictive.nba.next_best_action import NextBestActionRanker
from app.modules.predictive.crm_intelligence.crm_prediction_service import CRMPredictionIntelligenceService
from app.modules.predictive.features.predictive_feature_store import PredictiveFeatureStore

logger = logging.getLogger(__name__)


async def predictive_access(request: Request, response: Response,
        db: AsyncSession = Depends(get_db), tenant=Depends(get_current_tenant)):
    response.headers['Cache-Control'] = 'no-store'
    await route_lead_access(request, db, tenant)


router = APIRouter(prefix="/api/v1/predictions", tags=["Predictive Analytics & MLOps Engine"],
    dependencies=[Depends(predictive_access)])

# ─── Inference Endpoints ───────────────────────────────────────────────────────

@router.get(
    "/leads/{lead_id}",
    response_model=LeadPredictionResponse,
    summary="Get Calibrated Lead Conversion Prediction & SHAP Drivers"
)
async def get_lead_conversion_prediction(
    lead_id: str,
    force_refresh: bool = Query(False),
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Returns calibrated conversion probability %, confidence level, and positive/negative feature attributions."""
    service = PredictiveEngineService(db)
    org_id = tenant.organization_id
    try:
        pred = await service.predict_lead_conversion(lead_id, org_id, force_refresh, actor_id=current_broker.id)
        return pred
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PREDICTIVE_ROUTER] get_lead_conversion_prediction failed for {lead_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get(
    "/sales-cycle/{lead_id}",
    response_model=SalesCyclePredictionResponse,
    summary="Predict Expected Close Date & Range Bounds"
)
async def get_sales_cycle_prediction(
    lead_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Predicts expected close date, earliest/latest time window, and expected sales cycle days."""
    service = PredictiveEngineService(db)
    org_id = tenant.organization_id
    try:
        return await service.predict_sales_cycle(lead_id, org_id, actor_id=current_broker.id)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))


# ─── Forecasting Endpoints ─────────────────────────────────────────────────────

@router.get(
    "/revenue",
    response_model=RevenueForecastResponse,
    summary="Get Multi-Horizon Pipeline Revenue Forecast"
)
async def get_revenue_forecast(
    horizon: str = Query("30_DAYS", pattern="^(7_DAYS|30_DAYS|60_DAYS|90_DAYS|QUARTER)$"),
    currency: str = Query("AED"),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Computes probability-weighted revenue forecast with conservative (P10) and optimistic (P90) bounds."""
    service = PredictiveEngineService(db)
    org_id = str(current_broker.organization_id or "org_default")
    return await service.forecast_revenue(org_id, horizon, currency)


@router.get(
    "/demand",
    response_model=DemandPredictionResponse,
    summary="Get Locality Property Demand & Shortage Risk"
)
async def get_demand_forecast(
    locality: str = Query("Dubai Marina"),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Evaluates searcher demand vs active listing supply and detects potential inventory shortage."""
    service = PredictiveEngineService(db)
    org_id = str(current_broker.organization_id or "org_default")
    return await service.forecast_demand(org_id, locality)


# ─── What-If Scenario Simulator ────────────────────────────────────────────────

@router.post(
    "/scenarios",
    response_model=ScenarioSimulationResponse,
    summary="Simulate What-If Revenue Scenario (Non-Destructive)"
)
async def simulate_what_if_scenario(
    req: ScenarioSimulationRequest,
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Runs a non-destructive What-If revenue simulation adjusting conversion, response speed, or deal size."""
    service = PredictiveEngineService(db)
    org_id = str(current_broker.organization_id or "org_default")
    return await service.simulate_scenario(
        organization_id=org_id,
        scenario_name=req.scenario_name,
        conversion_rate_delta_pct=req.conversion_rate_delta_pct,
        response_time_reduction_pct=req.response_time_reduction_pct,
        lead_volume_delta_pct=req.lead_volume_delta_pct,
        average_deal_size_delta_pct=req.average_deal_size_delta_pct
    )


# ─── Outcome Recording ─────────────────────────────────────────────────────────

@router.post(
    "/outcomes/{prediction_id}",
    response_model=PredictionOutcomeResponse,
    summary="Outcome recording unavailable pending evidence support",
    responses={503: {'description': 'Outcome evidence/provenance contract is unavailable'}},
)
async def record_outcome(
    prediction_id: str,
    req: RecordOutcomeRequest,
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Validate current prediction access, then report the unavailable evidence contract."""
    service = PredictiveEngineService(db)
    try:
        return await service.record_prediction_outcome(
            prediction_id=prediction_id,
            actual_outcome=req.actual_outcome,
            outcome_revenue_aed=req.outcome_revenue_aed,
            organization_id=tenant.organization_id, actor_id=current_broker.id,
        )
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))


# ─── Model Registry & Governance ───────────────────────────────────────────────

@router.get(
    "/models",
    response_model=List[PredictionModelResponse],
    summary="Global model registry unavailable pending validated evidence",
    responses={503: {'description': 'Validated registry evidence contract is unavailable'}},
)
async def list_models(
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Require platform authority; unverified registry rows are not published as validated models."""
    service = PredictiveEngineService(db)
    return await service.list_models(actor_id=current_broker.id)


@router.post(
    "/models/{version_id}/approve",
    response_model=ModelVersionResponse,
    summary="Model approval unavailable pending validated governance",
    responses={503: {'description': 'Validated approval evidence contract is unavailable'}},
)
async def approve_model_version(
    version_id: str,
    req: ApproveModelRequest,
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Caller labels do not grant approval; validated governance support is unavailable."""
    service = PredictiveEngineService(db)
    try:
        return await service.approve_model_version(version_id, req.approved_by, req.approval_notes,
            actor_id=current_broker.id)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))


@router.post(
    "/models/{version_id}/deploy",
    response_model=ModelVersionResponse,
    summary="Model deployment unavailable pending validated governance",
    responses={503: {'description': 'Validated deployment evidence contract is unavailable'}},
)
async def deploy_model_version(
    version_id: str,
    req: DeployModelRequest,
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Require current platform authority and fail closed without validated deployment support."""
    service = PredictiveEngineService(db)
    try:
        return await service.deploy_model_version(version_id, req.deployment_mode, req.traffic_pct,
            actor_id=current_broker.id)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.get(
    "/drift",
    summary="Get Model Population Stability Index (PSI) Drift Report"
)
async def get_drift_report(
    model_version: str = Query("v1.0.0"),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Computes PSI drift report between baseline distributions and recent production predictions."""
    service = PredictiveEngineService(db)
    record = await service.monitor_model_drift(model_version)
    return {
        "model_version": record.model_version_tag,
        "psi_score": record.psi_score,
        "drift_detected": record.drift_detected,
        "alert_triggered": record.alert_triggered,
        "evaluated_at": record.evaluated_at.isoformat()
    }


# ─── Part 16: Data Sufficiency Audit ──────────────────────────────────────────

@router.get(
    "/audit/data-sufficiency",
    summary="Part 16: Data Sufficiency Gate Report — All Prediction Targets"
)
async def get_data_sufficiency_audit(
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """
    Runs the Part 16 mandatory data availability audit across all prediction targets.
    Returns per-target eligible rows, positive labels, class balance, gate status,
    resolved method, and reason. No model is promoted without passing this gate.
    """
    org_id = str(current_broker.organization_id or "org_default")
    auditor = DataSufficiencyAuditor(db)
    try:
        results = await auditor.audit_all_targets(org_id)
        return {
            "organization_id": org_id,
            "audit_timestamp": __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),
            "targets": {tid: r.to_dict() for tid, r in results.items()},
            "summary": {
                "total_targets": len(results),
                "gate_passed": sum(1 for r in results.values() if r.gate_passed),
                "gate_failed": sum(1 for r in results.values() if not r.gate_passed),
                "insufficient_data": sum(1 for r in results.values() if r.eligible_rows == 0),
            }
        }
    except Exception as e:
        logger.error(f"[PREDICTIVE_ROUTER] Data sufficiency audit failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── Part 16: Lead Intelligence Surface ───────────────────────────────────────

@router.get(
    "/leads/{lead_id}/intelligence",
    summary="Part 16: Complete Lead Predictive Intelligence Surface (CRM)"
)
async def get_lead_intelligence_surface(
    lead_id: str,
    force_refresh: bool = Query(False),
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns the complete Part 16 predictive intelligence surface for a lead:
    - Calibrated conversion probability & SHAP drivers
    - All propensity scores (response, appointment, site visit, stall risk, cold risk, booking)
    - Ranked next-best-action recommendations
    - Prediction audit trail (ID, version, timestamp, valid_until)

    This is the primary endpoint consumed by the Native CRM Lead 360 panel.
    Fails gracefully — always returns a result even if components degrade.
    """
    org_id = tenant.organization_id
    service = CRMPredictionIntelligenceService(db)
    try:
        surface = await service.get_lead_intelligence(lead_id, org_id, force_refresh, actor_id=current_broker.id)
        return surface.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[PREDICTIVE_ROUTER] Lead intelligence surface failed for {lead_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─── Part 16: Prediction Target Catalog ───────────────────────────────────────

@router.get(
    "/targets",
    summary="Part 16: Prediction Target Catalog"
)
async def get_prediction_target_catalog(
    current_broker: Broker = Depends(get_current_broker),
):
    """
    Returns the full catalog of registered prediction targets with their definitions,
    methods, data requirements, and current status.
    This is the authoritative source for what is predicted, how, and why.
    """
    return {
        "total_targets": len(ALL_TARGET_DEFINITIONS),
        "targets": [t.to_dict() for t in ALL_TARGET_DEFINITIONS.values()]
    }


# ─── Part 16: Per-Lead Propensity Score ───────────────────────────────────────

@router.get(
    "/leads/{lead_id}/propensity/{target_id}",
    summary="Part 16: Get Specific Propensity Score for a Lead"
)
async def get_lead_propensity(
    lead_id: str,
    target_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns a single propensity score for a lead.

    target_id must be one of:
    LEAD_RESPONSE_PROPENSITY_V1 | APPOINTMENT_PROPENSITY_V1 | SITE_VISIT_PROPENSITY_V1 |
    OPPORTUNITY_STALL_RISK_V1 | BOOKING_PROPENSITY_V1 | LEAD_COLD_RISK_V1
    """
    from datetime import datetime, timezone
    org_id = tenant.organization_id
    now = datetime.now(timezone.utc)

    valid_targets = {
        "LEAD_RESPONSE_PROPENSITY_V1", "APPOINTMENT_PROPENSITY_V1",
        "SITE_VISIT_PROPENSITY_V1", "OPPORTUNITY_STALL_RISK_V1",
        "BOOKING_PROPENSITY_V1", "LEAD_COLD_RISK_V1",
    }
    if target_id not in valid_targets:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown target_id '{target_id}'. Valid targets: {sorted(valid_targets)}"
        )

    feature_store = PredictiveFeatureStore(db)
    try:
        features = await feature_store.get_lead_features(lead_id, as_of_timestamp=now,
            organization_id=org_id, actor_id=current_broker.id)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))

    all_scores = PropensityEngine.score_all(features, org_id)
    score = all_scores.get(target_id)
    if not score:
        raise HTTPException(status_code=404, detail=f"Propensity score for {target_id} not available.")
    return score.to_dict()


# ─── Part 16: Next Best Action ────────────────────────────────────────────────

@router.get(
    "/leads/{lead_id}/next-best-actions",
    summary="Part 16: Get Ranked Next Best Actions for a Lead"
)
async def get_lead_next_best_actions(
    lead_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns a ranked list of next best actions for a lead based on:
    - Business policy rules (stage-based eligibility)
    - Observed propensity signals (stall risk, cold risk, response probability)
    - Current entity state

    This is NOT an LLM recommendation. It is a deterministic business-rule ranker.
    """
    from datetime import datetime, timezone
    org_id = tenant.organization_id
    now = datetime.now(timezone.utc)

    feature_store = PredictiveFeatureStore(db)
    try:
        features = await feature_store.get_lead_features(lead_id, as_of_timestamp=now,
            organization_id=org_id, actor_id=current_broker.id)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))

    all_scores = PropensityEngine.score_all(features, org_id)
    nba_result = NextBestActionRanker.rank(
        features=features,
        org_id=org_id,
        propensity_scores={k: v.to_dict() for k, v in all_scores.items()},
    )
    return nba_result.to_dict()
