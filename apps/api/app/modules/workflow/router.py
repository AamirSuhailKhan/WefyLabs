"""
Workflow Automation & Autonomous Revenue Operations Engine REST API Router
===========================================================================
Endpoints for:
- Workflow Definitions, Node Graphs & Version Freezing
- Graph Topology Validation (Cycle / Orphan Detection)
- Durable Execution Runs & Historical Tracing
- Human-in-the-Loop Approval Decision Gates
- Dry Run & Historical What-If Simulation
- Natural Language Prompt-to-Workflow Compilation
"""

import logging
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_broker, get_current_tenant, TenantContext
from app.models.broker import Broker
from app.modules.workflow.service import WorkflowService
from app.modules.workflow.dto.workflow_schemas import (
    CreateWorkflowDefinitionRequest,
    UpdateWorkflowDefinitionRequest,
    WorkflowDefinitionResponse,
    WorkflowGraphResponse,
    WorkflowInstanceResponse,
    WorkflowApprovalResponse,
    DecideApprovalRequest,
    ValidateWorkflowResponse,
    AIGenerateWorkflowRequest,
)

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/api/v1/workflows", tags=["Workflow Automation & Revenue Operations"]
)

# ─── Workflow Definitions ──────────────────────────────────────────────────────


async def workflow_tenant(
    tenant: TenantContext = Depends(get_current_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
) -> TenantContext:
    """Workflow administration uses current stored membership permissions."""
    import uuid
    from sqlalchemy import select
    from app.models.organization import Organization
    from app.services.rbac_service import RBACPermissionEvaluator

    permissions = await RBACPermissionEvaluator.get_user_permissions(
        db,
        current_broker.id,
        uuid.UUID(tenant.organization_id),
    )
    organization = await db.scalar(
        select(Organization.id).where(
            Organization.id == uuid.UUID(tenant.organization_id),
            Organization.deleted_at.is_(None),
        )
    )
    if (
        organization is None
        or current_broker.onboarding_status == "SUSPENDED"
        or not RBACPermissionEvaluator.matches_permission(
            permissions, "workflow.manage"
        )
    ):
        raise HTTPException(
            status_code=403,
            detail="Workflow access is unavailable for this organization and role.",
        )
    return tenant


@router.get(
    "",
    response_model=List[WorkflowDefinitionResponse],
    summary="List Workflow Definitions",
)
async def list_workflows(
    status: Optional[str] = Query(None),
    tenant: TenantContext = Depends(workflow_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
):
    """Lists all workflow definitions for the current organization."""
    service = WorkflowService(db, organization_id=tenant.organization_id)
    org_id = tenant.organization_id
    return await service.list_definitions(org_id, status)


@router.post(
    "",
    response_model=WorkflowDefinitionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Draft Workflow Definition",
)
async def create_workflow(
    req: CreateWorkflowDefinitionRequest,
    tenant: TenantContext = Depends(workflow_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
):
    """Creates a new draft workflow with an initial DAG node graph."""
    service = WorkflowService(db, organization_id=tenant.organization_id)
    org_id = tenant.organization_id
    creator = str(current_broker.email or current_broker.name or "admin")
    return await service.create_definition(
        organization_id=org_id,
        name=req.name,
        description=req.description,
        category=req.category,
        trigger_type=req.trigger_type,
        trigger_config=req.trigger_config,
        nodes=req.nodes,
        edges=req.edges,
        variables_schema=req.variables_schema,
        created_by=creator,
    )


@router.post(
    "/{workflow_id}/validate",
    response_model=ValidateWorkflowResponse,
    summary="Validate DAG Graph Topology",
)
async def validate_workflow(
    workflow_id: str,
    tenant: TenantContext = Depends(workflow_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
):
    """Checks graph for cycles, orphan nodes, and schema errors."""
    service = WorkflowService(db, organization_id=tenant.organization_id)
    res = await service.validate_definition(workflow_id)
    return res.to_dict()


@router.post(
    "/{workflow_id}/publish",
    response_model=WorkflowDefinitionResponse,
    summary="Publish & Freeze Workflow Version",
)
async def publish_workflow(
    workflow_id: str,
    tenant: TenantContext = Depends(workflow_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
):
    """Validates and publishes the workflow, making it immutable and active for triggers."""
    service = WorkflowService(db, organization_id=tenant.organization_id)
    publisher = str(current_broker.email or current_broker.name or "admin")
    try:
        return await service.publish_definition(workflow_id, published_by=publisher)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


# ─── Execution Runs ────────────────────────────────────────────────────────────


@router.post(
    "/{workflow_id}/execute",
    response_model=WorkflowInstanceResponse,
    summary="Trigger Workflow Execution",
)
async def execute_workflow(
    workflow_id: str,
    entity_id: str = Query(..., description="Target lead or deal ID"),
    is_test_run: bool = Query(False, description="Dry run mode without side effects"),
    payload: Optional[Dict[str, Any]] = None,
    tenant: TenantContext = Depends(workflow_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
):
    """Executes a workflow run for a target entity."""
    service = WorkflowService(db, organization_id=tenant.organization_id)
    org_id = tenant.organization_id
    try:
        instance = await service.execute_workflow(
            workflow_id=workflow_id,
            entity_id=entity_id,
            organization_id=org_id,
            payload=payload or {},
            is_test_run=is_test_run,
        )
        return instance
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.get(
    "/runs",
    response_model=List[WorkflowInstanceResponse],
    summary="List Execution Run History",
)
async def list_runs(
    workflow_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    tenant: TenantContext = Depends(workflow_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
):
    """Lists execution runs and node statuses."""
    service = WorkflowService(db, organization_id=tenant.organization_id)
    org_id = tenant.organization_id
    return await service.list_instances(org_id, workflow_id, status)


@router.get(
    "/runs/{run_id}",
    response_model=WorkflowInstanceResponse,
    summary="Get Detailed Run Trace",
)
async def get_run_details(
    run_id: str,
    tenant: TenantContext = Depends(workflow_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves step-by-step execution trace for a run."""
    service = WorkflowService(db, organization_id=tenant.organization_id)
    instance = await service.get_instance(run_id)
    if not instance:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
    return instance


# ─── Approvals & Simulation ────────────────────────────────────────────────────


@router.post(
    "/approvals/{approval_id}/decide",
    response_model=WorkflowApprovalResponse,
    summary="Decide Human Approval Gate",
)
async def decide_approval(
    approval_id: str,
    req: DecideApprovalRequest,
    tenant: TenantContext = Depends(workflow_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
):
    """Resolves a human approval gate (APPROVED | REJECTED) and resumes workflow execution."""
    service = WorkflowService(db, organization_id=tenant.organization_id)
    decider = str(current_broker.email or current_broker.name or "manager")
    try:
        return await service.decide_approval(
            approval_id, req.decision, decider, req.reason
        )
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))


@router.post("/{workflow_id}/simulate", summary="Run Historical What-If Simulation")
async def simulate_workflow_endpoint(
    workflow_id: str,
    sample_size: int = Query(50, ge=5, le=500),
    tenant: TenantContext = Depends(workflow_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
):
    """Simulates workflow path and cost over historical leads without side effects."""
    service = WorkflowService(db, organization_id=tenant.organization_id)
    try:
        return await service.simulate_workflow(workflow_id, sample_size)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))


@router.post("/from-ai", summary="Generate Draft DAG from Natural Language Prompt")
@router.post(
    "/generate",
    summary="Generate Draft DAG from Natural Language Prompt (Frontend Alias)",
)
async def generate_from_ai(
    req: AIGenerateWorkflowRequest,
    tenant: TenantContext = Depends(workflow_tenant),
    current_broker: Broker = Depends(get_current_broker),
):
    """Compiles natural language prompt into structured draft DAG JSON."""
    return WorkflowService.generate_workflow_from_prompt(req.prompt)


@router.get(
    "/{workflow_id}",
    response_model=WorkflowGraphResponse,
    summary="Get Workflow Definition Graph",
)
async def get_workflow(
    workflow_id: str,
    tenant: TenantContext = Depends(workflow_tenant),
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves full workflow definition."""
    service = WorkflowService(db, organization_id=tenant.organization_id)
    return await service.get_graph(workflow_id)
