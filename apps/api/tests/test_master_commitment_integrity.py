"""Grounded promise deadlines, durable identity, scope and atomic fulfillment."""

import uuid
from datetime import UTC, datetime, timedelta, timezone

import pytest
from app.models.crm_models import Commitment, Task
from app.models.organization import OrganizationMember
from app.modules.follow_up.commitment_service import CommitmentService
from sqlalchemy import func, select

from tests.test_master_delivery_replay import fixture as delivery_fixture


async def fixture(db):
    result = await delivery_fixture(db)
    org, broker, _, _ = result
    db.add(OrganizationMember(organization_id=org.id, broker_id=broker.id))
    await db.flush()
    return result


@pytest.mark.asyncio
@pytest.mark.parametrize("owner", ["COMPANY", "CUSTOMER"])
async def test_unknown_deadline_remains_unknown_and_source_replay_has_one_task(
    db_session, owner
):
    org, broker, lead, _ = await fixture(db_session)
    service = CommitmentService(db_session)
    record = (
        service.record_company_commitment
        if owner == "COMPANY"
        else service.record_customer_commitment
    )
    first = await record(
        str(org.id),
        str(lead.id),
        str(broker.id),
        "Synthetic promise without a deadline",
        source_message_id="synthetic-source",
    )
    await db_session.commit()
    repeat = await record(
        str(org.id),
        str(lead.id),
        str(broker.id),
        "Synthetic promise without a deadline",
        source_message_id="synthetic-source",
    )
    assert repeat.id == first.id and repeat.owner == owner and repeat.due_at is None
    task = await db_session.get(Task, first.work_item_id)
    assert task.task_type == "INTERNAL_REVIEW" and task.due_at is not None
    assert "No deadline was stated" in task.reason and "internal review" in task.reason
    assert await db_session.scalar(select(func.count()).select_from(Commitment)) == 1
    assert await db_session.scalar(select(func.count()).select_from(Task)) == 1


@pytest.mark.asyncio
async def test_same_source_can_record_distinct_promises_but_cannot_change_one_deadline(
    db_session,
):
    org, broker, lead, _ = await fixture(db_session)
    service = CommitmentService(db_session)
    due = datetime.now(UTC) + timedelta(days=1)
    args = (str(org.id), str(lead.id), str(broker.id), "Synthetic first promise")
    first = await service.record_company_commitment(
        *args, due_at=due, source_message_id="synthetic-source"
    )
    await db_session.commit()
    same_instant = due.astimezone(timezone(timedelta(hours=5, minutes=30)))
    replay = await service.record_company_commitment(
        *args, due_at=same_instant, source_message_id="synthetic-source"
    )
    assert replay.id == first.id
    with pytest.raises(ValueError, match="different recorded deadline"):
        await service.record_company_commitment(
            *args, due_at=due + timedelta(hours=1), source_message_id="synthetic-source"
        )
    second = await service.record_company_commitment(
        str(org.id),
        str(lead.id),
        str(broker.id),
        "Synthetic second promise",
        source_message_id="synthetic-source",
    )
    assert second.id != first.id and second.work_item_id != first.work_item_id
    assert await db_session.scalar(select(func.count()).select_from(Commitment)) == 2
    assert await db_session.scalar(select(func.count()).select_from(Task)) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change", ["organization", "broker", "deleted", "conversation", "naive_deadline"]
)
async def test_promise_rejects_unavailable_parent_or_ambiguous_deadline_before_creation(
    db_session, change
):
    org, broker, lead, _ = await fixture(db_session)
    if change == "deleted":
        lead.deleted_at = datetime.now(UTC)
        await db_session.commit()
    options = {"conversation_id": str(uuid.uuid4())} if change == "conversation" else {}
    if change == "naive_deadline":
        options["due_at"] = datetime(2030, 1, 1)
    with pytest.raises(ValueError):
        await CommitmentService(db_session).record_customer_commitment(
            str(uuid.uuid4()) if change == "organization" else str(org.id),
            str(lead.id),
            str(uuid.uuid4()) if change == "broker" else str(broker.id),
            "Synthetic protected promise",
            **options,
        )
    assert await db_session.scalar(select(func.count()).select_from(Commitment)) == 0
    assert await db_session.scalar(select(func.count()).select_from(Task)) == 0


@pytest.mark.asyncio
async def test_failed_linked_task_transition_cannot_mark_promise_fulfilled(db_session):
    org, broker, lead, _ = await fixture(db_session)
    service = CommitmentService(db_session)
    promise = await service.record_company_commitment(
        str(org.id), str(lead.id), str(broker.id), "Synthetic pending promise"
    )
    task = await db_session.get(Task, promise.work_item_id)
    task.status = "cancelled"
    await db_session.commit()
    with pytest.raises(ValueError, match="Invalid transition"):
        await service.mark_fulfilled(promise.id, str(org.id))
    await db_session.refresh(promise)
    assert promise.status == "PENDING" and promise.fulfilled_at is None


@pytest.mark.asyncio
async def test_explicit_fulfillment_completes_linked_task_and_replays_without_new_audit(
    db_session,
):
    org, broker, lead, _ = await fixture(db_session)
    service = CommitmentService(db_session)
    promise = await service.record_company_commitment(
        str(org.id),
        str(lead.id),
        str(broker.id),
        "Synthetic manually confirmed promise",
    )
    first = await service.mark_fulfilled(
        promise.id, str(org.id), notes="Synthetic manual confirmation"
    )
    task = await db_session.get(Task, promise.work_item_id)
    before = task.reason
    await db_session.commit()
    second = await service.mark_fulfilled(promise.id, str(org.id))
    assert (
        first.id == second.id and second.status == "FULFILLED" and second.fulfilled_at
    )
    assert task.status == "completed" and task.reason == before
