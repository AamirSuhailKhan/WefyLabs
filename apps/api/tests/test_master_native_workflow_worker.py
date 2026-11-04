"""Opt-in real Celery timer dispatch on the exact disposable local services."""
import asyncio
import os
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.celery_app import celery_app
from app.config import settings
from app.database import Base
from app.models.broker import Broker
from app.models.crm_models import Task
from app.models.organization import Organization
from app.models.outbox_models import OutboxEvent
from app.models.workflow_models import WorkflowInstance, WorkflowWaitState
from app.modules.workflow.execution.workflow_engine import WorkflowExecutionEngine
from tests.master_native_fixture import is_master_postgres_fixture
from tests.test_master_workflow_boundaries import workflow


@pytest.mark.asyncio
async def test_real_workflow_timer_worker_creates_one_task_and_replay_is_empty():
    if os.getenv("MASTER_WORKFLOW_WORKER_VERIFICATION") != "1" or not is_master_postgres_fixture(make_url(settings.DATABASE_URL)):
        pytest.skip("Requires explicitly enabled exact local PostgreSQL/Redis worker fixture")
    broker_url = urlsplit(celery_app.conf.broker_url)
    assert broker_url.path == "/15" and (
        (broker_url.hostname == "wefylabs-master-redis" and broker_url.port == 6379)
        or (broker_url.hostname in {"localhost", "127.0.0.1"} and broker_url.port == 56379)
    )
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    org_id = broker_id = None
    jobs = []
    try:
        async with factory() as db:
            existing_due = await db.scalar(select(func.count()).select_from(WorkflowWaitState).join(WorkflowInstance).where(
                WorkflowWaitState.is_resumed.is_(False), WorkflowWaitState.wait_type.in_(["DURATION", "DATE"]),
                WorkflowWaitState.resume_deadline_utc <= datetime.now(UTC), WorkflowInstance.status == "WAITING",
            ))
            if existing_due:
                pytest.skip("Dedicated database has unrelated due waits; worker proof will not consume them")
            org, broker, lead, definition = await workflow(db, wait_type="DURATION")
            org_id, broker_id = org.id, broker.id
            run = await WorkflowExecutionEngine(db).start_workflow(definition.id, str(lead.id), str(org.id), {})
            assert run.status == "WAITING"
            wait = await db.scalar(select(WorkflowWaitState).where(WorkflowWaitState.workflow_instance_id == run.id))
            wait.resume_deadline_utc = datetime.now(UTC) - timedelta(minutes=1)
            run_id, lead_id = run.id, lead.id
            await db.commit()
        results = []
        for _ in range(2):
            job = celery_app.send_task(
                "app.modules.workflow.workers.workflow_tasks.process_due_workflow_waits_task",
                queue="master_workflow_timer_verification",
            )
            jobs.append(job)
            results.append(await asyncio.to_thread(job.get, timeout=45, disable_sync_subtasks=False))
        assert results == [{"status": "SUCCESS", "resumed_count": 1}, {"status": "SUCCESS", "resumed_count": 0}]
        async with factory() as independent:
            saved = await independent.get(WorkflowInstance, run_id)
            tasks = list((await independent.scalars(select(Task).where(Task.organization_id == str(org_id)))).all())
            wait = await independent.scalar(select(WorkflowWaitState).where(WorkflowWaitState.workflow_instance_id == run_id))
            assert saved.status == "COMPLETED" and saved.completed_at is not None
            assert len(tasks) == 1 and tasks[0].lead_id == lead_id and tasks[0].broker_id == broker_id
            assert wait.is_resumed and wait.resumed_at is not None
            print({"actual_worker_results": results, "independent_task_count": len(tasks), "run_status": saved.status})
    finally:
        if org_id:
            async with factory() as cleanup:
                for table in reversed(Base.metadata.sorted_tables):
                    if "organization_id" in table.c:
                        quoted = '"' + table.name.replace('"', '""') + '"'
                        await cleanup.execute(text(f"DELETE FROM public.{quoted} WHERE organization_id::text=:org"), {"org": str(org_id)})
                await cleanup.execute(delete(OutboxEvent).where(OutboxEvent.tenant_id == str(org_id)))
                await cleanup.execute(delete(Organization).where(Organization.id == org_id))
                await cleanup.execute(delete(Broker).where(Broker.id == broker_id))
                await cleanup.commit()
        for job in jobs:
            await asyncio.to_thread(job.forget)
        await engine.dispose()
