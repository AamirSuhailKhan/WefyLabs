"""Operator-only benchmark status; no simulated request counts or guarantees."""
from typing import Any,Optional

from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field

from app.dependencies import require_super_admin
from app.core.cache_manager import HighScaleCacheManager

router=APIRouter(prefix="/scale",tags=["Operator benchmark status"],dependencies=[Depends(require_super_admin)])


class ScalingMetricsResponse(BaseModel):
    target_capacity:Optional[str]=None
    sub_second_guarantee:Optional[str]=None
    cache_stats:dict[str,Any]
    db_connection_pool:dict[str,Any]
    content_delivery_cdn:Optional[str]=None
    evidence_status:str="NOT_BENCHMARKED"


class LoadTestRequest(BaseModel):
    simulated_concurrent_requests:int=Field(default=1000,strict=True,ge=1,le=1000)


@router.get("/metrics",response_model=ScalingMetricsResponse)
async def get_scaling_metrics():
    return ScalingMetricsResponse(cache_stats=HighScaleCacheManager.get_performance_stats(),
        db_connection_pool={"status":"UNVERIFIED","basis":"No connection-pool measurement collected"})


@router.post("/load-test",status_code=501)
async def execute_load_test_simulation(req:LoadTestRequest):
    raise HTTPException(501,"No concurrent load test ran. A single query cannot establish throughput, P99 or capacity.")
