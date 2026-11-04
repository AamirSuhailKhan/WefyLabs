"""Real PostgreSQL HTTP commits, whole-batch rollback and concurrent outbox claims."""

import asyncio
import uuid

import httpx
import pytest
from app.config import settings
from app.database import Base, get_db
from app.dependencies import get_current_broker
from app.infrastructure.outbox.domain_events import dispatch_domain_events
from app.models.broker import Broker
from app.models.infrastructure_models import EventHistory
from app.models.lead import Lead
from app.models.onboarding_models import OnboardingState
from app.models.organization import Organization, OrganizationMember
from app.models.outbox_models import OutboxEvent
from app.models.property_models import PropertyListing
from app.modules.onboarding.router import router
from fastapi import FastAPI
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.master_native_fixture import is_master_postgres_fixture
from tests.test_master_commitment_integrity import fixture


@pytest.mark.asyncio
async def test_native_csv_http_atomicity_independent_reads_and_parallel_event_claims():
    target = make_url(settings.DATABASE_URL)
    if not is_master_postgres_fixture(target):
        pytest.skip("Requires explicitly isolated local PostgreSQL fixture")
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    org_id = broker_id = None
    try:
        async with factory() as db:
            org, broker, _, _ = await fixture(db)
            org_id, broker_id = org.id, broker.id
            member = await db.get(OrganizationMember, (org_id, broker_id))
            member.role = "owner"
            await db.commit()
            app = FastAPI()
            app.include_router(router)

            async def database():
                yield db

            async def actor():
                return broker

            app.dependency_overrides[get_db] = database
            app.dependency_overrides[get_current_broker] = actor
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://synthetic.local",
            ) as client:
                property_result = await client.post(
                    "/api/v1/onboarding/import/commit",
                    json={
                        "entity_type": "properties",
                        "items": [
                            {
                                "title": "Synthetic native atomic listing",
                                "price": 200000,
                                "area_value": 1000,
                                "bedrooms": 2,
                                "bathrooms": 2,
                            }
                        ],
                    },
                )
                assert property_result.status_code == 200, property_result.text
                property_id = uuid.UUID(property_result.json()["imported_ids"][0])
                async with factory() as independent:
                    saved = await independent.get(PropertyListing, property_id)
                    assert (
                        saved.organization_id == org_id and saved.broker_id == broker_id
                    )
                    state = await independent.scalar(
                        select(OnboardingState).where(
                            OnboardingState.organization_id == org_id
                        )
                    )
                    assert "PROPERTY_SETUP" in state.completed_steps

                rejected = await client.post(
                    "/api/v1/onboarding/import/commit",
                    json={
                        "entity_type": "leads",
                        "items": [
                            {
                                "name": "Synthetic rolled-back native row",
                                "phone": "+971501234576",
                            },
                            {"name": "Synthetic invalid later row"},
                        ],
                    },
                )
                assert rejected.status_code == 400
                async with factory() as independent:
                    assert (
                        await independent.scalar(
                            select(func.count())
                            .select_from(Lead)
                            .where(
                                Lead.organization_id == org_id,
                                Lead.phone == "+971501234576",
                            )
                        )
                        == 0
                    )
                    assert (
                        await independent.scalar(
                            select(func.count())
                            .select_from(OutboxEvent)
                            .where(OutboxEvent.tenant_id == str(org_id))
                        )
                        == 0
                    )

                # Rollback expires the authentication fixture object. Refresh it
                # explicitly before using the next synthetic authenticated request.
                broker = await db.get(Broker, broker_id)
                accepted = await client.post(
                    "/api/v1/onboarding/import/commit",
                    json={
                        "entity_type": "leads",
                        "items": [
                            {
                                "name": "Synthetic native row one",
                                "phone": "+971501234577",
                            },
                            {
                                "name": "Synthetic native row two",
                                "phone": "+971501234578",
                            },
                        ],
                    },
                )
                assert accepted.status_code == 200, accepted.text
                assert accepted.json()["imported_count"] == 2
                ids = [uuid.UUID(value) for value in accepted.json()["imported_ids"]]
                async with factory() as independent:
                    assert (
                        await independent.scalar(
                            select(func.count())
                            .select_from(Lead)
                            .where(Lead.id.in_(ids), Lead.organization_id == org_id)
                        )
                        == 2
                    )
                    pending = list(
                        (
                            await independent.scalars(
                                select(OutboxEvent).where(
                                    OutboxEvent.tenant_id == str(org_id),
                                    OutboxEvent.event_type == "domain_event.dispatch",
                                )
                            )
                        ).all()
                    )
                    assert len(pending) == 2 and all(
                        row.status == "PENDING" for row in pending
                    )

        seen = []

        class Receiver:
            async def publish(self, event, *, raise_errors):
                assert raise_errors is True and event.organization_id == str(org_id)
                seen.append(event.event_id)
                await asyncio.sleep(0.05)

        async def claim():
            async with factory() as db:
                return await dispatch_domain_events(
                    db, organization_id=str(org_id), limit=1, publisher=Receiver()
                )

        results = await asyncio.gather(claim(), claim())
        assert results == [{"processed": 1, "failed": 0}] * 2
        assert len(seen) == len(set(seen)) == 2
        async with factory() as independent:
            assert (
                await independent.scalar(
                    select(func.count())
                    .select_from(EventHistory)
                    .where(EventHistory.organization_id == str(org_id))
                )
                == 2
            )
            # Generic business outbox rows are outside this dispatcher's scope.
            assert (
                await independent.scalar(
                    select(func.count())
                    .select_from(OutboxEvent)
                    .where(
                        OutboxEvent.tenant_id == str(org_id),
                        OutboxEvent.event_type == "lead.ingested",
                        OutboxEvent.status == "PENDING",
                    )
                )
                == 2
            )
    finally:
        if org_id is not None:
            async with factory() as cleanup:
                # Only the unique synthetic tenant from this exact guarded test.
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
                await cleanup.execute(delete(Broker).where(Broker.id == broker_id))
                await cleanup.commit()
        await engine.dispose()
