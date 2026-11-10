"""Real domain persistence with explicit offline calendar/message provider boundaries."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.models.calendar_models import Meeting, Viewing
from app.models.communication_models import (
    ChannelMessage,
    OutboundQueue,
)
from app.models.follow_up_models import CommunicationConsent, ContactFatigue
from app.models.property_models import PropertyListing
from app.modules.calendar.providers.provider_interface import CalendarProvider
from app.modules.communication.channel_manager.manager import ChannelManager
from app.modules.communication.delivery_engine.engine import DeliveryEngine
from app.modules.communication.provider_adapters.base_provider import (
    CommunicationCapabilities,
    DeliveryStatusEnum,
    ProviderResponse,
    ProviderStatusEnum,
)
from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard
from app.modules.workflow.actions.action_registry import ActionRegistry
from tests.test_master_commitment_integrity import fixture


def listing(org, broker, **changes):
    return PropertyListing(
        organization_id=org.id,
        broker_id=broker.id,
        title="Synthetic actual listing",
        description="Synthetic recorded test inventory",
        price=1000000,
        currency_code="INR",
        area_value=1000,
        bedrooms=2,
        bathrooms=2,
        city="Pune",
        locality="Baner",
        **changes,
    )


class RecordedCalendarBoundary(CalendarProvider):
    """No external I/O; records the exact outbound request for domain assertions."""

    def __init__(self):
        self.requests = []

    async def get_availability(self, *args, **kwargs):
        return []

    async def create_event(self, **kwargs):
        self.requests.append(kwargs)
        return {"external_event_id": "synthetic-recorded-event", "status": "confirmed"}

    async def update_event(self, *args, **kwargs):
        return True

    async def cancel_event(self, *args, **kwargs):
        return True


@pytest.mark.asyncio
async def test_workflow_calendar_persists_one_real_booking_and_rejects_changed_replay(
    db_session,
):
    org, broker, lead, _ = await fixture(db_session)
    prop = listing(org, broker)
    db_session.add(prop)
    await db_session.commit()
    boundary = RecordedCalendarBoundary()
    registry = ActionRegistry(db_session, calendar_provider=boundary)
    params = {
        "property_id": str(prop.id),
        "slot_start_iso": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        "idempotency_key": "synthetic-booking",
    }
    context = {"lead_id": str(lead.id)}
    first = await registry.execute_action(
        "calendar.book_viewing", params, context, str(org.id)
    )
    assert first.status == "SUCCESS", first.to_dict()
    repeated = await registry.execute_action(
        "calendar.book_viewing", params, context, str(org.id)
    )
    assert repeated.result_data["booking_id"] == first.result_data["booking_id"]
    assert len(boundary.requests) == 1
    assert boundary.requests[0]["attendee_emails"] == []
    assert first.result_data["confirmation_delivery_status"] == "NOT_VERIFIED"
    db_session.expunge_all()
    saved = await db_session.get(Meeting, first.result_data["booking_id"])
    assert saved.organization_id == str(org.id) and saved.lead_id == lead.id
    assert saved.external_event_id == "synthetic-recorded-event"
    assert await db_session.scalar(select(func.count()).select_from(Viewing)) == 1
    changed = await registry.execute_action(
        "calendar.book_viewing",
        {**params, "duration_minutes": 60},
        context,
        str(org.id),
    )
    assert changed.status == "FAILED" and not changed.is_retryable
    assert len(boundary.requests) == 1


@pytest.mark.asyncio
async def test_live_workflow_calendar_refuses_default_mock_and_foreign_inventory(
    db_session,
):
    org, broker, lead, _ = await fixture(db_session)
    other, foreign_broker, _, _ = await fixture(db_session)
    own, foreign = listing(org, broker), listing(other, foreign_broker)
    db_session.add_all([own, foreign])
    await db_session.commit()
    registry = ActionRegistry(db_session)
    params = {
        "slot_start_iso": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        "idempotency_key": "synthetic-unconfigured",
    }
    for prop in (own, foreign):
        result = await registry.execute_action(
            "calendar.book_viewing",
            {**params, "property_id": str(prop.id)},
            {"lead_id": str(lead.id)},
            str(org.id),
        )
        assert result.status == "FAILED" and "booking_id" not in result.result_data
    assert await db_session.scalar(select(func.count()).select_from(Meeting)) == 0


async def approved_message(db, monkeypatch):
    org, broker, lead, _ = await fixture(db)
    monkeypatch.setattr(settings, "WHATSAPP_ENABLED", True)
    monkeypatch.setattr(settings, "LIVE_EXTERNAL_ACTIONS_ENABLED", True)
    monkeypatch.setattr(
        QuietHoursGuard,
        "evaluate_timing",
        lambda **kwargs: (True, datetime.now(UTC), "UTC", None),
    )
    from app.modules.sales_action.dto import SalesActionDecisionDTO
    from app.modules.sales_action.taxonomies import SalesActionType,SalesActionStatus,CommunicationChannel
    from tests.test_master_delivery_replay import reviewed
    decision=SalesActionDecisionDTO(action_id=str(uuid.uuid4()),lead_id=str(lead.id),organization_id=str(org.id),
        action_type=SalesActionType.ASK_QUALIFICATION,status=SalesActionStatus.HUMAN_REVIEW,
        recommended_channel=CommunicationChannel.WHATSAPP,reason='Synthetic workflow human review',
        draft_message_body='Please confirm your recorded requirements.')
    decision=await reviewed(db,broker,decision)
    send = AsyncMock(
        return_value=ProviderResponse(
            success=True,
            provider_message_id="synthetic-workflow-ack",
            delivery_status=DeliveryStatusEnum.SENT,
        )
    )
    provider = SimpleNamespace(
        channel="whatsapp",
        provider_name="synthetic_workflow",
        send=send,
        verify_configuration=AsyncMock(return_value=ProviderStatusEnum.READY),
        capabilities=lambda: CommunicationCapabilities(),
    )
    manager = ChannelManager()
    manager.register(provider)
    params = {"approved_action_id":decision.action_id,"idempotency_key":"synthetic-message"}
    return org, lead, manager, send, params


@pytest.mark.asyncio
async def test_workflow_message_queues_once_and_records_only_actual_confirmed_contact(
    db_session, monkeypatch
):
    org, lead, manager, send, params = await approved_message(db_session, monkeypatch)
    registry = ActionRegistry(db_session, channel_manager=manager)
    context = {"lead_id": str(lead.id)}
    first = await registry.execute_action(
        "communication.send_whatsapp", params, context, str(org.id)
    )
    assert first.status == "SUCCESS", first.to_dict()
    await db_session.commit()
    repeated = await registry.execute_action(
        "communication.send_whatsapp", params, context, str(org.id)
    )
    assert repeated.result_data["message_id"] == first.result_data["message_id"]
    assert first.result_data["delivery_status"] == "queued"
    assert send.await_count == 0
    assert await db_session.scalar(select(func.count()).select_from(OutboundQueue)) == 1
    message = await db_session.get(ChannelMessage, first.result_data["message_id"])
    assert message.sender_type == "AUTOMATION" and message.sent_at is None
    queue = await db_session.scalar(
        select(OutboundQueue).where(OutboundQueue.message_id == message.id)
    )
    engine = DeliveryEngine(manager)
    await engine.process_queue_item(queue, db_session)
    await db_session.commit()
    await engine.process_queue_item(queue, db_session)
    await engine.update_delivery_status(
        db_session,
        "synthetic-workflow-ack",
        "delivered",
        "whatsapp",
        "synthetic_workflow",
        organization_id=str(org.id),
    )
    await db_session.commit()
    fatigue = await db_session.scalar(
        select(ContactFatigue).where(ContactFatigue.lead_id == str(lead.id))
    )
    assert (
        send.await_count == 1
        and fatigue.total_messages_sent == 1
        and fatigue.consecutive_no_replies == 1
    )
    assert fatigue.last_contacted_at is not None


@pytest.mark.asyncio
async def test_workflow_template_approval_cannot_replace_exact_human_review(db_session,monkeypatch):
    org,lead,manager,send,params=await approved_message(db_session,monkeypatch)
    params.pop('approved_action_id')
    params['template_id']='synthetic-provider-template'
    result=await ActionRegistry(db_session,channel_manager=manager).execute_action(
        'communication.send_whatsapp',params,{'lead_id':str(lead.id)},str(org.id))
    assert result.status=='FAILED' and result.error_message=='PERSISTED_HUMAN_APPROVAL_REQUIRED'
    assert send.await_count==0
    assert await db_session.scalar(select(func.count()).select_from(OutboundQueue))==0


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["consent", "recipient", "template", "channel"])
async def test_workflow_message_denials_do_not_fabricate_a_queue_record(
    db_session, monkeypatch, change
):
    org, lead, manager, send, params = await approved_message(db_session, monkeypatch)
    if change == "consent":
        consent = await db_session.scalar(
            select(CommunicationConsent).where(
                CommunicationConsent.lead_id == str(lead.id)
            )
        )
        consent.status = "OPTED_OUT"
    elif change == "recipient":
        params["phone"] = "+971501234599"
    elif change == "template":
        params["template_id"] = str(uuid.uuid4())
    else:
        monkeypatch.setattr(settings, "WHATSAPP_ENABLED", False)
    await db_session.commit()
    result = await ActionRegistry(db_session, channel_manager=manager).execute_action(
        "communication.send_whatsapp", params, {"lead_id": str(lead.id)}, str(org.id)
    )
    assert result.status == "FAILED" and "message_id" not in result.result_data
    assert send.await_count == 0
    assert await db_session.scalar(select(func.count()).select_from(OutboundQueue)) == 0


@pytest.mark.asyncio
async def test_workflow_recommendation_returns_actual_empty_matches_after_hard_filter(
    db_session,
):
    org, broker, lead, _ = await fixture(db_session)
    # Both the fixture's INR100 listing and the INR1m listing exceed this cap.
    lead.budget_max = 50
    lead.budget_currency = "INR"
    lead.transaction_type = "buy"
    db_session.add(listing(org, broker))
    await db_session.commit()
    result = await ActionRegistry(db_session).execute_action(
        "recommendation.generate_properties", {}, {"lead_id": str(lead.id)}, str(org.id)
    )
    assert result.status == "SUCCESS", result.to_dict()
    assert result.result_data["recommended_properties_count"] == 0
    assert (
        result.result_data["property_ids"] == []
        and result.result_data["top_match_score"] is None
    )
