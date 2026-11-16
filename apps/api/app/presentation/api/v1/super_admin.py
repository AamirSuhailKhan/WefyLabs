"""Allowlisted operator read models; unavailable controls never claim success."""
import time
from datetime import UTC,datetime
from typing import Optional

from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel
from sqlalchemy import func,select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db,get_current_broker,require_super_admin
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.ai_foundation_models import AIRequestRecord
from app.core.cache_manager import HighScaleCacheManager

router=APIRouter(prefix="/super-admin",tags=["Internal Enterprise Operations & Super Admin Control Platform"],
    dependencies=[Depends(require_super_admin)])


class SystemHealthMetric(BaseModel):
    component:str
    status:str
    latency_ms:Optional[float]=None
    backend:Optional[str]=None
    basis:str="NOT_CHECKED"


class FinancialMetrics(BaseModel):
    mrr_usd:Optional[float]=None
    arr_usd:Optional[float]=None
    active_subscriptions_count:Optional[int]=None
    trial_conversions_rate_pct:Optional[float]=None
    ai_infrastructure_cost_usd:Optional[float]=None
    net_profit_margin_pct:Optional[float]=None
    evidence_status:str="UNRECONCILED"


class AIObservabilityMetrics(BaseModel):
    total_prompt_tokens:Optional[int]=None
    total_completion_tokens:Optional[int]=None
    total_ai_cost_usd:Optional[float]=None
    avg_llm_latency_ms:Optional[float]=None
    fallback_rate_pct:Optional[float]=None
    hallucination_flag_count:Optional[int]=None
    recorded_request_count:int
    recorded_prompt_tokens:int
    recorded_completion_tokens:int
    measured_latency_count:int
    observability_scope:str="RECORDED_METADATA; ACCOUNT_USAGE_UNVERIFIED"
    latency_scope:str="Positive recorded latency samples only; not an availability or SLA check"


class ImpersonationRequest(BaseModel):
    target_broker_id:str


class MaintenanceModeRequest(BaseModel):
    maintenance_enabled:bool
    reason:Optional[str]="Scheduled Security Maintenance"


@router.get("/overview")
async def get_super_admin_operations_overview(current_broker:Broker=Depends(get_current_broker),
                                               db:AsyncSession=Depends(get_db)):
    started=time.perf_counter()
    total_brokers=await db.scalar(select(func.count(Broker.id)).where(Broker.onboarding_status=="ONBOARDED"))
    total_leads=await db.scalar(select(func.count(Lead.id)).where(Lead.deleted_at.is_(None)))
    elapsed=round((time.perf_counter()-started)*1000,3)
    backend=db.get_bind().dialect.name
    label={"postgresql":"PostgreSQL","sqlite":"SQLite"}.get(backend,backend)
    health=[SystemHealthMetric(component=label+" Database",status="REACHABLE",latency_ms=elapsed,
        backend=backend,basis="Two successful aggregate queries in this request; not full database readiness")]
    health.extend(SystemHealthMetric(component=name,status="UNKNOWN") for name in (
        "Redis Cache Engine","External AI providers","WhatsApp Webhook Ingestion Engine","Celery Background Workers"))
    return {"platform_status":"UNKNOWN","total_active_brokers":total_brokers or 0,
        "active_broker_definition":"Recorded ONBOARDED brokers; not a paying-customer or subscription count",
        "total_crm_leads":total_leads or 0,"financials":FinancialMetrics(),"system_health":health,
        "cache_stats":HighScaleCacheManager.get_performance_stats(),"as_of":datetime.now(UTC),
        "limitations":["Account charges, subscriptions, conversions, revenue and profit are unreconciled.",
            "Only the named database queries ran; other dependency availability is unverified."]}


@router.get("/ai-observability",response_model=AIObservabilityMetrics)
async def get_ai_observability_metrics(current_broker:Broker=Depends(get_current_broker),
                                       db:AsyncSession=Depends(get_db)):
    recorded=(await db.execute(select(func.count(AIRequestRecord.id),func.sum(AIRequestRecord.input_tokens),
        func.sum(AIRequestRecord.output_tokens)))).one()
    latency=(await db.execute(select(func.count(AIRequestRecord.id),func.avg(AIRequestRecord.latency_ms)).where(
        AIRequestRecord.latency_ms>0))).one()
    return AIObservabilityMetrics(recorded_request_count=recorded[0],recorded_prompt_tokens=recorded[1] or 0,
        recorded_completion_tokens=recorded[2] or 0,measured_latency_count=latency[0],
        avg_llm_latency_ms=round(float(latency[1]),3) if latency[0] else None)


@router.get("/incidents",status_code=503)
async def list_active_incidents(current_broker:Broker=Depends(get_current_broker)):
    raise HTTPException(503,"Incident feed is unavailable. Absence of incidents has not been established.")


@router.post("/impersonate",status_code=501)
async def impersonate_broker_account(req:ImpersonationRequest,current_broker:Broker=Depends(get_current_broker)):
    raise HTTPException(501,"Verified support impersonation is unavailable; no identity or session was created.")


@router.post("/maintenance-mode",status_code=501)
async def toggle_global_maintenance_mode(req:MaintenanceModeRequest,current_broker:Broker=Depends(get_current_broker)):
    raise HTTPException(501,"Maintenance control is not implemented. No services or outbound actions were changed.")
