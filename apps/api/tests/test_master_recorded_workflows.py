"""Recorded-session HTTP contracts and CSV/event persistence regressions."""
import uuid
import pytest
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select, func
from app.dependencies import get_current_tenant, TenantContext
from app.database import get_db
from app.models import Broker, Lead
from app.models.organization import Organization, OrganizationMember
from app.models.agent_models import AgentSession
from app.models.property_models import PropertyListing
from app.models.infrastructure_models import EventHistory
from app.modules.onboarding.csv_import_service import OnboardingCsvImportService
from app.modules.onboarding.dto import CsvImportCommitDTO
from app.tasks.queue_workers import _record_analytics_event

@pytest.fixture
async def tenant_records(db_session):
    org = Organization(id=uuid.uuid4(), name="Synthetic recorded workflows", slug="test-" + uuid.uuid4().hex, currency_code="INR")
    broker = Broker(id=uuid.uuid4(), email=uuid.uuid4().hex + "@example.com", name="Synthetic owner")
    db_session.add_all([org, broker])
    await db_session.flush()
    db_session.add(OrganizationMember(organization_id=org.id, broker_id=broker.id, role="owner"))
    lead = Lead(id=uuid.uuid4(), broker_id=broker.id, organization_id=org.id, name="Synthetic buyer", phone="+919876541234")
    db_session.add(lead)
    await db_session.commit()
    return org, broker, lead

@pytest.mark.asyncio
async def test_recorded_sessions_http_enforces_tenant_and_deleted_lead(db_session, tenant_records):
    from app.modules.ai_agent.router import router
    org, broker, lead = tenant_records
    own = AgentSession(session_token=uuid.uuid4().hex, organization_id=str(org.id), lead_id=str(lead.id), channel="web", current_state="new")
    foreign = AgentSession(session_token=uuid.uuid4().hex, organization_id=str(uuid.uuid4()), lead_id=str(lead.id), channel="web", current_state="qualifying")
    db_session.add_all([own, foreign]); await db_session.commit()
    app = FastAPI(); app.include_router(router, prefix="/api/v1")
    async def db(): yield db_session
    app.dependency_overrides[get_db] = db
    app.dependency_overrides[get_current_tenant] = lambda: TenantContext(str(org.id), broker_id=broker.id, role="OWNER")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"/api/v1/ai-agent/v1/leads/{lead.id}/sessions")
        assert response.status_code == 200
        assert [row["id"] for row in response.json()] == [own.id]
        assert "session_token" not in response.json()[0]
        assert (await client.get(f"/api/v1/ai-agent/v1/sessions/{foreign.id}/history")).status_code == 404
        from datetime import datetime, timezone
        lead.deleted_at = datetime.now(timezone.utc); await db_session.commit()
        assert (await client.get(f"/api/v1/ai-agent/v1/leads/{lead.id}/sessions")).status_code == 404

@pytest.mark.asyncio
async def test_session_creation_uses_organization_instead_of_broker_id(db_session, tenant_records):
    from app.modules.ai_agent.conversation_manager.manager import ConversationManager, IncomingMessage
    org, broker, lead = tenant_records
    assert org.id != broker.id
    manager = ConversationManager()
    incoming = IncomingMessage(lead_id=str(lead.id), organization_id=str(org.id), channel="web", content="Synthetic inbound")
    session = await manager._get_or_create_session(db_session, uuid.uuid4().hex, incoming)
    assert session.organization_id == str(org.id)
    incoming.organization_id = str(uuid.uuid4())
    with pytest.raises(PermissionError):
        await manager._get_or_create_session(db_session, uuid.uuid4().hex, incoming)

@pytest.mark.asyncio
async def test_csv_preview_preserves_unknown_facts_and_explicit_consent(db_session, tenant_records):
    _, broker, _ = tenant_records
    svc = OnboardingCsvImportService(db_session)
    preview = await svc.preview_csv(broker, "name,phone\nBuyer,+919876542345")
    item = preview.preview_items[0]
    assert item["preferred_locations"] == []
    assert item["property_type"] is None
    assert item["budget_min"] is None and item["budget_max"] is None
    assert item["consent"] is False
    invalid = await svc.preview_csv(broker, "title,price\nUnknown flat,5000000", entity_type="properties")
    assert invalid.valid_rows_count == 0 and invalid.invalid_rows_count == 1
    assert svc._safe_int("-100") is None
    assert svc._safe_float("NaN") is None

@pytest.mark.asyncio
async def test_csv_properties_return_persisted_ids_and_actual_tenant(db_session, tenant_records):
    org, broker, _ = tenant_records
    svc = OnboardingCsvImportService(db_session)
    item = dict(title="Synthetic explicit flat", price=5000000, area_value=950, bedrooms=2, bathrooms=2)
    result = await svc.commit_import(broker, CsvImportCommitDTO(entity_type="properties", items=[item]))
    assert result.imported_count == 1
    prop = await db_session.get(PropertyListing, uuid.UUID(result.imported_ids[0]))
    assert prop.organization_id == org.id and prop.broker_id == broker.id
    assert prop.city is None and prop.locality is None and prop.property_type == "unspecified"
    repeat = await svc.commit_import(broker, CsvImportCommitDTO(entity_type="properties", items=[item]))
    assert repeat.imported_count == 0 and repeat.skipped_count == 1
    with pytest.raises(ValueError, match="area_value"):
        await svc.commit_import(broker, CsvImportCommitDTO(entity_type="properties", items=[dict(title="Incomplete", price=200)]))

@pytest.mark.asyncio
async def test_analytics_event_is_replayable_idempotent_and_tenant_bound(db_session):
    event = dict(event_id="evt_" + uuid.uuid4().hex, event_type="LeadCreated", organization_id=str(uuid.uuid4()), payload={"lead_id": "synthetic-record"})
    await _record_analytics_event(db_session, event); await db_session.commit()
    assert (await _record_analytics_event(db_session, event))["duplicate"] is True
    assert await db_session.scalar(select(func.count()).select_from(EventHistory).where(EventHistory.event_id == event["event_id"])) == 1
    row = await db_session.scalar(select(EventHistory).where(EventHistory.event_id == event["event_id"]))
    assert row.payload == event["payload"]
    with pytest.raises(ValueError, match="conflicts"):
        await _record_analytics_event(db_session, {**event, "organization_id": str(uuid.uuid4())})
