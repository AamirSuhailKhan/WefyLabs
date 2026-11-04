"""Persisted workflow scope, guarded approvals and truthful historical samples."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select

from app.database import get_db
from app.dependencies import clear_ambient_tenant, get_current_broker
from app.infrastructure.tenancy.scope import TenantIsolationError
from app.models.crm_models import Task
from app.models.organization import OrganizationMember
from app.models.workflow_models import (
    WorkflowApproval,
    WorkflowDefinition,
    WorkflowInstance,
    WorkflowNodeExecution,
    WorkflowVersion,
)
from app.modules.workflow.execution.workflow_engine import WorkflowExecutionEngine
from app.modules.workflow.router import router
from app.modules.workflow.service import WorkflowService
from app.modules.workflow.simulation.workflow_simulator import WorkflowSimulator
from tests.test_master_commitment_integrity import fixture


async def workflow(db, *, gate=False, wait_type=None):
    org, broker, lead, _ = await fixture(db)
    member = await db.get(OrganizationMember, (org.id, broker.id))
    member.role = "owner"
    definition = WorkflowDefinition(
        organization_id=str(org.id),
        name="Synthetic bounded workflow",
        trigger_type="Manual",
        status="PUBLISHED",
        is_active=True,
    )
    db.add(definition)
    await db.flush()
    nodes = [{"id": "start", "type": "TRIGGER"}]
    if gate:
        nodes.append({"id": "gate", "type": "APPROVAL"})
    if wait_type:
        nodes.append(
            {
                "id": "wait",
                "type": "WAIT",
                "duration_minutes": 30,
                "expected_event": "SyntheticCustomerReply"
                if wait_type == "EVENT_WAIT"
                else None,
            }
        )
    nodes += [
        {"id": "task", "type": "ACTION", "action_key": "crm.create_task"},
        {"id": "end", "type": "END"},
    ]
    edges = [
        {"source": first["id"], "target": second["id"]}
        for first, second in zip(nodes, nodes[1:])
    ]
    version = WorkflowVersion(
        workflow_definition_id=definition.id,
        version_number=1,
        nodes_json=nodes,
        edges_json=edges,
    )
    db.add(version)
    await db.commit()
    return org, broker, lead, definition


@pytest.mark.asyncio
async def test_foreign_workflow_and_entity_rejected_before_any_run(db_session):
    org, _, lead, definition = await workflow(db_session)
    other, _, foreign, foreign_definition = await workflow(db_session)
    scoped = WorkflowService(db_session, str(org.id))
    assert await scoped.get_definition(foreign_definition.id) is None
    with pytest.raises(TenantIsolationError):
        await scoped.publish_definition(foreign_definition.id)
    engine = WorkflowExecutionEngine(db_session)
    for definition_id, entity_id in [
        (foreign_definition.id, lead.id),
        (definition.id, foreign.id),
    ]:
        with pytest.raises(ValueError, match="unavailable"):
            await engine.start_workflow(definition_id, str(entity_id), str(org.id), {})
    assert (
        await db_session.scalar(select(func.count()).select_from(WorkflowInstance)) == 0
    )
    assert (
        await WorkflowService(db_session, str(other.id)).get_definition(
            foreign_definition.id
        )
    ).id == foreign_definition.id


@pytest.mark.asyncio
async def test_engine_binds_canonical_entity_and_persists_every_checkpoint(db_session):
    org, broker, lead, definition = await workflow(db_session)
    _, foreign_broker, foreign, _ = await workflow(db_session)
    run = await WorkflowExecutionEngine(db_session).start_workflow(
        definition.id,
        str(lead.id),
        str(org.id),
        {
            "lead_id": str(foreign.id),
            "broker_id": str(foreign_broker.id),
            "workflow_approvals": {"gate": {"decision": "APPROVED"}},
        },
    )
    assert run.status == "COMPLETED"
    assert run.context_data["lead_id"] == str(lead.id)
    assert run.context_data["broker_id"] == str(broker.id)
    assert "workflow_approvals" not in run.context_data
    tasks = list((await db_session.scalars(select(Task))).all())
    assert len(tasks) == 1 and tasks[0].lead_id == lead.id
    logs = list(
        (
            await db_session.scalars(
                select(WorkflowNodeExecution).where(
                    WorkflowNodeExecution.workflow_instance_id == run.id
                )
            )
        ).all()
    )
    assert {item.node_id for item in logs} == {"start", "task", "end"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "decision,expected,tasks",
    [("APPROVED", "COMPLETED", 1), ("REJECTED", "CANCELLED", 0),
     (" approved ", "COMPLETED", 1), (" rejected ", "CANCELLED", 0)],
)
async def test_approval_advances_once_or_cancels_without_downstream_task(
    db_session, decision, expected, tasks
):
    org, _, lead, definition = await workflow(db_session, gate=True)
    engine = WorkflowExecutionEngine(db_session)
    run = await engine.start_workflow(definition.id, str(lead.id), str(org.id), {})
    assert run.status == "WAITING" and run.current_node_id == "gate"
    ticket = await db_session.scalar(
        select(WorkflowApproval).where(WorkflowApproval.workflow_instance_id == run.id)
    )
    service = WorkflowService(db_session, str(org.id))
    await service.decide_approval(ticket.id, decision, "Synthetic owner")
    await db_session.refresh(run)
    assert run.status == expected
    await service.decide_approval(ticket.id, decision, "Synthetic owner")
    assert (
        await db_session.scalar(select(func.count()).select_from(WorkflowApproval)) == 1
    )
    assert await db_session.scalar(select(func.count()).select_from(Task)) == tasks
    with pytest.raises(ValueError, match="different decision"):
        await service.decide_approval(
            ticket.id,
            "REJECTED" if decision.strip().upper() == "APPROVED" else "APPROVED",
            "Synthetic owner",
        )
    waiting_logs = list(
        (
            await db_session.scalars(
                select(WorkflowNodeExecution).where(
                    WorkflowNodeExecution.workflow_instance_id == run.id,
                    WorkflowNodeExecution.status == "WAITING",
                )
            )
        ).all()
    )
    assert len(waiting_logs) == 1 and waiting_logs[0].node_id == "gate"


@pytest.mark.asyncio
async def test_foreign_invalid_and_expired_approval_do_not_resume_run(db_session):
    org, _, lead, definition = await workflow(db_session, gate=True)
    other, _, _, _ = await workflow(db_session)
    run = await WorkflowExecutionEngine(db_session).start_workflow(
        definition.id, str(lead.id), str(org.id), {}
    )
    ticket = await db_session.scalar(
        select(WorkflowApproval).where(WorkflowApproval.workflow_instance_id == run.id)
    )
    with pytest.raises(TenantIsolationError):
        await WorkflowService(db_session, str(other.id)).decide_approval(
            ticket.id, "APPROVED", "Synthetic foreign owner"
        )
    service = WorkflowService(db_session, str(org.id))
    with pytest.raises(ValueError, match="APPROVED or REJECTED"):
        await service.decide_approval(ticket.id, "MAYBE", "Synthetic owner")
    ticket.deadline_utc = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.commit()
    with pytest.raises(ValueError, match="elapsed"):
        await service.decide_approval(ticket.id, "APPROVED", "Synthetic owner")
    await db_session.refresh(run)
    await db_session.refresh(ticket)
    assert run.status == "WAITING" and ticket.status == "PENDING"
    assert await db_session.scalar(select(func.count()).select_from(Task)) == 0


@pytest.mark.asyncio
async def test_http_workflow_routes_use_actual_membership_and_runs_route_is_reachable(
    db_session,
):
    org, broker, lead, definition = await workflow(db_session)
    _, _, foreign_lead, foreign_definition = await workflow(db_session)
    foreign_run = await WorkflowExecutionEngine(db_session).start_workflow(
        foreign_definition.id,
        str(foreign_lead.id),
        foreign_definition.organization_id,
        {},
        is_test_run=True,
    )
    app = FastAPI()
    app.include_router(router)

    async def database():
        yield db_session

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_broker] = lambda: (
        broker
    )  # Authentication boundary only.
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://synthetic.local"
        ) as client:
            runs = await client.get("/api/v1/workflows/runs")
            assert runs.status_code == 200 and runs.json() == []
            for path in [foreign_definition.id, "runs/" + foreign_run.id]:
                denied = await client.get("/api/v1/workflows/" + path)
                assert denied.status_code == 404
            denied = await client.post(
                f"/api/v1/workflows/{foreign_definition.id}/publish"
            )
            assert denied.status_code == 404
            member = await db_session.get(OrganizationMember, (org.id, broker.id))
            member.role = "read_only"
            await db_session.commit()
            denied = await client.post(
                f"/api/v1/workflows/{definition.id}/execute",
                params={"entity_id": str(lead.id)},
            )
            assert denied.status_code == 403
    finally:
        clear_ambient_tenant()


@pytest.mark.asyncio
async def test_historical_simulation_excludes_foreign_deleted_and_unknown_budget(
    db_session,
):
    org, _, lead, _ = await workflow(db_session)
    _, _, foreign, _ = await workflow(db_session)
    lead.budget_max = None
    foreign.budget_max = 100000000
    await db_session.commit()
    nodes = [
        {"id": "start", "type": "TRIGGER"},
        {
            "id": "budget",
            "type": "CONDITION",
            "conditions": [
                {"field": "lead.budget_max", "operator": ">=", "value": 1000000}
            ],
        },
        {
            "id": "paid_action",
            "type": "ACTION",
            "action_key": "communication.send_whatsapp",
        },
        {"id": "end", "type": "END"},
    ]
    edges = [
        {"source": "start", "target": "budget"},
        {"source": "budget", "target": "paid_action", "condition": "true"},
        {"source": "budget", "target": "end", "condition": "false"},
        {"source": "paid_action", "target": "end"},
    ]
    simulator = WorkflowSimulator(db_session)
    result = await simulator.simulate_historical_leads(
        nodes, edges, 50, organization_id=str(org.id)
    )
    assert result["total_leads_simulated"] == 1 and result["actions_triggered"] == {}
    assert result["total_estimated_cost_usd"] is None
    lead.deleted_at = datetime.now(UTC)
    await db_session.commit()
    empty = await simulator.simulate_historical_leads(
        nodes, edges, 50, organization_id=str(org.id)
    )
    assert empty["total_leads_simulated"] == 0 and empty["triggered_count"] == 0


@pytest.mark.asyncio
async def test_workflow_unbounded_reads_fail_closed(db_session):
    _, _, _, definition = await workflow(db_session)
    with pytest.raises(TenantIsolationError):
        await WorkflowService(db_session).get_definition(definition.id)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind,expected,tasks", [("DURATION", "COMPLETED", 1), ("EVENT_WAIT", "WAITING", 0)]
)
async def test_wait_resumes_once_and_event_wait_does_not_invent_a_customer_event(
    db_session, kind, expected, tasks
):
    from app.models.workflow_models import WorkflowWaitState

    org, _, lead, definition = await workflow(db_session, wait_type=kind)
    run = await WorkflowExecutionEngine(db_session).start_workflow(
        definition.id, str(lead.id), str(org.id), {}
    )
    assert run.status == "WAITING"
    wait = await db_session.scalar(
        select(WorkflowWaitState).where(
            WorkflowWaitState.workflow_instance_id == run.id
        )
    )
    wait.resume_deadline_utc = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.commit()
    service = WorkflowService(db_session, str(org.id))
    resumed = await service.resolve_due_waits()
    await db_session.refresh(run)
    assert run.status == expected
    assert len(resumed) == (1 if kind == "DURATION" else 0)
    assert await service.resolve_due_waits() == []
    assert await db_session.scalar(select(func.count()).select_from(Task)) == tasks
    assert (
        await db_session.scalar(select(func.count()).select_from(WorkflowWaitState))
        == 1
    )
