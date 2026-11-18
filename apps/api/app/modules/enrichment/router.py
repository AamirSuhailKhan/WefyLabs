"""Authenticated unavailable boundary for unfinished automatic enrichment.

Historical rows remain stored. No profile, uncalibrated score or operational
metric is presented as a validated product capability.
"""
from fastapi import APIRouter, Depends, HTTPException
from app.dependencies import get_current_tenant
from app.modules.enrichment.service import unavailable_enrichment

router = APIRouter(
    prefix="/api/v1/enrichment",
    tags=["Automatic enrichment (unavailable)"],
    dependencies=[Depends(get_current_tenant)],
)


def _unavailable():
    raise HTTPException(status_code=501, detail=unavailable_enrichment()["message"],
        headers={"Cache-Control": "no-store"})


@router.post("/enrich/{lead_id}", status_code=501)
@router.post("/replay/{lead_id}", status_code=501)
@router.get("/profile/{lead_id}", status_code=501)
def unavailable_lead_enrichment(lead_id: str):
    return _unavailable()


@router.get("/metrics", status_code=501)
def unavailable_enrichment_metrics():
    return _unavailable()
