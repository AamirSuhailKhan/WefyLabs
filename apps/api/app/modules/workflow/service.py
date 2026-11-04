"""
Workflow Automation & Orchestration Unified Service
===================================================
Coordinates workflow definitions, version freezing, DAG validation,
execution runs, human approvals, durable wait states, and simulation.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, update
from sqlalchemy.orm import selectinload
from app.infrastructure.tenancy.scope import (
    require_organization_id,
    TenantIsolationError,
)
from app.models.organization import Organization

from app.models.workflow_models import (
    WorkflowDefinition,
    WorkflowVersion,
    WorkflowInstance,
    WorkflowApproval,
    WorkflowWaitState,
    WorkflowTemplate,
)
from app.modules.workflow.dag.dag_validator import DAGValidator, DAGValidationResult
from app.modules.workflow.execution.workflow_engine import WorkflowExecutionEngine
from app.modules.workflow.approvals.approval_service import ApprovalService
from app.modules.workflow.waits.wait_manager import WaitManager
from app.modules.workflow.simulation.workflow_simulator import WorkflowSimulator

logger = logging.getLogger(__name__)


class WorkflowService:
    """
    Main entry point for all Workflow Automation capabilities.
    """

    def __init__(self, db: AsyncSession, organization_id: Optional[str] = None):
        self.db = db
        self.organization_id = (
            str(require_organization_id(organization_id)) if organization_id else None
        )
        self.engine = WorkflowExecutionEngine(db)
        self.approval_service = ApprovalService(db)
        self.wait_manager = WaitManager(db)
        self.simulator = WorkflowSimulator(db)

    async def _scope(self, organization_id: Optional[str] = None) -> str:
        selected = str(require_organization_id(organization_id or self.organization_id))
        if self.organization_id and selected != self.organization_id:
            raise TenantIsolationError(
                "WORKFLOW_SCOPE_MISMATCH", "Workflow organization is unavailable."
            )
        available = await self.db.scalar(
            select(Organization.id).where(
                Organization.id == uuid.UUID(selected),
                Organization.deleted_at.is_(None),
            )
        )
        if available is None:
            raise TenantIsolationError(
                "ORGANIZATION_UNAVAILABLE", "Workflow organization is unavailable."
            )
        return selected

    # ─── Definitions & Lifecycle ───────────────────────────────────────────────

    async def list_definitions(
        self, organization_id: str, status: Optional[str] = None
    ) -> List[WorkflowDefinition]:
        """Lists workflow definitions for a tenant."""
        organization_id = await self._scope(organization_id)
        stmt = select(WorkflowDefinition).where(
            WorkflowDefinition.organization_id == organization_id
        )
        if status:
            stmt = stmt.where(WorkflowDefinition.status == status)
        stmt = stmt.order_by(WorkflowDefinition.created_at.desc())
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def create_definition(
        self,
        organization_id: str,
        name: str,
        description: Optional[str],
        category: str,
        trigger_type: str,
        trigger_config: Dict[str, Any],
        nodes: List[Dict[str, Any]],
        edges: List[Dict[str, Any]],
        variables_schema: Dict[str, Any],
        created_by: Optional[str] = None,
    ) -> WorkflowDefinition:
        """Creates a new draft workflow and initializes version 1."""
        organization_id = await self._scope(organization_id)
        def_id = str(uuid.uuid4())
        definition = WorkflowDefinition(
            id=def_id,
            organization_id=organization_id,
            name=name,
            description=description,
            category=category,
            trigger_type=trigger_type,
            trigger_config_json=trigger_config,
            status="DRAFT",
            active_version_number=1,
            created_by=created_by,
        )
        self.db.add(definition)

        version = WorkflowVersion(
            id=str(uuid.uuid4()),
            workflow_definition_id=def_id,
            version_number=1,
            nodes_json=nodes
            or [
                {
                    "id": "node_trigger",
                    "type": "TRIGGER",
                    "name": f"Trigger: {trigger_type}",
                },
                {"id": "node_end", "type": "END", "name": "End"},
            ],
            edges_json=edges or [{"source": "node_trigger", "target": "node_end"}],
            variables_schema=variables_schema or {},
            published_by=created_by,
        )
        self.db.add(version)
        await self.db.commit()
        await self.db.refresh(definition)
        logger.info(
            f"[WORKFLOW_SERVICE] Created WorkflowDefinition '{name}' ({def_id})."
        )
        return definition

    async def get_definition(self, definition_id: str) -> Optional[WorkflowDefinition]:
        organization_id = await self._scope()
        stmt = select(WorkflowDefinition).where(
            WorkflowDefinition.id == definition_id,
            WorkflowDefinition.organization_id == organization_id,
        )
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def get_graph(self, definition_id: str) -> Dict[str, Any]:
        from app.modules.workflow.dto.workflow_schemas import WorkflowDefinitionResponse

        definition = await self.get_definition(definition_id)
        if definition is None:
            raise TenantIsolationError(
                "WORKFLOW_UNAVAILABLE", "Workflow is unavailable.", http_status=404
            )
        query = select(WorkflowVersion).where(
            WorkflowVersion.workflow_definition_id == definition.id
        )
        if definition.status == "PUBLISHED":
            query = query.where(
                WorkflowVersion.version_number == definition.active_version_number
            )
        version = await self.db.scalar(
            query.order_by(WorkflowVersion.version_number.desc()).limit(1)
        )
        if version is None:
            raise TenantIsolationError(
                "WORKFLOW_VERSION_UNAVAILABLE",
                "Workflow version is unavailable.",
                http_status=404,
            )
        return {
            **WorkflowDefinitionResponse.model_validate(definition).model_dump(),
            "version_number": version.version_number,
            "nodes": version.nodes_json,
            "edges": version.edges_json,
        }

    async def validate_definition(self, definition_id: str) -> DAGValidationResult:
        """Validates the latest version's DAG graph."""
        organization_id = await self._scope()
        stmt = (
            select(WorkflowVersion)
            .join(WorkflowDefinition)
            .where(
                WorkflowVersion.workflow_definition_id == definition_id,
                WorkflowDefinition.organization_id == organization_id,
            )
            .order_by(WorkflowVersion.version_number.desc())
            .limit(1)
        )
        res = await self.db.execute(stmt)
        ver = res.scalar_one_or_none()
        if not ver:
            return DAGValidationResult(False, ["No version found to validate."], [])

        return DAGValidator.validate_graph(ver.nodes_json, ver.edges_json)

    async def publish_definition(
        self, definition_id: str, published_by: Optional[str] = None
    ) -> WorkflowDefinition:
        """Validates and publishes the workflow definition."""
        organization_id = await self._scope()
        definition = await self.db.scalar(
            select(WorkflowDefinition)
            .where(
                WorkflowDefinition.id == definition_id,
                WorkflowDefinition.organization_id == organization_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if definition is None:
            raise TenantIsolationError(
                "WORKFLOW_UNAVAILABLE", "Workflow is unavailable.", http_status=404
            )
        val = await self.validate_definition(definition_id)
        if not val.is_valid:
            raise ValueError(
                f"Cannot publish invalid workflow: {', '.join(val.errors)}"
            )

        definition.status = "PUBLISHED"
        definition.published_at = datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(definition)
        logger.info(
            f"[WORKFLOW_SERVICE] Published WorkflowDefinition '{definition.name}' ({definition_id})."
        )
        return definition

    # ─── Execution ─────────────────────────────────────────────────────────────

    async def execute_workflow(
        self,
        workflow_id: str,
        entity_id: str,
        organization_id: str,
        payload: Dict[str, Any],
        is_test_run: bool = False,
    ) -> WorkflowInstance:
        """Dispatches execution of a workflow."""
        organization_id = await self._scope(organization_id)
        instance = await self.engine.start_workflow(
            workflow_definition_id=workflow_id,
            entity_id=entity_id,
            organization_id=organization_id,
            trigger_payload=payload,
            is_test_run=is_test_run,
        )
        return await self.db.scalar(
            select(WorkflowInstance)
            .where(
                WorkflowInstance.id == instance.id,
                WorkflowInstance.organization_id == organization_id,
            )
            .options(selectinload(WorkflowInstance.node_executions))
        )

    async def get_instance(self, instance_id: str) -> Optional[WorkflowInstance]:
        organization_id = await self._scope()
        stmt = (
            select(WorkflowInstance)
            .where(
                WorkflowInstance.id == instance_id,
                WorkflowInstance.organization_id == organization_id,
            )
            .options(selectinload(WorkflowInstance.node_executions))
        )
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()

    async def list_instances(
        self,
        organization_id: str,
        workflow_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[WorkflowInstance]:
        organization_id = await self._scope(organization_id)
        stmt = select(WorkflowInstance).where(
            WorkflowInstance.organization_id == organization_id
        )
        if workflow_id:
            stmt = stmt.where(WorkflowInstance.workflow_definition_id == workflow_id)
        if status:
            stmt = stmt.where(WorkflowInstance.status == status)
        stmt = (
            stmt.order_by(WorkflowInstance.started_at.desc())
            .limit(50)
            .options(selectinload(WorkflowInstance.node_executions))
        )
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    # ─── Approvals & Waits ─────────────────────────────────────────────────────

    async def decide_approval(
        self,
        approval_id: str,
        decision: str,
        decided_by: str,
        reason: Optional[str] = None,
    ) -> WorkflowApproval:
        organization_id = await self._scope()
        ticket = await self.approval_service.decide_approval(
            approval_id,
            decision,
            decided_by,
            reason,
            organization_id=organization_id,
        )
        if ticket.status == "APPROVED":
            # Resume workflow instance execution
            await self.engine.execute_instance(ticket.workflow_instance_id)
        return ticket

    async def resolve_due_waits(self) -> List[WorkflowWaitState]:
        organization_id = await self._scope() if self.organization_id else None
        resumed = await self.wait_manager.resolve_due_waits(
            organization_id=organization_id
        )
        for w in resumed:
            await self.engine.execute_instance(w.workflow_instance_id)
        return resumed

    # ─── Simulation & AI Generation ────────────────────────────────────────────

    async def simulate_workflow(
        self, definition_id: str, sample_size: int = 50
    ) -> Dict[str, Any]:
        organization_id = await self._scope()
        stmt = (
            select(WorkflowVersion)
            .join(WorkflowDefinition)
            .where(
                WorkflowVersion.workflow_definition_id == definition_id,
                WorkflowDefinition.organization_id == organization_id,
            )
            .order_by(WorkflowVersion.version_number.desc())
            .limit(1)
        )
        res = await self.db.execute(stmt)
        ver = res.scalar_one_or_none()
        if not ver:
            raise ValueError(
                f"No version found for WorkflowDefinition '{definition_id}'."
            )

        return await self.simulator.simulate_historical_leads(
            ver.nodes_json,
            ver.edges_json,
            sample_size,
            organization_id=organization_id,
        )

    @classmethod
    def generate_workflow_from_prompt(cls, prompt: str) -> Dict[str, Any]:
        """Prepare an explicit reviewed task template without claiming AI inference."""
        return {
            "name": f"Review request: {prompt[:40]}",
            "description": prompt,
            "category": "operations",
            "trigger_type": "Manual",
            "generation_method": "RULE_TEMPLATE",
            "requires_review": True,
            "nodes": [
                {"id": "start", "type": "TRIGGER", "name": "Manual start"},
                {
                    "id": "review",
                    "type": "APPROVAL",
                    "name": "Review request",
                    "description": prompt,
                },
                {
                    "id": "task",
                    "type": "ACTION",
                    "name": "Create review task",
                    "action_key": "crm.create_task",
                    "parameters": {
                        "title": "Review workflow request",
                        "description": prompt,
                    },
                },
                {"id": "end", "type": "END", "name": "Complete"},
            ],
            "edges": [
                {"source": "start", "target": "review"},
                {"source": "review", "target": "task"},
                {"source": "task", "target": "end"},
            ],
        }
