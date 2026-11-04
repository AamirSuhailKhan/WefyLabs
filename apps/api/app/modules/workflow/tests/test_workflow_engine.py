"""
Comprehensive Test Suite for Workflow Automation & Revenue Operations Engine
=============================================================================
Tests:
1. Sandboxed AST Expression Evaluator (no eval)
2. DAG Graph Validation & Cycle Detection
3. Action Registry execution & domain service dispatch
4. Structured AI Decision Engine & Confidence Tiers
5. Durable Wait State pausing and timer resumption
6. Human-in-the-Loop Approval Ticket creation & resolution
7. Full DAG Workflow Execution (Trigger -> Condition -> Action -> End)
8. Dry Run Mode & Historical What-If Simulation
9. Prompt-to-Workflow Compilation
"""

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.models import Base
from app.models.crm_models import Task
import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from app.models.lead import Lead
from app.models.workflow_models import (
    WorkflowDefinition,
    WorkflowVersion,
    WorkflowInstance,
    WorkflowNodeExecution,
    WorkflowApproval,
    WorkflowWaitState,
)
from app.modules.workflow.expressions.expression_evaluator import ExpressionEvaluator
from app.modules.workflow.dag.dag_validator import DAGValidator
from app.modules.workflow.actions.action_registry import ActionRegistry
from app.modules.workflow.ai.ai_decision_engine import AIDecisionEngine
from app.modules.workflow.waits.wait_manager import WaitManager
from app.modules.workflow.approvals.approval_service import ApprovalService
from app.modules.workflow.execution.workflow_engine import WorkflowExecutionEngine
from app.modules.workflow.simulation.workflow_simulator import WorkflowSimulator
from app.modules.workflow.service import WorkflowService


@pytest.fixture
def mock_db():
    db = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    return db


@pytest_asyncio.fixture
async def workflow_data():
    from tests.test_master_commitment_integrity import fixture as seed

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as db:
            org, broker, lead, _ = await seed(db)
            yield db, org, broker, lead
    finally:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await engine.dispose()


class TestExpressionEvaluator:
    """Test deterministic sandboxed expression evaluation."""

    def test_simple_comparisons(self):
        ctx = {"lead": {"score": 85.0, "stage": "qualified", "budget": 3000000}}

        assert (
            ExpressionEvaluator.evaluate_simple_condition("lead.score", ">=", 80.0, ctx)
            is True
        )
        assert (
            ExpressionEvaluator.evaluate_simple_condition("lead.score", "<", 50.0, ctx)
            is False
        )
        assert (
            ExpressionEvaluator.evaluate_simple_condition(
                "lead.stage", "==", "qualified", ctx
            )
            is True
        )
        assert (
            ExpressionEvaluator.evaluate_simple_condition(
                "lead.stage", "in", ["qualified", "viewing"], ctx
            )
            is True
        )
        assert (
            ExpressionEvaluator.evaluate_simple_condition(
                "lead.budget", "between", [2000000, 4000000], ctx
            )
            is True
        )

    def test_composite_conditions_and_or(self):
        ctx = {"lead": {"score": 75.0, "has_budget": True, "country": "UAE"}}

        conds_and = [
            {"field": "lead.score", "operator": ">=", "value": 70},
            {"field": "lead.has_budget", "operator": "==", "value": True},
        ]
        assert (
            ExpressionEvaluator.evaluate_composite_conditions(conds_and, "AND", ctx)
            is True
        )

        conds_or = [
            {"field": "lead.score", "operator": ">=", "value": 90},
            {"field": "lead.country", "operator": "==", "value": "UAE"},
        ]
        assert (
            ExpressionEvaluator.evaluate_composite_conditions(conds_or, "OR", ctx)
            is True
        )


class TestDAGValidator:
    """Test DAG topology and cycle detection."""

    def test_valid_dag(self):
        nodes = [
            {"id": "n1", "type": "TRIGGER", "name": "Start"},
            {"id": "n2", "type": "ACTION", "name": "Enrich"},
            {"id": "n3", "type": "END", "name": "Finish"},
        ]
        edges = [{"source": "n1", "target": "n2"}, {"source": "n2", "target": "n3"}]
        res = DAGValidator.validate_graph(nodes, edges)
        assert res.is_valid is True
        assert len(res.errors) == 0

    def test_cyclic_dag_detection(self):
        nodes = [
            {"id": "n1", "type": "TRIGGER", "name": "Start"},
            {"id": "n2", "type": "ACTION", "name": "Step A"},
            {"id": "n3", "type": "ACTION", "name": "Step B"},
        ]
        # Loop: n2 -> n3 -> n2
        edges = [
            {"source": "n1", "target": "n2"},
            {"source": "n2", "target": "n3"},
            {"source": "n3", "target": "n2"},
        ]
        res = DAGValidator.validate_graph(nodes, edges)
        assert res.is_valid is False
        assert any("Cyclic dependency" in err for err in res.errors)


