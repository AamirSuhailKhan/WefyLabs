"""Legacy predictive endpoint shapes with explicit availability gates.

Unvalidated lead, close-date, revenue, demand, scenario and drift estimates are
unavailable. Audit/catalog and estimates are unavailable; model governance and
outcome operations have separate authority and evidence gates.
"""

import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import TenantContext, get_current_broker, get_current_tenant
from app.modules.predictive.access import route_lead_access
from app.modules.predictive.readiness import require_estimate_evidence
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

logger = logging.getLogger(__name__)


async def predictive_access(request: Request, response: Response,
        db: AsyncSession = Depends(get_db), tenant=Depends(get_current_tenant)):
    response.headers['Cache-Control'] = 'no-store'
    await route_lead_access(request, db, tenant)
    # Estimates default to unavailable, including newly added routes, until
    # evidence/availability review. These named operations have separate gates.
    if request.scope['endpoint'].__name__ not in {
        'record_outcome', 'list_models', 'approve_model_version', 'deploy_model_version',
    }:
        require_estimate_evidence()


router = APIRouter(prefix="/api/v1/predictions", tags=["Predictive Analytics & MLOps Engine"],
    dependencies=[Depends(predictive_access)],
    responses={503: {"description": "Validated prediction/evaluation evidence is unavailable"}})


@router.get(
    "/leads/{lead_id}",
    response_model=LeadPredictionResponse,
    summary="Prediction estimates unavailable pending validation"
)
async def get_lead_conversion_prediction(
    lead_id: str,
    force_refresh: bool = Query(False),
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Validated prediction/audit evidence is unavailable; no output or write occurs."""
    require_estimate_evidence()


@router.get(
    "/sales-cycle/{lead_id}",
    response_model=SalesCyclePredictionResponse,
    summary="Prediction estimates unavailable pending validation"
)
async def get_sales_cycle_prediction(
    lead_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Validated prediction/audit evidence is unavailable; no output or write occurs."""
    require_estimate_evidence()



@router.get(
    "/revenue",
    response_model=RevenueForecastResponse,
    summary="Prediction estimates unavailable pending validation"
)
async def get_revenue_forecast(
    horizon: str = Query("30_DAYS", pattern="^(7_DAYS|30_DAYS|60_DAYS|90_DAYS|QUARTER)$"),
    currency: str = Query("AED"),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Validated prediction/audit evidence is unavailable; no output or write occurs."""
    require_estimate_evidence()


@router.get(
    "/demand",
    response_model=DemandPredictionResponse,
    summary="Prediction estimates unavailable pending validation"
)
async def get_demand_forecast(
    locality: str = Query("Dubai Marina"),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Validated prediction/audit evidence is unavailable; no output or write occurs."""
    require_estimate_evidence()



@router.post(
    "/scenarios",
    response_model=ScenarioSimulationResponse,
    summary="Prediction estimates unavailable pending validation"
)
async def simulate_what_if_scenario(
    req: ScenarioSimulationRequest,
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Validated prediction/audit evidence is unavailable; no output or write occurs."""
    require_estimate_evidence()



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
    summary="Prediction estimates unavailable pending validation"
)
async def get_drift_report(
    model_version: str = Query("v1.0.0"),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Validated prediction/audit evidence is unavailable; no output or write occurs."""
    require_estimate_evidence()



@router.get(
    "/audit/data-sufficiency",
    summary="Part 16: Data Sufficiency Gate Report â€” All Prediction Targets"
)
async def get_data_sufficiency_audit(
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Validated prediction/audit evidence is unavailable; no output or write occurs."""
    require_estimate_evidence()



@router.get(
    "/leads/{lead_id}/intelligence",
    summary="Prediction estimates unavailable pending validation"
)
async def get_lead_intelligence_surface(
    lead_id: str,
    force_refresh: bool = Query(False),
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Validated prediction/audit evidence is unavailable; no output or write occurs."""
    require_estimate_evidence()



@router.get(
    "/targets",
    summary="Part 16: Prediction Target Catalog"
)
async def get_prediction_target_catalog(
    current_broker: Broker = Depends(get_current_broker),
):
    """Validated prediction/audit evidence is unavailable; no output or write occurs."""
    require_estimate_evidence()



@router.get(
    "/leads/{lead_id}/propensity/{target_id}",
    summary="Prediction estimates unavailable pending validation"
)
async def get_lead_propensity(
    lead_id: str,
    target_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Validated prediction/audit evidence is unavailable; no output or write occurs."""
    require_estimate_evidence()



@router.get(
    "/leads/{lead_id}/next-best-actions",
    summary="Prediction estimates unavailable pending validation"
)
async def get_lead_next_best_actions(
    lead_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """Validated prediction/audit evidence is unavailable; no output or write occurs."""
    require_estimate_evidence()
