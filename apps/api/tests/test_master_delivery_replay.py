"""Provider boundaries are explicit mocks; rows and signed business state are real."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
import uuid
import pytest
from sqlalchemy import select, func
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.property_models import PropertyListing
from app.models.organization import Organization, OrganizationMember
from app.models.follow_up_models import CommunicationConsent, FollowUpExecution
from app.models.communication_models import ChannelMessage, OmnichannelConversation
from app.modules.communication.delivery_engine.real_delivery_engine import RealDeliveryEngine
from app.modules.communication.provider_adapters.base_provider import ProviderResponse, DeliveryStatusEnum
from app.modules.sales_action.dto import SalesActionDecisionDTO
from app.modules.sales_action.taxonomies import SalesActionStatus, SalesActionType, CommunicationChannel
from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard


async def fixture(db):
    org = Organization(name="Synthetic delivery organization", slug="delivery-" + uuid.uuid4().hex)
    broker = Broker(name="Synthetic delivery agent", email=uuid.uuid4().hex + "@example.com")
    db.add_all([org, broker]); await db.flush()
    db.add(OrganizationMember(organization_id=org.id, broker_id=broker.id, role="owner"))
    lead = Lead(broker_id=broker.id, organization_id=org.id, name="Synthetic recipient", phone="+971501234567", status="active")
    db.add(lead); await db.flush()
    db.add(CommunicationConsent(lead_id=str(lead.id), organization_id=str(org.id), channel="WHATSAPP", status="OPTED_IN"))
    await db.commit()
    listing = PropertyListing(id=uuid.uuid4(), organization_id=org.id, broker_id=broker.id,
        title="Synthetic approved inventory", description="Synthetic contract fixture", price=100,
        currency_code="INR", area_value=800, status="available")
    db.add(listing)
    await db.commit()
    decision = SalesActionDecisionDTO(action_id=str(uuid.uuid4()), lead_id=str(lead.id), organization_id=str(org.id), action_type=SalesActionType.SEND_PROPERTY_DETAILS,
        recommended_channel=CommunicationChannel.WHATSAPP, status=SalesActionStatus.APPROVED, confidence=0.8,
        matched_properties_summary=[{"property_id":str(listing.id), "price":100, "currency":"INR"}],
        reason="Synthetic explicit approved message", draft_message_body="Synthetic recorded property details")
    return org, broker, lead, decision


def engine(db, response):
    send = AsyncMock(side_effect=response) if isinstance(response, Exception) else AsyncMock(return_value=response)
    provider = SimpleNamespace(provider_name="synthetic_boundary", send=send)
    manager = SimpleNamespace(get_provider=lambda *args: provider)
    return RealDeliveryEngine(db, manager), send


async def reviewed(db, broker, decision):
    from app.modules.sales_action.approval_store import ApprovalStore
    store = ApprovalStore(db)
    await store.propose(decision, broker.id)
    await db.commit()
    return await store.approve(decision.organization_id, decision.lead_id, decision.action_id, broker.id)


@pytest.mark.asyncio
async def test_delayed_sales_action_replays_one_dispatchable_record_without_execution_time(db_session, monkeypatch):
    org, broker, lead, decision = await fixture(db_session)
    decision = await reviewed(db_session, broker, decision)
    future = datetime(2030, 1, 1, 9, tzinfo=timezone.utc)
    monkeypatch.setattr(QuietHoursGuard, "evaluate_timing", lambda **kwargs: (False, future, "Asia/Dubai", "Synthetic quiet window"))
    delivery, send = engine(db_session, ProviderResponse(success=True, provider_message_id="synthetic_ack"))
    first = await delivery.execute_sales_action_delivery(decision, lead, broker)
    repeat = await delivery.execute_sales_action_delivery(decision, lead, broker)
    assert first.status == repeat.status == SalesActionStatus.QUEUED
    assert first.executed_at is None and repeat.executed_at is None
    assert first.details["execution_id"] == repeat.details["execution_id"]
    rows = (await db_session.execute(select(FollowUpExecution).where(FollowUpExecution.organization_id == str(org.id)))).scalars().all()
    assert len(rows) == 1 and rows[0].status == "SCHEDULED" and rows[0].executed_at is None
    assert send.await_count == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome,status", [
    ("failure", SalesActionStatus.FAILED), ("missing_receipt", SalesActionStatus.HUMAN_REVIEW),
    ("exception", SalesActionStatus.HUMAN_REVIEW), ("sent", SalesActionStatus.SENT),
    ("accepted", SalesActionStatus.QUEUED),
])
async def test_delivery_replay_preserves_outcome_and_real_conversation_parent(db_session, monkeypatch, outcome, status):
    org, broker, lead, decision = await fixture(db_session)
    decision = await reviewed(db_session, broker, decision)
    monkeypatch.setattr(QuietHoursGuard, "evaluate_timing", lambda **kwargs: (True, datetime.now(timezone.utc), "Asia/Dubai", None))
    responses = {
        "failure": ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.CONFIGURATION_REQUIRED, error_code="CONFIGURATION_REQUIRED"),
        "missing_receipt": ProviderResponse(success=True, provider_message_id=None),
        "exception": RuntimeError("synthetic-secret-must-not-leak"),
        "sent": ProviderResponse(success=True, provider_message_id="synthetic-confirmed-ack", delivery_status=DeliveryStatusEnum.SENT),
        "accepted": ProviderResponse(success=True, provider_message_id="synthetic-accepted-ack", delivery_status=DeliveryStatusEnum.ACCEPTED),
    }
    delivery, send = engine(db_session, responses[outcome])
    first = await delivery.execute_sales_action_delivery(decision, lead, broker)
    repeat = await delivery.execute_sales_action_delivery(decision, lead, broker)
    assert first.status == repeat.status == status
    assert send.await_count == 1
    messages = (await db_session.execute(select(ChannelMessage).where(ChannelMessage.organization_id == str(org.id)))).scalars().all()
    assert len(messages) == 1 and messages[0].conversation_id != str(lead.id)
    parent = await db_session.get(OmnichannelConversation, messages[0].conversation_id)
    assert parent.organization_id == str(org.id) and parent.lead_id == str(lead.id)
    assert "synthetic-secret-must-not-leak" not in str(first.details)
    if status == SalesActionStatus.HUMAN_REVIEW:
        assert messages[0].delivery_status == "unknown"
        assert first.details["retryable"] is False
        assert messages[0].failed_at is None
    if outcome == "accepted":
        assert messages[0].provider_message_id == first.provider_message_id == "synthetic-accepted-ack"
        assert messages[0].delivery_status == "accepted" and first.executed_at is None


@pytest.mark.asyncio
async def test_delivery_rejects_foreign_parent_before_handoff_or_provider(db_session):
    org, broker, lead, decision = await fixture(db_session)
    delivery, send = engine(db_session, ProviderResponse(success=True, provider_message_id="synthetic_ack"))
    foreign = decision.model_copy(update={"organization_id": str(uuid.uuid4()), "action_type": SalesActionType.HUMAN_HANDOFF})
    with pytest.raises(ValueError, match="not available"):
        await delivery.execute_sales_action_delivery(foreign, lead, broker)
    assert send.await_count == 0
    assert await db_session.scalar(select(func.count()).select_from(FollowUpExecution)) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("status,pipeline_stage", [("converted", "new"), ("active", "closed_won")])
async def test_terminal_status_cannot_hide_behind_new_pipeline_stage(db_session, monkeypatch, status, pipeline_stage):
    org, broker, lead, decision = await fixture(db_session)
    lead.status = status; lead.pipeline_stage = pipeline_stage; await db_session.commit()
    delivery, send = engine(db_session, ProviderResponse(success=True, provider_message_id="synthetic_ack"))
    result = await delivery.execute_sales_action_delivery(decision, lead, broker)
    assert result.status == SalesActionStatus.BLOCKED and send.await_count == 0


@pytest.mark.asyncio
async def test_governance_denial_persists_audit_without_missing_helper(db_session, monkeypatch):
    import app.modules.autonomous_loop.phase2_governance as governance
    org, broker, lead, decision = await fixture(db_session)
    monkeypatch.setattr(QuietHoursGuard, "evaluate_timing", lambda **kwargs: (True, datetime.now(timezone.utc), "Asia/Dubai", None))
    policy = SimpleNamespace(evaluate=lambda *args, **kwargs: SimpleNamespace(is_permitted=False, block_reason="Synthetic policy denial", execution_mode=SimpleNamespace(value="MANUAL")))
    monkeypatch.setattr(governance, "get_policy_engine", lambda: policy)
    delivery, send = engine(db_session, ProviderResponse(success=True, provider_message_id="synthetic_ack"))
    result = await delivery.execute_sales_action_delivery(decision, lead, broker)
    assert result.status == SalesActionStatus.BLOCKED and send.await_count == 0
    row = await db_session.scalar(select(FollowUpExecution).where(FollowUpExecution.organization_id == str(org.id)))
    assert row.status == "BLOCKED"