class TestActionRegistry:
    """Test action execution and dry run simulation."""

    @pytest.mark.asyncio
    async def test_dry_run_action(self, mock_db):
        registry = ActionRegistry(mock_db)
        res = await registry.execute_action(
            action_key="communication.send_whatsapp",
            parameters={"phone": "+971501234567"},
            context={},
            organization_id="org_test",
            is_dry_run=True,
        )
        assert res.status == "SUCCESS"
        assert res.result_data["dry_run"] is True

    @pytest.mark.asyncio
    async def test_crm_task_action(self, workflow_data):
        db, org, broker, lead = workflow_data
        registry = ActionRegistry(db)
        res = await registry.execute_action(
            action_key="crm.create_task",
            parameters={"title": "VIP Buyer Follow-up"},
            context={"lead_id": str(lead.id), "broker_id": str(broker.id)},
            organization_id=str(org.id),
        )
        assert res.status == "SUCCESS"
        assert "task_id" in res.result_data
        await db.commit()
        db.expunge_all()
        saved = await db.get(Task, res.result_data["task_id"])
        assert saved.lead_id == lead.id and saved.broker_id == broker.id
        assert saved.organization_id == str(org.id)


class TestAIDecisionEngine:
    """Test AI decision node evaluation and confidence gates."""

    def test_supplied_score_requires_review_without_fabricated_confidence(self):
        ctx = {"lead_score": 85.0, "has_budget": True}
        res = AIDecisionEngine.evaluate_ai_decision(
            "Determine if lead should book viewing", ctx
        )
        assert res.decision == "REVIEW_VIEWING"
        assert res.confidence is None
        assert res.autonomous_allowed is False
        assert res.requires_approval is True
        assert res.to_dict()["evaluation_method"] == "DETERMINISTIC_REVIEW_GUARD"
        assert "VERIFIED_BUDGET" not in res.reason_codes

    def test_medium_confidence_requires_approval(self):
        ctx = {"lead_score": 60.0, "has_budget": True}
        res = AIDecisionEngine.evaluate_ai_decision(
            "Determine if lead should book viewing", ctx
        )
        assert res.requires_approval is True
        assert res.autonomous_allowed is False


class TestWaitManager:
    """Test durable wait states and timer resumes."""

    @pytest.mark.asyncio
    async def test_create_and_resolve_wait(self, workflow_data):
        from tests.test_master_workflow_boundaries import workflow

        db, _, _, _ = workflow_data
        org, _, lead, definition = await workflow(db, wait_type="DURATION")
        engine = WorkflowExecutionEngine(db)
        instance = await engine.start_workflow(
            definition.id, str(lead.id), str(org.id), {}
        )
        wait = await db.scalar(
            select(WorkflowWaitState).where(
                WorkflowWaitState.workflow_instance_id == instance.id
            )
        )
        assert wait.is_resumed is False and instance.status == "WAITING"
        wait.resume_deadline_utc = datetime.now(timezone.utc) - timedelta(minutes=5)
        await db.commit()
        resumed = await WaitManager(db).resolve_due_waits()
        assert len(resumed) == 1 and resumed[0].is_resumed is True
        await engine.execute_instance(instance.id)
        await db.refresh(instance)
        assert instance.status == "COMPLETED"


class TestApprovalService:
    """Test human approval gates and decisions."""

    @pytest.mark.asyncio
    async def test_create_and_decide_approval(self, workflow_data):
        from tests.test_master_workflow_boundaries import workflow

        db, _, _, _ = workflow_data
        org, _, lead, definition = await workflow(db, gate=True)
        instance = await WorkflowExecutionEngine(db).start_workflow(
            definition.id, str(lead.id), str(org.id), {}
        )
        ticket = await db.scalar(
            select(WorkflowApproval).where(
                WorkflowApproval.workflow_instance_id == instance.id
            )
        )
        service = ApprovalService(db)
        replay = await service.create_approval_ticket(
            instance.id,
            "gate",
            str(org.id),
            "Synthetic existing gate",
            "Synthetic review",
            {},
        )
        assert replay.id == ticket.id
        decided = await service.decide_approval(
            ticket.id,
            "APPROVED",
            "Synthetic director",
            "Approved review",
            organization_id=str(org.id),
        )
        assert (
            decided.status == "APPROVED" and decided.decision_by == "Synthetic director"
        )
        await db.refresh(instance)
        assert instance.status == "RUNNING"


