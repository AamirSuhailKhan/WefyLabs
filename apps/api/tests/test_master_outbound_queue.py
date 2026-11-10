"""Real persisted Hub queue lifecycle with explicitly mocked provider I/O."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.models.communication_models import (
    DeliveryStatusRecord,
    OmnichannelConversation,
    OutboundQueue,
)
from app.models.follow_up_models import CommunicationConsent, FollowUpExecution
from app.models.outbox_models import OutboxEvent
from app.modules.communication.channel_manager.manager import ChannelManager
from app.modules.communication.delivery_engine.engine import DeliveryEngine
from app.modules.communication.provider_adapters.base_provider import (
    CommunicationCapabilities,
    DeliveryStatusEnum,
    ProviderResponse,
    ProviderStatusEnum,
)
from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard
from app.modules.sales_action.dto import SalesActionDecisionDTO
from app.modules.sales_action.taxonomies import SalesActionStatus,SalesActionType,CommunicationChannel
from sqlalchemy import func, select

from tests.test_master_delivery_replay import fixture,reviewed


async def queued(db, response):
    org, broker, lead, _ = await fixture(db)
    decision=SalesActionDecisionDTO(action_id=str(uuid.uuid4()),lead_id=str(lead.id),organization_id=str(org.id),
        action_type=SalesActionType.ASK_QUALIFICATION,recommended_channel=CommunicationChannel.IN_APP,
        status=SalesActionStatus.HUMAN_REVIEW,reason='Synthetic reviewed queue contract',
        draft_message_body='Synthetic queued message')
    decision=await reviewed(db,broker,decision)
    send = (
        AsyncMock(side_effect=response)
        if isinstance(response, Exception)
        else AsyncMock(return_value=response)
    )
    provider = SimpleNamespace(
        provider_name="synthetic_queue",
        channel="webchat",
        send=send,
        verify_configuration=AsyncMock(return_value=ProviderStatusEnum.READY),
        capabilities=lambda: CommunicationCapabilities(),
    )
    manager = ChannelManager()
    manager.register(provider)
    engine = DeliveryEngine(manager)
    conversation = OmnichannelConversation(
        organization_id=str(org.id), lead_id=str(lead.id)
    )
    db.add(conversation)
    await db.flush()
    execution = FollowUpExecution(
        organization_id=str(org.id),
        lead_id=str(lead.id),
        broker_id=str(lead.broker_id),
        channel="WEB",
        status="SCHEDULED",
        scheduled_for_utc=datetime.now(UTC),
        recipient_identifier=lead.phone,
        message_body="Synthetic queued message",
    )
    db.add(execution)
    await db.flush()
    message = await engine.enqueue(
        conversation=conversation,
        content=execution.message_body,
        channel="webchat",
        recipient_identifier=lead.phone,
        db=db,
        sent_by_ai=True,
        sent_by_agent_id=str(broker.id),
        content_structured={'approved_decision':decision.model_dump(mode='json'),'followup_execution_id':execution.id},
        idempotency_key="followup:" + execution.id,
    )
    await db.commit()
    row = await db.scalar(
        select(OutboundQueue).where(OutboundQueue.message_id == message.id)
    )
    return engine, send, org, lead, message, row, execution


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcome,queue_status,message_status",
    [
        ("sent", "sent", "sent"),
        ("accepted", "accepted", "accepted"),
        ("no_receipt", "unknown", "unknown"),
        ("exception", "unknown", "unknown"),
        ("failure", "failed", "failed"),
    ],
)
async def test_queue_preserves_confirmed_pending_failed_or_unknown_outcomes_without_resending(
    db_session, outbound_business_hours, outcome, queue_status, message_status
):
    responses = {
        "sent": ProviderResponse(
            success=True, provider_message_id="synthetic_sent_ack", delivery_status=DeliveryStatusEnum.SENT
        ),
        "accepted": ProviderResponse(
            success=True,
            provider_message_id="synthetic_accepted_ack",
            delivery_status=DeliveryStatusEnum.ACCEPTED,
        ),
        "no_receipt": ProviderResponse(success=True),
        "exception": RuntimeError("synthetic-secret-that-must-not-leak"),
        "failure": ProviderResponse(
            success=False,
            delivery_status=DeliveryStatusEnum.CONFIGURATION_REQUIRED,
            error_code="CONFIGURATION_REQUIRED",
        ),
    }
    engine, send, _org, _lead, message, row, execution = await queued(
        db_session, responses[outcome]
    )
    await engine.process_queue_item(row, db_session)
    await db_session.commit()
    await engine.process_queue_item(row, db_session)
    await db_session.refresh(message)
    await db_session.refresh(execution)
    assert send.await_count == 1
    assert row.status == queue_status and message.delivery_status == message_status
    assert "synthetic-secret" not in str(row.last_error)
    if outcome == "sent":
        assert (
            message.sent_at is not None
            and execution.executed_at is not None
            and execution.status == "SENT"
        )
    else:
        assert message.sent_at is None and execution.executed_at is None
    if outcome == "accepted":
        assert message.provider_message_id == "synthetic_accepted_ack"
    if outcome in ("exception", "no_receipt"):
        assert message.failed_at is None and execution.status == "HUMAN_REVIEW"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change", ["optout", "terminal", "recipient", "payload_org", "conversation_org"]
)
async def test_queue_revalidates_current_policy_and_parent_before_provider_send(
    db_session, outbound_business_hours, change
):
    engine, send, _org, lead, message, row, _ = await queued(
        db_session, ProviderResponse(success=True, provider_message_id="synthetic_ack")
    )
    if change == "optout":
        consent = await db_session.scalar(
            select(CommunicationConsent).where(
                CommunicationConsent.lead_id == str(lead.id)
            )
        )
        consent.status = "REVOKED"
    elif change == "terminal":
        lead.status = "converted"
    elif change == "recipient":
        row.recipient_identifier = "stale-recipient"
    elif change == "payload_org":
        row.payload = {**row.payload, "organization_id": str(uuid.uuid4())}
    else:
        parent = await db_session.get(OmnichannelConversation, message.conversation_id)
        parent.organization_id = str(uuid.uuid4())
    await db_session.commit()
    # Recipient equality applies to external channels; web uses a session identifier.
    if change == "recipient":
        row.channel = "whatsapp"
        await db_session.commit()
    result = await engine.process_queue_item(row, db_session)
    assert not result.success and send.await_count == 0 and row.status == "failed"


@pytest.mark.asyncio
async def test_queue_quiet_window_is_deferred_without_claim_or_provider(
    db_session, monkeypatch
):
    engine, send, _, _, message, row, _ = await queued(
        db_session, ProviderResponse(success=True, provider_message_id="synthetic_ack")
    )
    future = datetime.now(UTC) + timedelta(hours=6)
    monkeypatch.setattr(
        QuietHoursGuard,
        "evaluate_timing",
        lambda **kwargs: (False, future, "UTC", "Quiet window"),
    )
    result = await engine.process_queue_item(row, db_session)
    assert (
        not result.success and row.status == "retry" and row.next_attempt_at == future
    )
    assert row.retry_count == 0 and send.await_count == 0
    assert message.sent_at is None


@pytest.mark.asyncio
async def test_accepted_callback_is_scoped_idempotent_and_updates_actual_execution(
    db_session, outbound_business_hours
):
    engine, _, org, _, message, row, execution = await queued(
        db_session,
        ProviderResponse(
            success=True,
            provider_message_id="synthetic_async_ack",
            delivery_status=DeliveryStatusEnum.ACCEPTED,
        ),
    )
    await engine.process_queue_item(row, db_session)
    await db_session.commit()
    before = await db_session.scalar(
        select(func.count()).select_from(DeliveryStatusRecord)
    )
    for _ in range(2):
        await engine.update_delivery_status(
            db_session,
            "synthetic_async_ack",
            "delivered",
            "webchat",
            "synthetic_queue",
            organization_id=str(org.id),
        )
        await db_session.commit()
    await db_session.refresh(message)
    await db_session.refresh(execution)
    assert (
        message.delivery_status == "delivered"
        and message.sent_at
        and message.delivered_at
    )
    assert execution.status == "DELIVERED" and execution.executed_at
    assert (
        await db_session.scalar(select(func.count()).select_from(DeliveryStatusRecord))
        == before + 1
    )
    assert (
        await db_session.scalar(
            select(func.count())
            .select_from(OutboxEvent)
            .where(OutboxEvent.event_type == "message.delivered")
        )
        == 1
    )
