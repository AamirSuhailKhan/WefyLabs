"""
FastAPI Router for AI Follow-Up & Autonomous Lead Nurturing Engine
===================================================================
Exposes production-grade REST APIs for lead evaluation, approval queues, sequence management,
quiet hours policies, pause/resume controls, and analytics.
"""

import uuid
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.dependencies import get_db, get_current_broker, get_current_tenant
from app.infrastructure.security.lead_read_access import require_lead, require_workspace, denied
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.follow_up_models import (
    FollowUpExecution, FollowUpSequence, FollowUpPolicy, ContactFatigue
)
from app.modules.follow_up.service import FollowUpOrchestratorService
from app.modules.communication.channels import ChannelNotSendableError
from app.modules.follow_up.dto.follow_up_schemas import (
    FollowUpPolicyDTO, UpdatePolicyDTO, SequenceDTO, CreateSequenceDTO,
    FollowUpExecutionDTO, FollowUpEvaluationResponseDTO, LeadFollowUpStatusDTO,
    FollowUpAnalyticsDTO, FollowUpRuleDTO, CreateFollowUpRuleDTO, UpdateFollowUpRuleDTO,
    SnoozeTaskDTO, RescheduleTaskDTO, DailyBriefingDTO
)

class PrivateFollowupRoute(APIRoute):
    """Withhold caching for private control results and dependency denials."""
    def get_route_handler(self):
        handler=super().get_route_handler()
        async def no_store(request):
            try:
                response=await handler(request)
            except HTTPException as error:
                error.headers={**(error.headers or {}),'Cache-Control':'no-store'}
                raise
            response.headers['Cache-Control']='no-store'
            return response
        return no_store


execution_control_router=APIRouter(route_class=PrivateFollowupRoute)


router = APIRouter(prefix="/v1/followups", tags=["AI Follow-Up & Autonomous Nurturing Engine"])


