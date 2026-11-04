"""Opt-in real Celery execution on a dedicated local queue and tenant."""

import asyncio
import json
import os
import subprocess
import uuid
from urllib.parse import urlsplit

import pytest
from app.celery_app import celery_app
from app.config import settings
from app.infrastructure.events.event_bus import DomainEvent
from app.infrastructure.outbox.domain_events import TransactionalEventPublisher
from app.models.infrastructure_models import EventHistory
from app.models.organization import Organization
from app.models.outbox_models import OutboxEvent
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool


@pytest.mark.asyncio
async def test_real_domain_event_worker_persists_history_and_replay_is_empty():
    target = make_url(settings.DATABASE_URL)
    if (
        os.getenv("MASTER_DOMAIN_EVENT_WORKER_VERIFICATION") != "1"
        or target.host not in ("localhost", "127.0.0.1")
        or target.port != 55432
        or target.database != "wefylabs_master_test"
    ):
        pytest.skip("Requires dedicated local PostgreSQL/Redis worker verification")
    broker = urlsplit(celery_app.conf.broker_url)
    assert (
        broker.hostname in ("localhost", "127.0.0.1")
        and broker.port == 56379
        and broker.path == "/15"
    )
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    org_id = uuid.uuid4()
    event = DomainEvent(
        organization_id=str(org_id),
        event_type="master.domain_event.worker_verification",
        payload={"synthetic_fixture": True},
    )
    completed = False
    try:
        async with factory() as db:
            db.add(
                Organization(
                    id=org_id,
                    name="Synthetic domain event worker",
                    slug="domain-event-" + org_id.hex,
                )
            )
            await db.flush()
            first = await TransactionalEventPublisher(db, str(org_id)).publish(event)
            repeat = await TransactionalEventPublisher(db, str(org_id)).publish(event)
            assert first.id == repeat.id
            await db.commit()
        results = []
        for _ in range(2):
            job = celery_app.send_task(
                "domain_events.dispatch_outbox",
                kwargs={"organization_id": str(org_id)},
                queue="master_domain_event_verification",
            )
            result = await asyncio.to_thread(
                job.get, timeout=45, disable_sync_subtasks=False
            )
            results.append(result)
        assert results == [{"processed": 1, "failed": 0}, {"processed": 0, "failed": 0}]
        async with factory() as independent:
            row = await independent.scalar(
                select(OutboxEvent).where(OutboxEvent.event_id == event.event_id)
            )
            history = await independent.scalar(
                select(EventHistory).where(EventHistory.event_id == event.event_id)
            )
            assert row.status == "PROCESSED" and row.processed_at is not None
            assert (
                history.organization_id == str(org_id)
                and history.producer == "domain_event_outbox"
            )
        query = f"SELECT json_build_object('outbox_processed',(SELECT count(*) FROM outbox_events WHERE tenant_id='{org_id}' AND status='PROCESSED'),'history',(SELECT count(*) FROM event_history WHERE organization_id='{org_id}'))"
        proof = await asyncio.to_thread(
            subprocess.run,
            [
                "docker",
                "exec",
                "wefylabs-master-postgres",
                "psql",
                "-U",
                "wefylabs_test",
                "-d",
                "wefylabs_master_test",
                "-t",
                "-A",
                "-c",
                query,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        evidence = json.loads(proof.stdout)
        assert evidence == {"outbox_processed": 1, "history": 1}
        print(
            json.dumps({"actual_worker_results": results, "independent_psql": evidence})
        )
        completed = True
    finally:
        if completed:
            async with factory() as cleanup:
                await cleanup.execute(
                    delete(EventHistory).where(
                        EventHistory.organization_id == str(org_id)
                    )
                )
                await cleanup.execute(
                    delete(OutboxEvent).where(OutboxEvent.tenant_id == str(org_id))
                )
                await cleanup.execute(
                    delete(Organization).where(Organization.id == org_id)
                )
                await cleanup.commit()
        else:
            print(
                "Retained synthetic domain-event evidence for organization "
                + str(org_id)
            )
        await engine.dispose()
