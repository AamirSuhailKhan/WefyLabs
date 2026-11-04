"""Native public HTTP privacy, conversation ownership and stored-role denial."""

import uuid

import httpx
import pytest
from app.config import settings
from app.database import Base, get_db
from app.infrastructure.events.event_bus import event_bus
from app.models.acquisition_models import LeadSource
from app.models.audit_log import AuditLog
from app.models.broker import Broker
from app.models.communication_models import OmnichannelConversation
from app.models.follow_up import FollowUp
from app.models.lead import Lead
from app.models.memory_models import MemoryRecord
from app.models.organization import Organization, OrganizationMember
from app.models.outbox_models import OutboxEvent
from app.modules.auth.service import create_access_token
from app.modules.lead_acquisition.controller.public_capture_controller import (
    router as public_router,
)
from app.modules.onboarding.router import router as onboarding_router
from app.modules.lead_acquisition.services.universal_intake_service import UniversalIntakeService
from fastapi import FastAPI
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.master_native_fixture import is_master_postgres_fixture
from tests.test_master_intake_authority import verified_customer


@pytest.mark.asyncio
async def test_native_public_capture_preserves_crm_and_conversations_and_stale_owner_claim_is_denied(
    monkeypatch,
):
    if not is_master_postgres_fixture(make_url(settings.DATABASE_URL)):
        pytest.skip("Requires explicitly isolated local PostgreSQL fixture")
    # External subscribers are the explicit boundary; HTTP/auth and PostgreSQL
    # state are real. No customer/provider job is submitted by this fixture.
    monkeypatch.setattr(event_bus, "_handlers", {})
    monkeypatch.setattr(event_bus, "_wildcard_handlers", [])
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    tenants = []
    brokers = []
    try:
        async with factory() as db:
            org, broker, lead, memory = await verified_customer(db)
            tenants.append(org.id)
            brokers.append(broker.id)
            other_org, other_broker, other_lead, _ = await verified_customer(db)
            tenants.append(other_org.id)
            brokers.append(other_broker.id)
            other_lead.broker_id = broker.id
            other_lead.phone = "+971501234591"
            other_lead.email = "synthetic-shared-member@example.com"
            db.add(OrganizationMember(organization_id=other_org.id, broker_id=broker.id))
            assert org.id != broker.id
            decoy = Lead(
                organization_id=org.id,
                broker_id=broker.id,
                name="Synthetic separate visitor",
                phone="+971501234583",
            )
            db.add(decoy)
            await db.flush()
            own_conversation = OmnichannelConversation(
                organization_id=str(org.id),
                lead_id=str(decoy.id),
                preferred_channel="webchat",
            )
            foreign_conversation = OmnichannelConversation(
                organization_id=str(other_org.id),
                lead_id=str(other_lead.id),
                preferred_channel="webchat",
            )
            source_token = uuid.uuid4().hex
            source = LeadSource(
                organization_id=str(org.id),
                name="Synthetic public authority fixture",
                channel="WEBSITE",
                webhook_url_token=source_token,
                is_active=True,
            )
            db.add_all([own_conversation, foreign_conversation, source])
            member = await db.get(OrganizationMember, (org.id, broker.id))
            member.role = "owner"
            await db.commit()
            org_id, broker_id, lead_id, memory_id = (
                org.id,
                broker.id,
                lead.id,
                memory.id,
            )
            own_id, foreign_id = own_conversation.id, foreign_conversation.id
            decoy_id, foreign_lead_id = decoy.id, other_lead.id
            original_reply = lead.last_message_at
            token = create_access_token(
                {
                    "sub": str(broker_id),
                    "auth_version": broker.auth_version,
                    "role": "owner",
                }
            )

        async with factory() as independent:
            intake = UniversalIntakeService(independent)
            assert await intake._find_lead_by_phone(str(org_id), "+971501234591") is None
            assert await intake._find_lead_by_email(str(org_id), "synthetic-shared-member@example.com") is None
            assert (await intake._find_lead_by_phone(str(other_org.id), "+971501234591")).id == foreign_lead_id

        app = FastAPI()
        app.include_router(public_router)
        app.include_router(onboarding_router)

        async def database():
            async with factory() as db:
                yield db

        app.dependency_overrides[get_db] = database
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://synthetic.local"
        ) as client:
            captured = await client.post(
                f"/api/v1/public/lead-capture/{source_token}",
                json={
                    "phone": "+971501234567",
                    "budget_max": 300000,
                    "property_type": "apartment",
                },
            )
            assert captured.status_code == 200, captured.text
            assert (
                captured.json()["data"]["identity_outcome"]
                == "UNVERIFIED_CONTACT_MATCH"
            )
            assert "budget_max" not in captured.json()["data"]
            association = await client.post(
                f"/api/v1/public/lead-capture/conversation/{source_token}",
                json={
                    "conversation_id": own_id,
                    "phone": "+971501234567",
                    "budget": 300000,
                },
            )
            assert association.status_code == 200, association.text
            assert association.json()["data"]["conversation_id"] is None
            assert (
                association.json()["data"]["association_status"]
                == "pending_verification"
            )
            denied = await client.post(
                f"/api/v1/public/lead-capture/conversation/{source_token}",
                json={
                    "conversation_id": foreign_id,
                    "phone": "+971501234584",
                },
            )
            assert denied.status_code == 403
            async with factory() as independent:
                saved = await independent.get(Lead, lead_id)
                saved_memory = await independent.get(MemoryRecord, memory_id)
                assert saved.budget_max == 1000000 and saved.property_type == "villa"
                assert saved.last_message_at == original_reply
                assert (
                    saved_memory.source_type == "CRM_VERIFIED"
                    and saved_memory.value_json["budget_max"] == 1000000
                )
                assert (
                    await independent.get(OmnichannelConversation, own_id)
                ).lead_id == str(decoy_id)
                foreign = await independent.get(OmnichannelConversation, foreign_id)
                assert foreign.organization_id == str(
                    other_org.id
                ) and foreign.lead_id == str(foreign_lead_id)
                assert (
                    await independent.scalar(
                        select(func.count())
                        .select_from(Lead)
                        .where(
                            Lead.organization_id == org_id,
                            Lead.phone == "+971501234584",
                        )
                    )
                    == 0
                )
                assert (
                    await independent.scalar(
                        select(func.count())
                        .select_from(FollowUp)
                        .where(FollowUp.lead_id == lead_id)
                    )
                    == 0
                )
                audits = list(
                    (
                        await independent.scalars(
                            select(AuditLog).where(AuditLog.organization_id == org_id)
                        )
                    ).all()
                )
                assert len(audits) == 2 and all(
                    row.actor_id is None and row.actor_type == "anonymous"
                    for row in audits
                )

            # The old token still claims owner. Stored membership controls access.
            async with factory() as db:
                member = await db.get(OrganizationMember, (org_id, broker_id))
                member.role = "read_only"
                await db.commit()
            for entity, item in [
                (
                    "leads",
                    {"name": "Synthetic forbidden lead", "phone": "+971501234585"},
                ),
                (
                    "properties",
                    {
                        "title": "Synthetic forbidden property",
                        "price": 200000,
                        "area_value": 1000,
                        "bedrooms": 2,
                        "bathrooms": 2,
                    },
                ),
            ]:
                denied = await client.post(
                    "/api/v1/onboarding/import/commit",
                    json={"entity_type": entity, "items": [item]},
                    headers={
                        "Authorization": "Bearer " + token,
                        "X-WefyLabs-Organization-Id": str(org_id),
                    },
                )
                assert denied.status_code == 403, denied.text
    finally:
        if tenants:
            async with factory() as cleanup:
                for org_id in tenants:
                    for table in reversed(Base.metadata.sorted_tables):
                        if "organization_id" in table.c:
                            name = '"' + table.name.replace('"', '""') + '"'
                            await cleanup.execute(
                                text(
                                    f"DELETE FROM public.{name} WHERE organization_id::text=:org"
                                ),
                                {"org": str(org_id)},
                            )
                    await cleanup.execute(
                        delete(OutboxEvent).where(OutboxEvent.tenant_id == str(org_id))
                    )
                    await cleanup.execute(
                        delete(Organization).where(Organization.id == org_id)
                    )
                for broker_id in brokers:
                    await cleanup.execute(delete(Broker).where(Broker.id == broker_id))
                await cleanup.commit()
        await engine.dispose()