@router.post("/evaluate/{lead_id}", response_model=FollowUpEvaluationResponseDTO)
async def evaluate_lead_followup_endpoint(
    lead_id: str,
    trigger_event: Optional[str] = Query(None, description="Optional trigger event e.g. PRICE_UPDATE, NEW_MATCH"),
    target_property_id: Optional[str] = Query(None, description="Optional target property ID"),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Evaluates a lead's eligibility, consent, suppression, smart timing, and Next Best Action.
    Drafts grounded follow-up message if eligible under current autonomy policy.
    """
    try:
        service = FollowUpOrchestratorService(db)
        org_id = str(current_broker.organization_id or current_broker.id)
        broker_id = str(current_broker.id)
        return await service.evaluate_lead_followup(
            lead_id=lead_id,
            organization_id=org_id,
            broker_id=broker_id,
            trigger_event=trigger_event,
            target_property_id=target_property_id
        )
    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(val_err))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Evaluation failed: {exc}")


# NOTE: static routes (/policies, /channels/status) MUST be declared before the
# parametrized "/{lead_id}" route, otherwise Starlette matches "policies" as a lead_id.
@router.get("/policies", response_model=FollowUpPolicyDTO)
async def get_organization_policy_endpoint(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Retrieves the organization follow-up policy, autonomy levels, quiet hours, and the
    truthful per-channel status (which channels are actually enabled/configured).
    """
    service = FollowUpOrchestratorService(db)
    org_id = str(current_broker.organization_id or current_broker.id)
    policy = await service.get_or_create_policy(org_id)
    dto = FollowUpPolicyDTO.model_validate(policy)
    dto.channel_status = await service.get_channel_status()
    return dto


@router.patch("/policies", response_model=FollowUpPolicyDTO)
async def update_organization_policy_endpoint(
    dto: UpdatePolicyDTO,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Updates the organization follow-up policy, autonomy levels, quiet hours, and frequency limits.
    """
    service = FollowUpOrchestratorService(db)
    org_id = str(current_broker.organization_id or current_broker.id)
    policy = await service.update_policy(org_id, dto)
    return FollowUpPolicyDTO.model_validate(policy)


@router.get("/channels/status")
async def get_followup_channel_status_endpoint(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Returns the truthful per-channel availability that follow-up channel selection uses.
    """
    service = FollowUpOrchestratorService(db)
    return await service.get_channel_status()


@router.get("/{lead_id}", response_model=LeadFollowUpStatusDTO)
async def get_lead_followup_status_endpoint(
    lead_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Retrieves real-time follow-up status, fatigue score, Next Best Action, and scheduled executions for a lead.
    """
    try:
        service = FollowUpOrchestratorService(db)
        org_id = str(current_broker.organization_id or current_broker.id)

        try:
            lead_pk = uuid.UUID(str(lead_id))
        except Exception:
            lead_pk = lead_id

        stmt = select(Lead).where(Lead.id == lead_pk)
        res = await db.execute(stmt)
        lead = res.scalar_one_or_none()
        if not lead:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Lead '{lead_id}' not found.")

        policy = await service.get_or_create_policy(org_id)
        fatigue = await service.fatigue_detector.get_or_create_fatigue(str(lead.id), org_id)
        nba = await service.nba_engine.compute_next_best_action(lead, policy)

        stmt_exec = select(FollowUpExecution).where(
            FollowUpExecution.lead_id == str(lead.id),
            FollowUpExecution.status.in_(["SCHEDULED", "PENDING_APPROVAL"])
        )
        res_exec = await db.execute(stmt_exec)
        scheduled = res_exec.scalars().all()

        return LeadFollowUpStatusDTO(
            lead_id=str(lead.id),
            lifecycle_state=(lead.pipeline_stage or "new").upper(),
            is_suppressed=fatigue.is_suppressed,
            fatigue_score=fatigue.current_fatigue_score,
            consecutive_no_replies=fatigue.consecutive_no_replies,
            next_best_action={
                "recommended_action": nba.recommended_action,
                "action_reason": nba.action_reason,
                "priority_score": nba.priority_score,
                "confidence": nba.confidence,
                "expected_outcome": nba.expected_outcome,
                "target_property_id": nba.target_property_id
            },
            scheduled_executions=[
                FollowUpExecutionDTO.model_validate(e) for e in scheduled
            ]
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


async def _unavailable_execution_control(execution_id, db, tenant):
    org_id,actor,_=await require_workspace(db,tenant.organization_id,tenant.broker_id)
    execution=await db.scalar(select(FollowUpExecution).where(FollowUpExecution.id==execution_id,
        FollowUpExecution.organization_id==str(org_id)).with_for_update(read=True)
        .execution_options(populate_existing=True))
    if execution is None:
        raise denied(404,'Execution unavailable')
    await require_lead(db,execution.lead_id,org_id,actor)
    raise HTTPException(503,{
        'code':'LEGACY_EXECUTION_CONTROL_UNAVAILABLE',
        'message':'Use persisted action review. Legacy status changes do not establish approval or reconcile queued-work cancellation.',
        'review_status':'NOT_RECORDED_BY_THIS_ENDPOINT','cancellation_status':'NOT_ESTABLISHED',
    },headers={'Cache-Control':'no-store'})


@execution_control_router.post('/{execution_id}/approve',include_in_schema=False,responses={503:{'description':'Unavailable legacy control'}})
async def approve_followup_execution_endpoint(execution_id:str,db:AsyncSession=Depends(get_db),tenant=Depends(get_current_tenant)):
    return await _unavailable_execution_control(execution_id,db,tenant)


@execution_control_router.post('/{execution_id}/cancel',include_in_schema=False,responses={503:{'description':'Unavailable legacy control'}})
async def cancel_followup_execution_endpoint(execution_id:str,db:AsyncSession=Depends(get_db),tenant=Depends(get_current_tenant)):
    return await _unavailable_execution_control(execution_id,db,tenant)


@router.post("/{execution_id}/dispatch")
async def dispatch_followup_execution_endpoint(
    execution_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Dispatches a scheduled follow-up execution through the Communication Hub.

    The Hub enforces channel availability and canonical channel vocabulary, so this
    never contacts a provider directly and never sends on a disabled channel.
    """
    service = FollowUpOrchestratorService(db)
    org_id = str(current_broker.organization_id or current_broker.id)
    try:
        return await service.dispatch_execution(execution_id, org_id)
    except ChannelNotSendableError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.to_dict())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/{lead_id}/pause")
async def pause_lead_followups_endpoint(
    lead_id: str,
    reason: str = Query("Broker requested pause"),
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Pauses all automated follow-up sequences for a lead and transitions state to HUMAN_HANDOFF.
    """
    service = FollowUpOrchestratorService(db)
    await service.sequence_engine.halt_active_enrollments(lead_id, reason=reason)

    try:
        lead_pk = uuid.UUID(str(lead_id))
    except Exception:
        lead_pk = lead_id

    stmt = select(Lead).where(Lead.id == lead_pk)
    res = await db.execute(stmt)
    lead = res.scalar_one_or_none()
    if lead:
        await service.lifecycle_manager.transition_lead(lead, "HUMAN_HANDOFF", reason=reason)

    return {"status": "paused", "lead_id": lead_id, "state": "HUMAN_HANDOFF"}


@router.post("/{lead_id}/resume")
async def resume_lead_followups_endpoint(
    lead_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Resumes automation for a lead, releasing human takeover back to AI automation.
    """
    service = FollowUpOrchestratorService(db)
    try:
        lead_pk = uuid.UUID(str(lead_id))
    except Exception:
        lead_pk = lead_id

    stmt = select(Lead).where(Lead.id == lead_pk)
    res = await db.execute(stmt)
    lead = res.scalar_one_or_none()
    if lead:
        await service.lifecycle_manager.transition_lead(lead, "ENGAGING", reason="Broker Resumed AI")

    return {"status": "resumed", "lead_id": lead_id, "state": "ENGAGING"}


@router.get("/analytics", response_model=FollowUpAnalyticsDTO)
async def get_followup_analytics_endpoint(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Retrieves aggregate analytics on follow-up evaluations, deliveries, responses, and fatigue.
    """
    org_id = str(current_broker.organization_id or current_broker.id)

    from app.modules.follow_up.dashboard import followup_analytics
    return await followup_analytics(db, org_id)


# ── Follow-Up Dashboard & Summary ─────────────────────────────────────────────
@router.get("/dashboard/summary")
async def get_followup_dashboard_summary_endpoint(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Returns live follow-up dashboard statistics: today's tasks, overdue, upcoming, and SLA metrics.
    """
    service = FollowUpOrchestratorService(db)
    org_id = str(current_broker.organization_id or current_broker.id)
    return await service.get_dashboard_summary(current_broker.id, org_id)


# ── Daily Grounded CRM Briefing ───────────────────────────────────────────────
@router.get("/briefing/daily", response_model=DailyBriefingDTO)
async def get_daily_briefing_endpoint(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Generates a live, honest daily briefing for the agent using actual CRM counts.
    """
    service = FollowUpOrchestratorService(db)
    org_id = str(current_broker.organization_id or current_broker.id)
    data = await service.briefing_service.get_daily_briefing_data(current_broker.id, org_id)
    return DailyBriefingDTO(**data)


# ── Organization Automation Rules CRUD ────────────────────────────────────────
@router.get("/rules", response_model=List[FollowUpRuleDTO])
async def list_organization_rules_endpoint(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """Lists all automated follow-up rules defined for the broker's organization."""
    service = FollowUpOrchestratorService(db)
    org_id = str(current_broker.organization_id or current_broker.id)
    rules = await service.list_rules(org_id)
    return [FollowUpRuleDTO.model_validate(r) for r in rules]


@router.post("/rules", response_model=FollowUpRuleDTO, status_code=status.HTTP_201_CREATED)
async def create_organization_rule_endpoint(
    dto: CreateFollowUpRuleDTO,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """Creates a new automated follow-up rule with condition and action configuration."""
    service = FollowUpOrchestratorService(db)
    org_id = str(current_broker.organization_id or current_broker.id)
    rule = await service.create_rule(
        organization_id=org_id,
        name=dto.name,
        trigger=dto.trigger,
        action=dto.action,
        delay_minutes=dto.delay_minutes,
        conditions=dto.conditions,
        priority=dto.priority,
        max_runs=dto.max_runs,
        cooldown_hours=dto.cooldown_hours,
        action_config=dto.action_config,
        created_by=str(current_broker.id)
    )
    return FollowUpRuleDTO.model_validate(rule)


@router.patch("/rules/{rule_id}", response_model=FollowUpRuleDTO)
async def update_organization_rule_endpoint(
    rule_id: str,
    dto: UpdateFollowUpRuleDTO,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """Updates an existing automation rule, respecting tenant isolation."""
    service = FollowUpOrchestratorService(db)
    org_id = str(current_broker.organization_id or current_broker.id)
    rule = await service.update_rule(org_id, rule_id, dto.model_dump(exclude_unset=True))
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Rule '{rule_id}' not found.")
    return FollowUpRuleDTO.model_validate(rule)


@router.delete("/rules/{rule_id}")
async def delete_organization_rule_endpoint(
    rule_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """Deletes an automation rule."""
    service = FollowUpOrchestratorService(db)
    org_id = str(current_broker.organization_id or current_broker.id)
    deleted = await service.delete_rule(org_id, rule_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Rule '{rule_id}' not found.")
    return {"status": "deleted", "rule_id": rule_id}


# ── Human Override Controls: Snooze & Reschedule ──────────────────────────────
task_override_router=APIRouter(route_class=PrivateFollowupRoute)


@task_override_router.post("/tasks/{task_id}/snooze")
async def snooze_followup_task_endpoint(
    task_id: str,
    dto: SnoozeTaskDTO,
    db: AsyncSession = Depends(get_db),
    tenant = Depends(get_current_tenant)
):
    """
    Snoozes a follow-up task to a later date/time.
    Guarantees human manual adjustment takes precedence over automated resets.
    """
    service = FollowUpOrchestratorService(db)
    task = await service.snooze_task(tenant.broker_id, task_id, dto.snooze_until, dto.reason or "Snoozed by user", organization_id=tenant.organization_id)
    if not task:
        raise HTTPException(404,'Task unavailable',headers={'Cache-Control':'no-store'})
    return {"status": "snoozed", "task_id": task.id, "due_at": task.due_at.isoformat()}


@task_override_router.post("/tasks/{task_id}/reschedule")
async def reschedule_followup_task_endpoint(
    task_id: str,
    dto: RescheduleTaskDTO,
    db: AsyncSession = Depends(get_db),
    tenant = Depends(get_current_tenant)
):
    """Reschedules a follow-up task to a new date/time."""
    service = FollowUpOrchestratorService(db)
    task = await service.reschedule_task(tenant.broker_id, task_id, dto.new_due_at, dto.reason or "Rescheduled by user", organization_id=tenant.organization_id)
    if not task:
        raise HTTPException(404,'Task unavailable',headers={'Cache-Control':'no-store'})
    return {"status": "rescheduled", "task_id": task.id, "due_at": task.due_at.isoformat()}


# ── AI Grounded Re-engagement Draft ───────────────────────────────────────────
@router.post("/{lead_id}/reengage")
async def generate_lead_reengagement_endpoint(
    lead_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Generates a personalized, facts-grounded re-engagement draft for an inactive lead.
    """
    service = FollowUpOrchestratorService(db)
    try:
        lead_pk = uuid.UUID(str(lead_id))
    except Exception:
        lead_pk = lead_id

    stmt = select(Lead).where(Lead.id == lead_pk)
    res = await db.execute(stmt)
    lead = res.scalar_one_or_none()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Lead '{lead_id}' not found.")

    draft = await service.reengagement_service.generate_reengagement_draft(
        lead=lead,
        days_inactive=14,
        broker_name=current_broker.name or "your advisor"
    )
    return draft


# ── Permanent Stop Automation ─────────────────────────────────────────────────
@router.post("/{lead_id}/stop")
async def stop_lead_followups_endpoint(
    lead_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Permanently stops all follow-up automation for a lead and records customer opt-out.
    """
    service = FollowUpOrchestratorService(db)
    org_id = str(current_broker.organization_id or current_broker.id)
    await service.handle_opt_out(lead_id, org_id)
    return {"status": "stopped", "lead_id": lead_id, "state": "DO_NOT_CONTACT"}


# ── Extended Performance Analytics ────────────────────────────────────────────
@router.get("/analytics/performance")
async def get_performance_analytics_endpoint(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """Returns SLA compliance, completion rates, and response metrics."""
    service = FollowUpOrchestratorService(db)
    org_id = str(current_broker.organization_id or current_broker.id)
    return await service.get_performance_analytics(org_id)


router.include_router(task_override_router)

router.include_router(execution_control_router)
