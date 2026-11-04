"""
Durable DAG Workflow Execution Engine
=====================================
Executes node graphs step-by-step, persisting state transitions and execution logs
after every node to guarantee crash-resilient, durable, and idempotent automations.
"""

import time
import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, update
from app.infrastructure.tenancy.scope import require_organization_id
from app.models.organization import Organization, OrganizationMember
from app.models.broker import Broker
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
from app.modules.workflow.actions.action_registry import ActionRegistry
from app.modules.workflow.ai.ai_decision_engine import AIDecisionEngine
from app.modules.workflow.waits.wait_manager import WaitManager
from app.modules.workflow.approvals.approval_service import ApprovalService

logger = logging.getLogger(__name__)


class WorkflowExecutionEngine:
    """
    Durable DAG graph execution orchestrator.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.action_registry = ActionRegistry(db)
        self.wait_manager = WaitManager(db)
        self.approval_service = ApprovalService(db)

    async def start_workflow(
        self,
        workflow_definition_id: str,
        entity_id: str,
        organization_id: str,
        trigger_payload: Dict[str, Any],
        is_test_run: bool = False,
    ) -> WorkflowInstance:
        """
        Instantiates and begins execution of a published workflow.
        """
        org_uuid = require_organization_id(organization_id)
        organization_id = str(org_uuid)
        definition = await self.db.scalar(
            select(WorkflowDefinition)
            .join(
                Organization,
                Organization.id == org_uuid,
            )
            .where(
                WorkflowDefinition.id == workflow_definition_id,
                WorkflowDefinition.organization_id == organization_id,
                Organization.deleted_at.is_(None),
            )
        )
        if definition is None or (
            not is_test_run
            and (definition.status != "PUBLISHED" or not definition.is_active)
        ):
            raise ValueError("Published workflow is unavailable in this organization.")
        try:
            lead_uuid = uuid.UUID(str(entity_id))
        except (TypeError, ValueError) as error:
            raise ValueError("Workflow requires a valid lead entity.") from error
        members = select(OrganizationMember.broker_id).where(
            OrganizationMember.organization_id == org_uuid
        )
        lead = await self.db.scalar(
            select(Lead)
            .join(Broker, Broker.id == Lead.broker_id)
            .where(
                Lead.id == lead_uuid,
                Lead.deleted_at.is_(None),
                Lead.broker_id.in_(members),
                or_(Lead.organization_id == org_uuid, Lead.organization_id.is_(None)),
                or_(
                    Broker.onboarding_status.is_(None),
                    Broker.onboarding_status != "SUSPENDED",
                ),
            )
        )
        if lead is None:
            raise ValueError("Workflow lead is unavailable in this organization.")
        # 1. Fetch active version
        stmt = (
            select(WorkflowVersion)
            .where(WorkflowVersion.workflow_definition_id == workflow_definition_id)
            .order_by(WorkflowVersion.version_number.desc())
            .limit(1)
        )
        if not is_test_run:
            stmt = stmt.where(
                WorkflowVersion.version_number == definition.active_version_number
            )
        res = await self.db.execute(stmt)
        version = res.scalar_one_or_none()
        if not version:
            raise ValueError(
                f"No published version found for WorkflowDefinition '{workflow_definition_id}'."
            )
        from app.modules.workflow.dag.dag_validator import DAGValidator

        validation = DAGValidator.validate_graph(version.nodes_json, version.edges_json)
        if not validation.is_valid:
            raise ValueError("Workflow graph is invalid.")
        trigger_payload = {
            key: value
            for key, value in trigger_payload.items()
            if not key.startswith("workflow_")
        }
        trigger_payload.update(
            {
                "lead_id": str(lead.id),
                "broker_id": str(lead.broker_id),
                "organization_id": organization_id,
                "lead": {"id": str(lead.id), "phone": lead.phone, "name": lead.name},
            }
        )

        # 2. Create Instance
        now = datetime.now(timezone.utc)
        instance = WorkflowInstance(
            id=str(uuid.uuid4()),
            workflow_definition_id=workflow_definition_id,
            workflow_version_id=version.id,
            organization_id=organization_id,
            entity_id=entity_id,
            status="RUNNING",
            context_data=dict(trigger_payload),
            trigger_payload=dict(trigger_payload),
            is_test_run=is_test_run,
            started_at=now,
        )
        self.db.add(instance)
        await self.db.commit()
        await self.db.refresh(instance)

        # 3. Execute DAG
        await self.execute_instance(instance.id)
        return instance

    async def execute_instance(self, instance_id: str) -> WorkflowInstance:
        """
        Advances the workflow DAG from its current state until a terminal node,
        wait pause, or approval gate is reached.
        """
        stmt = select(WorkflowInstance).where(WorkflowInstance.id == instance_id)
        res = await self.db.execute(stmt)
        instance = res.scalar_one_or_none()
        if not instance or instance.status not in ("PENDING", "RUNNING"):
            return instance

        stmt_v = select(WorkflowVersion).where(
            WorkflowVersion.id == instance.workflow_version_id
        )
        res_v = await self.db.execute(stmt_v)
        version = res_v.scalar_one_or_none()
        definition = await self.db.scalar(
            select(WorkflowDefinition).where(
                WorkflowDefinition.id == instance.workflow_definition_id,
                WorkflowDefinition.organization_id == instance.organization_id,
            )
        )
        if (
            not version
            or not definition
            or version.workflow_definition_id != definition.id
        ):
            instance.status = "FAILED"
            instance.error_message = "Workflow version artifact missing."
            await self.db.commit()
            return instance

        nodes_map = {n["id"]: n for n in version.nodes_json}
        edges_map: Dict[str, List[Dict[str, Any]]] = {}
        for e in version.edges_json:
            src = e.get("source")
            if src not in edges_map:
                edges_map[src] = []
            edges_map[src].append(e)

        # Determine starting node
        if instance.current_node_id:
            current_id = instance.current_node_id
        else:
            trigger_nodes = [
                n["id"]
                for n in version.nodes_json
                if n.get("type", "").upper() == "TRIGGER"
            ]
            current_id = (
                trigger_nodes[0] if trigger_nodes else list(nodes_map.keys())[0]
            )

        # Execution Loop
        while current_id and instance.status == "RUNNING":
            curr_node = nodes_map.get(current_id)
            if not curr_node:
                instance.status = "FAILED"
                instance.error_message = "Workflow node is unavailable."
                break

            node_type = (curr_node.get("type") or "").upper()
            node_name = curr_node.get("name") or curr_node.get("id")
            start_t = time.perf_counter()
            node_status = "COMPLETED"
            output_data: Dict[str, Any] = {}
            error_msg: Optional[str] = None
            next_node_id: Optional[str] = None
            pause_here = False

            try:
                # ─── Node Handler Logic ───────────────────────────────────────
                if node_type == "TRIGGER":
                    output_data = {"trigger_executed": True}
                    next_node_id = self._get_next_default_node(current_id, edges_map)

                elif node_type == "CONDITION":
                    conds = curr_node.get("conditions", [])
                    logic_op = curr_node.get("logical_operator", "AND")
                    is_true = ExpressionEvaluator.evaluate_composite_conditions(
                        conds, logic_op, instance.context_data
                    )
                    output_data = {"condition_result": is_true}
                    next_node_id = self._get_branch_target(
                        current_id, is_true, edges_map
                    )

                elif node_type == "ACTION":
                    action_key = curr_node.get("action_key", "crm.create_task")
                    params = curr_node.get("parameters", {})
                    # Merge context parameters
                    action_res = await self.action_registry.execute_action(
                        action_key=action_key,
                        parameters=params,
                        context={
                            **instance.context_data,
                            "workflow_instance_id": instance.id,
                            "workflow_node_id": current_id,
                            "workflow_id": instance.workflow_definition_id,
                        },
                        organization_id=instance.organization_id,
                        is_dry_run=instance.is_test_run,
                    )
                    if action_res.status == "SUCCESS":
                        output_data = action_res.result_data
                        instance.context_data = {**instance.context_data, **output_data}
                        next_node_id = self._get_next_default_node(
                            current_id, edges_map
                        )
                    else:
                        node_status = "FAILED"
                        error_msg = action_res.error_message
                        instance.status = "FAILED"
                        instance.error_message = error_msg

                elif node_type == "AI_DECISION":
                    approval = await self.db.scalar(
                        select(WorkflowApproval.id)
                        .where(
                            WorkflowApproval.workflow_instance_id == instance.id,
                            WorkflowApproval.organization_id
                            == instance.organization_id,
                            WorkflowApproval.node_id == current_id,
                            WorkflowApproval.status == "APPROVED",
                        )
                        .limit(1)
                    )
                    if approval:
                        next_node_id = self._get_branch_target(
                            current_id, True, edges_map
                        )
                        output_data = {
                            "approval_id": approval,
                            "approval_decision": "APPROVED",
                        }
                        node_type = "APPROVED_AI_DECISION"
                    else:
                        (
                            next_node_id,
                            output_data,
                            pause_here,
                        ) = await self._evaluate_ai_node(
                            instance,
                            curr_node,
                            current_id,
                            edges_map,
                        )

                elif node_type == "WAIT":
                    resumed = await self.db.scalar(
                        select(WorkflowWaitState.id)
                        .where(
                            WorkflowWaitState.workflow_instance_id == instance.id,
                            WorkflowWaitState.node_id == current_id,
                            WorkflowWaitState.is_resumed.is_(True),
                        )
                        .limit(1)
                    )
                    if resumed:
                        next_node_id = self._get_next_default_node(
                            current_id, edges_map
                        )
                        output_data = {"resumed_wait_id": resumed}
                    else:
                        mins = curr_node.get("duration_minutes", 60)
                        evt = curr_node.get("expected_event")
                        await self.wait_manager.create_wait_state(
                            instance_id=instance.id,
                            node_id=current_id,
                            wait_type="DURATION" if not evt else "EVENT_WAIT",
                            duration_minutes=mins,
                            expected_event=evt,
                        )
                        instance.status = "WAITING"
                        output_data = {
                            "wait_duration_minutes": mins,
                            "expected_event": evt,
                        }
                        pause_here = True

                elif node_type == "APPROVAL":
                    approved = await self.db.scalar(
                        select(WorkflowApproval.id)
                        .where(
                            WorkflowApproval.workflow_instance_id == instance.id,
                            WorkflowApproval.organization_id
                            == instance.organization_id,
                            WorkflowApproval.node_id == current_id,
                            WorkflowApproval.status == "APPROVED",
                        )
                        .limit(1)
                    )
                    if approved:
                        next_node_id = self._get_next_default_node(
                            current_id, edges_map
                        )
                        output_data = {
                            "approval_id": approved,
                            "approval_decision": "APPROVED",
                        }
                    else:
                        ticket = await self.approval_service.create_approval_ticket(
                            instance_id=instance.id,
                            node_id=current_id,
                            organization_id=instance.organization_id,
                            title=curr_node.get("title", "Manager Action Approval"),
                            description=curr_node.get(
                                "description", "Requires human review"
                            ),
                            context_summary=instance.context_data,
                        )
                        instance.status = "WAITING"
                        output_data = {"approval_id": ticket.id}
                        pause_here = True

                elif node_type == "END":
                    instance.status = "COMPLETED"
                    instance.completed_at = datetime.now(timezone.utc)
                    output_data = {"workflow_finished": True}
                else:
                    raise ValueError("Unsupported workflow node type.")

            except Exception as ex:
                logger.error(
                    f"[WORKFLOW_ENGINE] Error at node {current_id}: {ex}", exc_info=True
                )
                node_status = "FAILED"
                error_msg = str(ex)
                instance.status = "FAILED"
                instance.error_message = error_msg

            if pause_here:
                node_status = "WAITING"
            duration_ms = (time.perf_counter() - start_t) * 1000.0
            self.db.add(
                WorkflowNodeExecution(
                    id=str(uuid.uuid4()),
                    workflow_instance_id=instance.id,
                    node_id=current_id,
                    node_type=node_type,
                    node_name=node_name,
                    status=node_status,
                    input_snapshot={},
                    output_snapshot=output_data,
                    error_details=error_msg,
                    duration_ms=round(duration_ms, 2),
                )
            )
            instance.current_node_id = current_id if pause_here else next_node_id
            await self.db.commit()
            if pause_here:
                break
            current_id = next_node_id

        if not current_id and instance.status == "RUNNING":
            instance.status = "COMPLETED"
            instance.completed_at = datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(instance)
        return instance

    async def _evaluate_ai_node(self, instance, curr_node, current_id, edges_map):
        prompt = curr_node.get("decision_prompt", "Evaluate lead qualification")
        ai_res = AIDecisionEngine.evaluate_ai_decision(prompt, instance.context_data)
        output_data = ai_res.to_dict()
        instance.context_data = {
            **instance.context_data,
            "ai_decision": ai_res.decision,
        }
        if ai_res.requires_approval:
            await self.approval_service.create_approval_ticket(
                instance_id=instance.id,
                node_id=current_id,
                organization_id=instance.organization_id,
                title=f"AI Decision Review: {ai_res.decision}",
                description=ai_res.explanation,
                context_summary=instance.context_data,
            )
            instance.status = "WAITING"
            return None, output_data, True
        return (
            self._get_branch_target(current_id, ai_res.autonomous_allowed, edges_map),
            output_data,
            False,
        )

    def _get_next_default_node(
        self, node_id: str, edges_map: Dict[str, List[Dict[str, Any]]]
    ) -> Optional[str]:
        edges = edges_map.get(node_id, [])
        return edges[0].get("target") if edges else None

    def _get_branch_target(
        self,
        node_id: str,
        condition_met: bool,
        edges_map: Dict[str, List[Dict[str, Any]]],
    ) -> Optional[str]:
        edges = edges_map.get(node_id, [])
        target_label = "true" if condition_met else "false"
        for e in edges:
            lbl = str(e.get("label") or e.get("condition") or "").lower()
            if lbl == target_label:
                return e.get("target")
        unlabelled = [
            edge
            for edge in edges
            if not edge.get("label") and not edge.get("condition")
        ]
        return unlabelled[0].get("target") if unlabelled else None
