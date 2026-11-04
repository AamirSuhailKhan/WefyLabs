"""Opt-in local PostgreSQL workflow HTTP/auth and independent persistence proof."""

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.database import Base, get_db
from app.dependencies import clear_ambient_tenant
from app.models.broker import Broker
from app.models.crm_models import Task
from app.models.organization import Organization, OrganizationMember
from app.models.outbox_models import OutboxEvent
from app.models.workflow_models import WorkflowApproval, WorkflowInstance
from app.modules.auth.service import create_access_token
from app.modules.workflow.execution.workflow_engine import WorkflowExecutionEngine
from app.modules.workflow.router import router
from tests.master_native_fixture import is_master_postgres_fixture
from tests.test_master_workflow_boundaries import workflow


@pytest.mark.asyncio
async def test_native_workflow_http_ownership_approval_and_stored_role_denial():
    if not is_master_postgres_fixture(make_url(settings.DATABASE_URL)):
        pytest.skip("Requires exact isolated local PostgreSQL fixture")
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    tenants, brokers = [], []
    try:
        async with factory() as db:
            org, broker, lead, definition = await workflow(db, gate=True)
            tenants.append(org.id)
            brokers.append(broker.id)
            (
                foreign_org,
                foreign_broker,
                foreign_lead,
                foreign_definition,
            ) = await workflow(db, gate=True)
            tenants.append(foreign_org.id)
            brokers.append(foreign_broker.id)
            foreign_run = await WorkflowExecutionEngine(db).start_workflow(
                foreign_definition.id,
                str(foreign_lead.id),
                str(foreign_org.id),
                {},
            )
            foreign_ticket = await db.scalar(
                select(WorkflowApproval).where(
                    WorkflowApproval.workflow_instance_id == foreign_run.id
                )
            )
            token = create_access_token(
                {
                    "sub": str(broker.id),
                    "auth_version": broker.auth_version,
                    "role": "owner",
                }
            )
            org_id, broker_id, lead_id, definition_id = (
                org.id,
                broker.id,
                lead.id,
                definition.id,
            )
            foreign_definition_id, foreign_lead_id, foreign_ticket_id = (
                foreign_definition.id,
                foreign_lead.id,
                foreign_ticket.id,
            )
        app = FastAPI()
        app.include_router(router)

        async def database():
            async with factory() as db:
                yield db

        app.dependency_overrides[get_db] = database
        headers = {
            "Authorization": "Bearer " + token,
            "X-WefyLabs-Organization-Id": str(org_id),
        }
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://synthetic.local",
            headers=headers,
        ) as client:
            for path in [foreign_definition_id, "runs/" + foreign_run.id]:
                denied = await client.get("/api/v1/workflows/" + path)
                assert denied.status_code == 404, denied.text
            denied = await client.post(
                f"/api/v1/workflows/approvals/{foreign_ticket_id}/decide",
                json={"decision": "APPROVED"},
            )
            assert denied.status_code == 404, denied.text
            runs = await client.get("/api/v1/workflows/runs")
            assert runs.status_code == 200 and runs.json() == []
            graph = await client.get(f"/api/v1/workflows/{definition_id}")
            assert graph.status_code == 200, graph.text
            assert graph.json()["version_number"] == 1
            assert [node["id"] for node in graph.json()["nodes"]] == [
                "start",
                "gate",
                "task",
                "end",
            ]
            created = await client.post(
                "/api/v1/workflows",
                json={
                    "name": "Synthetic HTTP-created task workflow",
                    "category": "operations",
                    "trigger_type": "Manual",
                    "nodes": graph.json()["nodes"],
                    "edges": graph.json()["edges"],
                },
            )
            assert created.status_code == 201, created.text
            assert created.json()["status"] == "DRAFT"
            definition_id = created.json()["id"]
            published = await client.post(f"/api/v1/workflows/{definition_id}/publish")
            assert (
                published.status_code == 200
                and published.json()["status"] == "PUBLISHED"
            ), published.text
            denied = await client.post(
                f"/api/v1/workflows/{definition_id}/execute",
                params={"entity_id": str(foreign_lead_id)},
            )
            assert denied.status_code == 400, denied.text
            started = await client.post(
                f"/api/v1/workflows/{definition_id}/execute",
                params={"entity_id": str(lead_id)},
                json={
                    "lead_id": str(foreign_lead_id),
                    "workflow_approvals": {"gate": {"decision": "APPROVED"}},
                },
            )
            assert started.status_code == 200, started.text
            assert started.json()["status"] == "WAITING"
            run_id = started.json()["id"]
            async with factory() as independent:
                ticket = await independent.scalar(
                    select(WorkflowApproval).where(
                        WorkflowApproval.workflow_instance_id == run_id
                    )
                )
                ticket_id = ticket.id
                assert (
                    await independent.scalar(
                        select(func.count())
                        .select_from(Task)
                        .where(Task.organization_id == str(org_id))
                    )
                    == 0
                )
            approved = await client.post(
                f"/api/v1/workflows/approvals/{ticket_id}/decide",
                json={"decision": "APPROVED"},
            )
            assert approved.status_code == 200, approved.text
            replay = await client.post(
                f"/api/v1/workflows/approvals/{ticket_id}/decide",
                json={"decision": "APPROVED"},
            )
            assert replay.status_code == 200, replay.text
            async with factory() as independent:
                saved = await independent.get(WorkflowInstance, run_id)
                assert saved.status == "COMPLETED" and saved.context_data[
                    "lead_id"
                ] == str(lead_id)
                tasks = list(
                    (
                        await independent.scalars(
                            select(Task).where(Task.organization_id == str(org_id))
                        )
                    ).all()
                )
                assert (
                    len(tasks) == 1
                    and tasks[0].lead_id == lead_id
                    and tasks[0].broker_id == broker_id
                )
                assert (
                    await independent.get(WorkflowApproval, foreign_ticket_id)
                ).status == "PENDING"
                member = await independent.get(OrganizationMember, (org_id, broker_id))
                member.role = "read_only"
                await independent.commit()
            denied = await client.post(
                f"/api/v1/workflows/{definition_id}/execute",
                params={"entity_id": str(lead_id)},
            )
            assert denied.status_code == 403, denied.text
    finally:
        clear_ambient_tenant()
        if tenants:
            async with factory() as cleanup:
                for org_id in tenants:
                    for table in reversed(Base.metadata.sorted_tables):
                        if "organization_id" in table.c:
                            quoted = '"' + table.name.replace('"', '""') + '"'
                            await cleanup.execute(
                                text(
                                    f"DELETE FROM public.{quoted} WHERE organization_id::text=:org"
                                ),
                                {"org": str(org_id)},
                            )
                    await cleanup.execute(
                        delete(OutboxEvent).where(OutboxEvent.tenant_id == str(org_id))
                    )
                    await cleanup.execute(
                        delete(Organization).where(Organization.id == org_id)
                    )
                for broker_id in brokers:
                    await cleanup.execute(delete(Broker).where(Broker.id == broker_id))
                await cleanup.commit()
        await engine.dispose()
