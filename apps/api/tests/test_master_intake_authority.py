"""Unverified contact matches cannot impersonate customers or overwrite CRM facts."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.infrastructure.events.event_bus import event_bus
from app.infrastructure.tenancy.scope import TenantIsolationError
from app.models.acquisition_models import LeadAcquisitionEvent
from app.models.broker import Broker
from app.models.communication_models import OmnichannelConversation
from app.models.crm_models import Activity
from app.models.follow_up import FollowUp
from app.models.lead import Lead
from app.models.memory_models import MemoryRecord
from app.models.organization import OrganizationMember
from app.modules.customer_intelligence.schemas import RequirementUpdateDTO
from app.modules.customer_intelligence.service import CustomerIntelligenceService
from app.modules.lead_acquisition.dto.acquisition_dto import (
    CanonicalLeadIntakeDTO,
    UniversalSourceType,
)
from app.modules.lead_acquisition.services.universal_intake_service import (
    UniversalIntakeService,
)
from sqlalchemy import func, select

from tests.test_master_commitment_integrity import fixture


async def verified_customer(db):
    org, broker, lead, _ = await fixture(db)
    lead.budget_currency = "INR"
    lead.budget_max = 1000000
    lead.property_type = "villa"
    lead.last_message_at = datetime.now(UTC) - timedelta(days=3)
    memory = MemoryRecord(
        organization_id=str(org.id),
        lead_id=str(lead.id),
        memory_type="BUDGET",
        key="budget_max",
        value_json={"budget_max": 1000000, "currency": "INR"},
        value_text="1000000",
        source_type="CRM_VERIFIED",
        confidence=0.92,
        importance=0.9,
        status="ACTIVE",
        version_number=1,
        is_customer_safe=True,
    )
    db.add(memory)
    await db.commit()
    return org, broker, lead, memory


@pytest.fixture(autouse=True)
def isolate_external_subscribers(monkeypatch):
    monkeypatch.setattr(event_bus, "_handlers", {})
    monkeypatch.setattr(event_bus, "_wildcard_handlers", [])


@pytest.mark.asyncio
async def test_anonymous_website_preserves_verified_facts_and_cannot_trigger_existing_lead_automation(
    db_session,
):
    org, _, lead, memory = await verified_customer(db_session)
    old_reply = lead.last_message_at
    result = await UniversalIntakeService(db_session).ingest_lead(
        str(org.id),
        CanonicalLeadIntakeDTO(
            source_type=UniversalSourceType.WEBSITE,
            phone=lead.phone,
            budget_max=300000,
            property_type="apartment",
            idempotency_key=str(uuid.uuid4()),
        ),
    )
    await db_session.refresh(lead)
    await db_session.refresh(memory)
    assert lead.budget_max == 1000000 and lead.property_type == "villa"
    assert (
        memory.source_type == "CRM_VERIFIED"
        and memory.value_json["budget_max"] == 1000000
    )
    observed_reply = (
        lead.last_message_at
        if lead.last_message_at.tzinfo
        else lead.last_message_at.replace(tzinfo=UTC)
    )
    assert observed_reply == old_reply
    assert result.identity_outcome == "UNVERIFIED_CONTACT_MATCH"
    assert all(
        result.activations[key] == "not_started_unverified_contact_match"
        for key in ("qualification", "matching", "follow_up", "revenue_autopilot")
    )
    assert await db_session.scalar(select(func.count()).select_from(FollowUp)) == 0
    activity = await db_session.scalar(
        select(Activity).where(Activity.activity_type == "unverified_inquiry")
    )
    assert activity.actor_id is None and activity.title == "Unverified inquiry received"


@pytest.mark.asyncio
async def test_authenticated_import_cannot_bypass_memory_priority_through_lead_columns(
    db_session,
):
    org, broker, lead, memory = await verified_customer(db_session)
    await UniversalIntakeService(db_session).ingest_lead(
        str(org.id),
        CanonicalLeadIntakeDTO(
            source_type=UniversalSourceType.CSV,
            phone=lead.phone,
            budget_max=300000,
            property_type="apartment",
            idempotency_key=str(uuid.uuid4()),
        ),
        actor_id=str(broker.id),
    )
    await db_session.refresh(lead)
    await db_session.refresh(memory)
    assert lead.budget_max == 1000000 and lead.property_type == "villa"
    assert memory.value_json["budget_max"] == 1000000 and memory.version_number == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role,allowed",
    [("agent", False), ("owner", True), ("admin", True), ("manager", True)],
)
async def test_only_current_owner_or_authorized_org_role_can_update_existing_customer(
    db_session, role, allowed
):
    org, _, lead, memory = await verified_customer(db_session)
    actor = Broker(
        name="Synthetic intake actor", email=uuid.uuid4().hex + "@example.com"
    )
    db_session.add(actor)
    await db_session.flush()
    db_session.add(
        OrganizationMember(organization_id=org.id, broker_id=actor.id, role=role)
    )
    await db_session.commit()
    await UniversalIntakeService(db_session).ingest_lead(
        str(org.id),
        CanonicalLeadIntakeDTO(
            source_type=UniversalSourceType.API,
            phone=lead.phone,
            budget_max=600000,
            property_type="apartment",
            idempotency_key=str(uuid.uuid4()),
        ),
        actor_id=str(actor.id),
    )
    await db_session.refresh(lead)
    await db_session.refresh(memory)
    assert lead.budget_max == (600000 if allowed else 1000000)
    assert memory.source_type == ("AGENT_CONFIRMED" if allowed else "CRM_VERIFIED")


@pytest.mark.asyncio
async def test_rejected_memory_write_cannot_change_canonical_currency_or_budget(
    db_session,
):
    org, broker, lead, memory = await verified_customer(db_session)
    await CustomerIntelligenceService(db_session).update_requirements(
        str(org.id),
        str(lead.id),
        RequirementUpdateDTO(budget_max=300000, currency="USD", source="IMPORTED"),
        actor=str(broker.id),
        expected_broker_id=str(broker.id),
    )
    await db_session.refresh(lead)
    await db_session.refresh(memory)
    assert lead.budget_max == 1000000 and lead.budget_currency == "INR"
    assert memory.value_json == {"budget_max": 1000000, "currency": "INR"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role", ["read_only", "finance", "analyst", "support", "unrecognized"]
)
async def test_nonwriting_roles_cannot_gain_intake_authority_even_for_owned_lead(
    db_session, role
):
    org, broker, lead, _ = await verified_customer(db_session)
    member = await db_session.get(OrganizationMember, (org.id, broker.id))
    member.role = role
    await db_session.commit()
    with pytest.raises(TenantIsolationError) as denied:
        await UniversalIntakeService(db_session).ingest_lead(
            str(org.id),
            CanonicalLeadIntakeDTO(
                source_type=UniversalSourceType.API,
                phone=lead.phone,
                budget_max=300000,
            ),
            actor_id=str(broker.id),
        )
    assert denied.value.status_code == 403
    await db_session.refresh(lead)
    assert lead.budget_max == 1000000
    assert (
        await db_session.scalar(select(func.count()).select_from(LeadAcquisitionEvent))
        == 0
    )


@pytest.mark.asyncio
async def test_foreign_conversation_is_rejected_before_creating_any_lead_or_event(
    db_session,
):
    org, broker, _, _ = await verified_customer(db_session)
    other, _, other_lead, _ = await fixture(db_session)
    conversation = OmnichannelConversation(
        organization_id=str(other.id), lead_id=str(other_lead.id)
    )
    db_session.add(conversation)
    await db_session.commit()
    baseline = await db_session.scalar(select(func.count()).select_from(Lead))
    with pytest.raises(TenantIsolationError) as denied:
        await UniversalIntakeService(db_session).ingest_lead(
            str(org.id),
            CanonicalLeadIntakeDTO(
                source_type=UniversalSourceType.API,
                phone="+971501234581",
                conversation_id=conversation.id,
            ),
            actor_id=str(broker.id),
        )
    assert denied.value.status_code == 403
    await db_session.refresh(conversation)
    assert conversation.organization_id == str(
        other.id
    ) and conversation.lead_id == str(other_lead.id)
    assert await db_session.scalar(select(func.count()).select_from(Lead)) == baseline
    assert (
        await db_session.scalar(select(func.count()).select_from(LeadAcquisitionEvent))
        == 0
    )


@pytest.mark.asyncio
async def test_unverified_contact_cannot_graft_a_same_tenant_conversation(db_session):
    org, broker, lead, _ = await verified_customer(db_session)
    other = Lead(
        organization_id=org.id,
        broker_id=broker.id,
        name="Synthetic separate visitor",
        phone="+971501234582",
    )
    db_session.add(other)
    await db_session.flush()
    conversation = OmnichannelConversation(
        organization_id=str(org.id), lead_id=str(other.id)
    )
    db_session.add(conversation)
    await db_session.commit()
    result = await UniversalIntakeService(db_session).ingest_lead(
        str(org.id),
        CanonicalLeadIntakeDTO(
            source_type=UniversalSourceType.PUBLIC_AI,
            phone=lead.phone,
            conversation_id=conversation.id,
        ),
    )
    await db_session.refresh(conversation)
    assert conversation.lead_id == str(other.id)
    assert result.conversation_id is None
    assert result.activations["conversation_link"] == "pending_verification"