class TestWorkflowExecutionEngine:
    """Test end-to-end DAG execution runs."""

    @pytest.mark.asyncio
    async def test_full_dag_execution(self, workflow_data):
        db, org, broker, lead = workflow_data
        engine = WorkflowExecutionEngine(db)
        wf_id = str(uuid.uuid4())

        nodes = [
            {"id": "n_trig", "type": "TRIGGER", "name": "Lead Created"},
            {
                "id": "n_cond",
                "type": "CONDITION",
                "name": "Score >= 70",
                "conditions": [{"field": "lead_score", "operator": ">=", "value": 70}],
            },
            {
                "id": "n_act",
                "type": "ACTION",
                "name": "Create Task",
                "action_key": "crm.create_task",
            },
            {"id": "n_end", "type": "END", "name": "Finish"},
        ]
        edges = [
            {"source": "n_trig", "target": "n_cond"},
            {"source": "n_cond", "target": "n_act", "condition": "true"},
            {"source": "n_cond", "target": "n_end", "condition": "false"},
            {"source": "n_act", "target": "n_end"},
        ]

        version = WorkflowVersion(
            id=str(uuid.uuid4()),
            workflow_definition_id=wf_id,
            version_number=1,
            nodes_json=nodes,
            edges_json=edges,
            variables_schema={},
        )

        definition = WorkflowDefinition(
            id=wf_id,
            organization_id=str(org.id),
            name="Synthetic persisted task workflow",
            trigger_type="LeadCreated",
            status="PUBLISHED",
            is_active=True,
        )
        db.add(definition)
        await db.flush()
        db.add(version)
        await db.commit()

        instance = await engine.start_workflow(
            workflow_definition_id=wf_id,
            entity_id=str(lead.id),
            organization_id=str(org.id),
            trigger_payload={
                "lead_score": 85.0,
                "lead_id": str(lead.id),
                "broker_id": str(broker.id),
            },
        )

        assert instance.status == "COMPLETED"
        assert instance.completed_at is not None
        db.expunge_all()
        saved = await db.get(WorkflowInstance, instance.id)
        assert saved.status == "COMPLETED" and saved.completed_at is not None
        tasks = list(
            (
                await db.scalars(
                    select(Task).where(Task.organization_id == str(org.id))
                )
            ).all()
        )
        assert len(tasks) == 1 and tasks[0].lead_id == lead.id
        assert tasks[0].broker_id == broker.id and tasks[0].source == "WORKFLOW"


class TestPromptToWorkflowCompilation:
    """Test natural language compilation into draft DAG."""

    def test_generate_workflow_from_prompt(self):
        prompt = "When a new lead arrives, check intent, recommend properties, and send WhatsApp"
        res = WorkflowService.generate_workflow_from_prompt(prompt)
        assert "nodes" in res
        assert "edges" in res
        assert len(res["nodes"]) >= 4
        assert res["generation_method"] == "RULE_TEMPLATE"
        assert res["requires_review"] is True
        # Validate generated DAG
        val = DAGValidator.validate_graph(res["nodes"], res["edges"])
        assert val.is_valid is True


class TestWorkflowSimulation:
    """Test historical What-If workflow simulation."""

    @pytest.mark.asyncio
    async def test_simulate_historical_leads(self, workflow_data):
        db, org, broker, _ = workflow_data
        db.add(
            Lead(
                broker_id=broker.id,
                organization_id=org.id,
                phone="+971501234594",
                score="warm",
            )
        )
        await db.commit()
        simulator = WorkflowSimulator(db)
        nodes = [
            {"id": "n1", "type": "TRIGGER", "name": "Start"},
            {
                "id": "n2",
                "type": "ACTION",
                "name": "Send WhatsApp",
                "action_key": "communication.send_whatsapp",
            },
            {"id": "n3", "type": "END", "name": "Finish"},
        ]
        edges = [{"source": "n1", "target": "n2"}, {"source": "n2", "target": "n3"}]
        res = await simulator.simulate_historical_leads(
            nodes, edges, sample_size=2, organization_id=str(org.id)
        )
        assert res["simulation_status"] == "COMPLETED"
        assert res["total_leads_simulated"] == 2
        assert res["actions_triggered"]["communication.send_whatsapp"] == 2
        assert res["total_estimated_cost_usd"] is None
        assert res["cost_estimate_status"] == "UNAVAILABLE"


class TestApprovalRejection:
    """Test approval rejection stopping downstream actions."""

    @pytest.mark.asyncio
    async def test_rejection_resolves_ticket(self, workflow_data):
        from tests.test_master_workflow_boundaries import workflow

        db, _, _, _ = workflow_data
        org, _, lead, definition = await workflow(db, gate=True)
        instance = await WorkflowExecutionEngine(db).start_workflow(
            definition.id, str(lead.id), str(org.id), {}
        )
        ticket = await db.scalar(
            select(WorkflowApproval).where(
                WorkflowApproval.workflow_instance_id == instance.id
            )
        )
        decided = await ApprovalService(db).decide_approval(
            ticket.id,
            "REJECTED",
            "Synthetic admin",
            "Exceeds policy",
            organization_id=str(org.id),
        )
        assert decided.status == "REJECTED" and "policy" in decided.decision_reason
        await db.refresh(instance)
        assert instance.status == "CANCELLED" and instance.completed_at is not None
