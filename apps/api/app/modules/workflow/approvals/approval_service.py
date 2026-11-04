"""
Human-in-the-Loop Approval & Escalation Service
===============================================
Creates, manages, and resolves human approval gates during workflow execution.
Handles decision timeouts and automated manager escalations.
"""

import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, update

from app.models.workflow_models import WorkflowApproval, WorkflowInstance
from app.infrastructure.tenancy.scope import (
    require_organization_id,
    TenantIsolationError,
)

logger = logging.getLogger(__name__)


class ApprovalService:
    """
    Manages human approval nodes, decisions, and escalation paths.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_approval_ticket(
        self,
        instance_id: str,
        node_id: str,
        organization_id: str,
        title: str,
        description: str,
        context_summary: Dict[str, Any],
        assigned_role: str = "manager",
        deadline_hours: int = 24,
    ) -> WorkflowApproval:
        """
        Creates a pending approval ticket and places the WorkflowInstance into WAITING status.
        """
        organization_id = str(require_organization_id(organization_id))
        instance = await self.db.scalar(
            select(WorkflowInstance)
            .where(
                WorkflowInstance.id == instance_id,
                WorkflowInstance.organization_id == organization_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if instance is None or instance.status not in {"RUNNING", "WAITING"}:
            raise ValueError("Workflow instance is unavailable for approval.")
        existing = await self.db.scalar(
            select(WorkflowApproval).where(
                WorkflowApproval.workflow_instance_id == instance_id,
                WorkflowApproval.organization_id == organization_id,
                WorkflowApproval.node_id == node_id,
                WorkflowApproval.status == "PENDING",
            )
        )
        if existing is not None:
            return existing
        deadline = datetime.now(timezone.utc) + timedelta(hours=deadline_hours)
        ticket = WorkflowApproval(
            id=str(uuid.uuid4()),
            workflow_instance_id=instance_id,
            node_id=node_id,
            organization_id=organization_id,
            title=title,
            description=description,
            context_summary=context_summary,
            status="PENDING",
            assigned_role=assigned_role,
            deadline_utc=deadline,
        )
        self.db.add(ticket)

        instance.status = "WAITING"
        instance.current_node_id = node_id
        await self.db.commit()
        await self.db.refresh(ticket)
        logger.info(
            f"[APPROVAL] Created Approval Ticket {ticket.id} for Instance {instance_id} at Node {node_id}."
        )
        return ticket

    async def decide_approval(
        self,
        approval_id: str,
        decision: str,  # APPROVED | REJECTED
        decided_by: str,
        reason: Optional[str] = None,
        *,
        organization_id: str,
    ) -> WorkflowApproval:
        """
        Records the human decision and transitions the instance back to RUNNING.
        """
        organization_id = str(require_organization_id(organization_id))
        decision = decision.strip().upper()
        if decision not in {"APPROVED", "REJECTED"}:
            raise ValueError("Approval decision must be APPROVED or REJECTED.")
        stmt = select(WorkflowApproval).where(
            WorkflowApproval.id == approval_id,
            WorkflowApproval.organization_id == organization_id,
        )
        res = await self.db.execute(stmt)
        ticket = res.scalar_one_or_none()
        if not ticket:
            raise TenantIsolationError(
                "WORKFLOW_APPROVAL_UNAVAILABLE",
                "Workflow approval is unavailable.",
                http_status=404,
            )
        instance = await self.db.scalar(
            select(WorkflowInstance)
            .where(
                WorkflowInstance.id == ticket.workflow_instance_id,
                WorkflowInstance.organization_id == organization_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if instance is None:
            raise ValueError("Workflow approval parent is unavailable.")
        ticket = await self.db.scalar(
            select(WorkflowApproval)
            .where(
                WorkflowApproval.id == approval_id,
                WorkflowApproval.organization_id == organization_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if ticket is None:
            raise TenantIsolationError(
                "WORKFLOW_APPROVAL_UNAVAILABLE",
                "Workflow approval is unavailable.",
                http_status=404,
            )
        if ticket.status != "PENDING":
            if ticket.status == decision:
                return ticket
            raise ValueError("Approval already has a different decision.")
        deadline = ticket.deadline_utc
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        if deadline <= datetime.now(timezone.utc):
            raise ValueError("Approval deadline has elapsed.")
        if instance.status != "WAITING" or instance.current_node_id != ticket.node_id:
            raise ValueError("Workflow is no longer waiting for this approval.")

        ticket.status = decision
        ticket.decision_by = decided_by
        ticket.decision_reason = reason or f"Decided as {decision} by {decided_by}"
        ticket.decision_at = datetime.now(timezone.utc)

        approvals = dict((instance.context_data or {}).get("workflow_approvals") or {})
        approvals[ticket.node_id] = {"ticket_id": ticket.id, "decision": decision}
        instance.context_data = {
            **(instance.context_data or {}),
            "workflow_approvals": approvals,
        }
        instance.status = "RUNNING" if decision == "APPROVED" else "CANCELLED"
        if decision == "REJECTED":
            instance.completed_at = datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(ticket)
        logger.info(
            f"[APPROVAL] Approval Ticket {approval_id} resolved as {decision} by {decided_by}."
        )
        return ticket
