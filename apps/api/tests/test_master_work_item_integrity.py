"""Actual parent scope and measured work-item coverage."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.models.crm_models import Task
from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.modules.follow_up.work_item_service import WorkItemService
from sqlalchemy import delete, func, select

from tests.test_master_commitment_integrity import fixture


def request(org, broker, lead, **changes):
    return dict(
        organization_id=str(org.id),
        broker_id=str(broker.id),
        lead_id=str(lead.id),
        task_type="FOLLOW_UP",
        source="HUMAN_AGENT",
        title="Synthetic scoped task",
        **changes,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [
        "foreign_lead",
        "foreign_owner",
        "deleted_lead",
        "revoked_member",
        "suspended",
        "foreign_assignee",
        "missing_conversation",
        "missing_identity",
        "missing_opportunity",
        "malformed_uuid",
    ],
)
async def test_task_rejects_invalid_parents_before_writing(db_session, change):
    org, broker, lead, _ = await fixture(db_session)
    _other, other_broker, other_lead, _ = await fixture(db_session)
    values = request(org, broker, lead)
    if change == "foreign_lead":
        values["lead_id"] = str(other_lead.id)
    if change == "foreign_owner":
        values["broker_id"] = str(other_broker.id)
    if change == "deleted_lead":
        lead.deleted_at = datetime.now(UTC)
    if change == "revoked_member":
        await db_session.execute(
            delete(OrganizationMember).where(
                OrganizationMember.organization_id == org.id
            )
        )
    if change == "suspended":
        broker.onboarding_status = "SUSPENDED"
    if change == "foreign_assignee":
        values["assigned_broker_id"] = str(other_broker.id)
    if change == "missing_conversation":
        values["conversation_id"] = str(uuid.uuid4())
    if change == "missing_identity":
        values["identity_id"] = str(uuid.uuid4())
    if change == "missing_opportunity":
        values["opportunity_id"] = str(uuid.uuid4())
    if change == "malformed_uuid":
        values["broker_id"] = "invalid-uuid"
    await db_session.flush()
    with pytest.raises(ValueError):
        await WorkItemService(db_session).create(**values)
    assert await db_session.scalar(select(func.count()).select_from(Task)) == 0


@pytest.mark.asyncio
async def test_task_key_is_tenant_scoped_and_cannot_replay_another_lead(db_session):
    org, broker, lead, _ = await fixture(db_session)
    other, other_broker, other_lead, _ = await fixture(db_session)
    service = WorkItemService(db_session)
    first = await service.create(
        **request(org, broker, lead, idempotency_key="same-source-key")
    )
    await db_session.commit()
    again = await service.create(
        **request(org, broker, lead, idempotency_key="same-source-key")
    )
    second = await service.create(
        **request(other, other_broker, other_lead, idempotency_key="same-source-key")
    )
    assert first.id == again.id and second.id != first.id
    assert first.idempotency_key != second.idempotency_key
    another = Lead(
        organization_id=org.id,
        broker_id=broker.id,
        name="Synthetic different lead",
        phone="+971501234573",
    )
    db_session.add(another)
    await db_session.flush()
    with pytest.raises(ValueError, match="different request"):
        await service.create(
            **request(org, broker, another, idempotency_key="same-source-key")
        )
    assert await db_session.scalar(select(func.count()).select_from(Task)) == 2


@pytest.mark.asyncio
async def test_next_action_count_uses_live_scoped_owned_unexpired_tasks(db_session):
    org, broker, lead, _ = await fixture(db_session)
    _, other_broker, _, _ = await fixture(db_session)
    service = WorkItemService(db_session)
    assert await service.get_active_lead_count_without_next_action(str(org.id)) == 1
    item = await service.create(**request(org, broker, lead))
    assert await service.get_active_lead_count_without_next_action(str(org.id)) == 0
    item.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.flush()
    assert await service.get_active_lead_count_without_next_action(str(org.id)) == 1
    item.expires_at = None
    item.broker_id = other_broker.id
    await db_session.flush()
    assert await service.get_active_lead_count_without_next_action(str(org.id)) == 1
    lead.deleted_at = datetime.now(UTC)
    await db_session.flush()
    assert await service.get_active_lead_count_without_next_action(str(org.id)) == 0
