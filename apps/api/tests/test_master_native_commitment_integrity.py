"""Independent PostgreSQL sessions converge concurrent source-message replays."""

import asyncio
import uuid

import pytest
from app.config import settings
from app.models.broker import Broker
from app.models.crm_models import Commitment, Task
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember
from app.modules.follow_up.commitment_service import CommitmentService
from app.modules.follow_up.work_item_service import WorkItemService
from sqlalchemy import delete, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.master_native_fixture import is_master_postgres_fixture


@pytest.mark.asyncio
async def test_native_promise_replay_has_one_unknown_deadline_and_one_internal_review():
    target = make_url(settings.DATABASE_URL)
    if not is_master_postgres_fixture(target):
        pytest.skip("Requires explicitly isolated local PostgreSQL fixture")
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    org_id, broker_id, lead_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    try:
        async with factory() as db:
            db.add_all(
                [
                    Organization(
                        id=org_id,
                        name="Synthetic concurrent promise tenant",
                        slug="promise-" + org_id.hex,
                    ),
                    Broker(
                        id=broker_id,
                        name="Synthetic promise broker",
                        email=broker_id.hex + "@example.com",
                    ),
                ]
            )
            await db.flush()
            db.add(OrganizationMember(organization_id=org_id, broker_id=broker_id))
            db.add(
                Lead(
                    id=lead_id,
                    organization_id=org_id,
                    broker_id=broker_id,
                    name="Synthetic promise lead",
                    phone="+971501234572",
                    status="active",
                )
            )
            await db.commit()

        async def record():
            async with factory() as db:
                row = await CommitmentService(db).record_customer_commitment(
                    str(org_id),
                    str(lead_id),
                    str(broker_id),
                    "Synthetic customer promise without a stated deadline",
                    source_message_id="synthetic-concurrent-source",
                )
                value = row.id
                await db.commit()
                return value

        first, second = await asyncio.gather(record(), record())
        assert first == second
        async with factory() as independent:
            assert (
                await independent.scalar(
                    select(func.count())
                    .select_from(Commitment)
                    .where(Commitment.organization_id == str(org_id))
                )
                == 1
            )
            assert (
                await independent.scalar(
                    select(func.count())
                    .select_from(Task)
                    .where(Task.organization_id == str(org_id))
                )
                == 1
            )
            promise = await independent.get(Commitment, first)
            task = await independent.get(Task, promise.work_item_id)
            assert promise.lead_id == lead_id and promise.due_at is None
            assert (
                task.task_type == "INTERNAL_REVIEW"
                and "No deadline was stated" in task.reason
            )
            assert (
                await WorkItemService(
                    independent
                ).get_active_lead_count_without_next_action(str(org_id))
                == 0
            )

        # No lead lock serializes these inserts: force both real sessions to
        # observe an absent key before testing unique-index/savepoint recovery.
        barrier = asyncio.Barrier(2)

        class RacingWorkItems(WorkItemService):
            async def _find_by_idempotency_key(self, key, organization_id):
                row = await super()._find_by_idempotency_key(key, organization_id)
                if key.startswith("wi:") and row is None:
                    await barrier.wait()
                return row

        async def create_direct():
            async with factory() as db:
                row = await RacingWorkItems(db).create(
                    organization_id=str(org_id),
                    broker_id=str(broker_id),
                    task_type="INTERNAL_REVIEW",
                    source="HUMAN_AGENT",
                    title="Synthetic concurrent standalone review",
                    idempotency_key="synthetic-standalone-race",
                )
                value = row.id
                await db.commit()
                return value

        one, two = await asyncio.gather(create_direct(), create_direct())
        assert one == two
        async with factory() as independent:
            assert (
                await independent.scalar(
                    select(func.count())
                    .select_from(Task)
                    .where(Task.organization_id == str(org_id))
                )
                == 2
            )
    finally:
        async with factory() as cleanup:
            await cleanup.execute(
                delete(Commitment).where(Commitment.organization_id == str(org_id))
            )
            await cleanup.execute(
                delete(Task).where(Task.organization_id == str(org_id))
            )
            await cleanup.execute(delete(Lead).where(Lead.id == lead_id))
            await cleanup.execute(delete(Broker).where(Broker.id == broker_id))
            await cleanup.execute(delete(Organization).where(Organization.id == org_id))
            await cleanup.commit()
        await engine.dispose()
