"""Operator benchmark status must not fabricate a completed concurrency run."""
import pytest
from httpx import AsyncClient,ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.config import settings
from app.dependencies import get_db
from app.models.broker import Broker
from app.models.lead import Lead
from app.modules.auth.service import create_access_token


@pytest.mark.asyncio
async def test_scaling_status_requires_operator_and_does_not_claim_unmeasured_capacity(
    db_session:AsyncSession,test_broker:Broker,test_lead:Lead,monkeypatch):
    async def override_get_db():yield db_session
    app.dependency_overrides[get_db]=override_get_db
    monkeypatch.setattr(settings,"SUPER_ADMIN_EMAILS",[])
    token=create_access_token({"sub":test_broker.email,"email":test_broker.email})
    headers={"Authorization":f"Bearer {token}"}
    try:
        async with AsyncClient(transport=ASGITransport(app=app),base_url="http://test") as client:
            anonymous=await client.get("/api/v1/scale/metrics")
            assert anonymous.status_code==401
            ordinary=await client.get("/api/v1/scale/metrics",headers=headers)
            assert ordinary.status_code==403
            monkeypatch.setattr(settings,"SUPER_ADMIN_EMAILS",[test_broker.email])
            response=await client.get("/api/v1/scale/metrics",headers=headers)
            assert response.status_code==200
            data=response.json()
            assert data["evidence_status"]=="NOT_BENCHMARKED"
            assert data["target_capacity"] is None
            assert data["sub_second_guarantee"] is None
            assert data["content_delivery_cdn"] is None
            assert data["db_connection_pool"]["status"]=="UNVERIFIED"
            load=await client.post("/api/v1/scale/load-test",json={"simulated_concurrent_requests":1000},headers=headers)
            assert load.status_code==501
            assert "successful_requests" not in load.json()
            assert "sub_second_pass" not in load.json()
    finally:app.dependency_overrides.clear()
