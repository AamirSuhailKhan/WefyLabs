"""Scheduled automation revalidates persisted policy before it can enqueue."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.models.communication_models import ChannelMessage, OmnichannelConversation
from app.models.follow_up_models import CommunicationConsent, FollowUpExecution
from app.models.lead import Lead
from app.models.organization import Organization
from app.modules.communication.hub import CommunicationHub
from app.modules.follow_up.service import FollowUpOrchestratorService
from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard
from sqlalchemy import func, select

from tests.test_master_delivery_replay import fixture
from tests.followup_review_fixtures import reviewed_execution_facts


def test_canonical_channel_normalization_preserves_typed_values():
    from app.modules.communication.channels import Channel
    from app.modules.sales_action.taxonomies import CommunicationChannel

    assert all(Channel.normalize(value) is value for value in Channel)
    assert Channel.normalize(CommunicationChannel.WHATSAPP) is Channel.WHATSAPP
    assert Channel.normalize(CommunicationChannel.IN_APP) is Channel.WEB
    assert Channel.normalize("unrecognized-channel") is Channel.OTHER


async def scheduled(db):
    org, broker, lead, _ = await fixture(db)
    row = FollowUpExecution(
        lead_id=str(lead.id),
        organization_id=str(org.id),
        broker_id=str(broker.id),
        channel="WHATSAPP",
        message_body="Synthetic scheduled message",
        recipient_identifier=lead.phone,
        scheduled_for_utc=datetime.now(UTC) - timedelta(minutes=1),
        status="SCHEDULED",
    )
    row.grounded_facts=await reviewed_execution_facts(db,broker,row)
    db.add(row)
    await db.commit()
    return org, broker, lead, row


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [
        "foreign_org",
        "foreign_owner",
        "deleted",
        "converted",
        "closed_won",
        "human",
        "responded",
        "approval",
        "revoked",
        "wrong_purpose",
        "wrong_consent_org",
    ],
)
async def test_scheduled_execution_rechecks_current_scope_lifecycle_consent_and_approval(
    db_session, monkeypatch, change
):
    org, _broker, lead, row = await scheduled(db_session)
    if change == "foreign_org":
        other = Organization(
            name="Synthetic other tenant", slug="other-" + uuid.uuid4().hex
        )
        db_session.add(other)
        await db_session.flush()
        lead.organization_id = other.id
    elif change == "foreign_owner":
        row.broker_id = str(uuid.uuid4())
    elif change == "deleted":
        lead.deleted_at = datetime.now(UTC)
    elif change == "converted":
        lead.status = "converted"
    elif change == "closed_won":
        lead.pipeline_stage = "closed_won"
    elif change == "human":
        db_session.add(
            OmnichannelConversation(
                organization_id=str(org.id), lead_id=str(lead.id), control_mode="human"
            )
        )
    elif change == "responded":
        row.response_detected = True
    elif change == "approval":
        row.status = "PENDING_APPROVAL"
    else:
        consent = await db_session.scalar(
            select(CommunicationConsent).where(
                CommunicationConsent.lead_id == str(lead.id)
            )
        )
        if change == "revoked":
            consent.status = "REVOKED"
        elif change == "wrong_purpose":
            consent.purpose = "UNRELATED_PURPOSE"
        else:
            consent.organization_id = str(uuid.uuid4())
    await db_session.commit()
    send = AsyncMock()
    monkeypatch.setattr(CommunicationHub, "send_message", send)
    with pytest.raises(ValueError):
        await FollowUpOrchestratorService(db_session).dispatch_execution(
            row.id, str(org.id)
        )
    assert send.await_count == 0
    assert (
        await db_session.scalar(select(func.count()).select_from(ChannelMessage)) == 0
    )


@pytest.mark.asyncio
async def test_quiet_window_defers_without_provider_or_execution_timestamp(
    db_session, monkeypatch
):
    org, _, _, row = await scheduled(db_session)
    future = datetime.now(UTC) + timedelta(hours=6)
    monkeypatch.setattr(
        QuietHoursGuard,
        "evaluate_timing",
        lambda **kwargs: (False, future, "Asia/Dubai", "Quiet window"),
    )
    send = AsyncMock()
    monkeypatch.setattr(CommunicationHub, "send_message", send)
    result = await FollowUpOrchestratorService(db_session).dispatch_execution(
        row.id, str(org.id)
    )
    assert result["status"] == "deferred" and row.status == "SCHEDULED"
    assert row.scheduled_for_utc == future and row.executed_at is None
    assert send.await_count == 0


@pytest.mark.parametrize(
    "now,start,end,days",
    [
        (datetime(2026, 11, 2, 19, tzinfo=UTC), "18:00", "23:00", [1, 2, 3, 4, 5]),
        (datetime(2026, 11, 2, 23, tzinfo=UTC), "20:00", "11:00", [1, 2, 3, 4, 5]),
        (datetime(2026, 11, 1, 12, tzinfo=UTC), "21:00", "08:00", [1, 2, 3, 4, 5]),
    ],
)
def test_custom_quiet_windows_and_nonworking_days_produce_a_future_allowed_time(
    monkeypatch, now, start, end, days
):
    monkeypatch.setattr(QuietHoursGuard, "resolve_timezone", lambda lead: "UTC")
    policy = SimpleNamespace(
        quiet_hours_start=start, quiet_hours_end=end, working_days=days
    )
    permitted, scheduled, tz, _ = QuietHoursGuard.evaluate_timing(Lead(), policy, now)
    assert not permitted and scheduled > now
    assert scheduled.isoweekday() in days
    assert not QuietHoursGuard.is_within_quiet_hours(scheduled, tz, start, end)
