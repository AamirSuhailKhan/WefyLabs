"""Offline decision guards preserve unknowns and require actual human decisions."""

import pytest
from sqlalchemy import func, select
from app.models.crm_models import Task
from app.models.workflow_models import WorkflowApproval, WorkflowVersion
from app.modules.workflow.ai.ai_decision_engine import AIDecisionEngine
from app.modules.workflow.execution.workflow_engine import WorkflowExecutionEngine
from app.modules.workflow.service import WorkflowService
from tests.test_master_workflow_boundaries import workflow


@pytest.mark.parametrize(
    "score", [None, "hot", True, float("nan"), float("inf"), -1, 101]
)
def test_guard_preserves_unknowns_and_never_invents_confidence(score):
    result = AIDecisionEngine.evaluate_ai_decision(
        "book viewing", {"lead_score": score, "ai_confidence": 0.99}
    )
    assert result.confidence is None and not result.autonomous_allowed
    assert result.requires_fallback and result.decision == "INSUFFICIENT_EVIDENCE"
    assert result.to_dict()["provider_evidence_available"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("has_input", [False, True])
async def test_ai_node_uses_fallback_or_persisted_human_approval(db_session, has_input):
    org, _, lead, definition = await workflow(db_session, gate=True)
    version = await db_session.scalar(
        select(WorkflowVersion).where(
            WorkflowVersion.workflow_definition_id == definition.id
        )
    )
    version.nodes_json = [
        dict(node, type="AI_DECISION", decision_prompt="Review a viewing")
        if node["id"] == "gate"
        else node
        for node in version.nodes_json
    ]
    version.edges_json = [
        {"source": "start", "target": "gate"},
        {"source": "gate", "target": "task", "condition": "true"},
        {"source": "gate", "target": "end", "condition": "false"},
        {"source": "task", "target": "end"},
    ]
    await db_session.commit()
    run = await WorkflowExecutionEngine(db_session).start_workflow(
        definition.id,
        str(lead.id),
        str(org.id),
        {"lead_score": 85, "has_budget": True} if has_input else {},
    )
    assert run.status == ("WAITING" if has_input else "COMPLETED")
    assert await db_session.scalar(select(func.count()).select_from(Task)) == 0
    ticket = await db_session.scalar(
        select(WorkflowApproval).where(WorkflowApproval.workflow_instance_id == run.id)
    )
    if has_input:
        assert ticket is not None
        await WorkflowService(db_session, str(org.id)).decide_approval(
            ticket.id, "APPROVED", "Synthetic owner"
        )
        await db_session.refresh(run)
        assert run.status == "COMPLETED"
        assert await db_session.scalar(select(func.count()).select_from(Task)) == 1
    else:
        assert ticket is None
