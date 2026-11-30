"""Legacy prediction routes share current access and unavailable-estimate truth."""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import TenantContext, get_current_tenant
from app.modules.predictive.access import require_lead, require_workspace
from app.modules.predictive.readiness import require_estimate_evidence

router = APIRouter(prefix="/predictive", tags=["Conversion Propensity Intelligence"],
    responses={503: {"description": "Validated prediction evidence is unavailable"}})


@router.get("/dashboard", summary="Prediction estimates unavailable pending validation")
async def get_predictive_dashboard_endpoint(tenant: TenantContext = Depends(get_current_tenant),
        db: AsyncSession = Depends(get_db)):
    await require_workspace(db, tenant.organization_id, tenant.broker_id)
    require_estimate_evidence()


@router.get("/leads/{lead_id}", summary="Lead estimates unavailable pending validation")
async def get_lead_predictive_intelligence_endpoint(lead_id: uuid.UUID,
        tenant: TenantContext = Depends(get_current_tenant), db: AsyncSession = Depends(get_db)):
    await require_lead(db, lead_id, tenant.organization_id, tenant.broker_id)
    require_estimate_evidence()
