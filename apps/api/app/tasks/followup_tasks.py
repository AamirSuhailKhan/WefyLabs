"""
Enterprise Follow-Up Automation Celery Tasks
=============================================
Bounded, idempotent, retry-safe background tasks for evaluating follow-up rules,
first-contact SLAs, manager escalations, and AI re-engagement.
"""

import asyncio
import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List
from sqlalchemy import String, cast, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.celery_app import celery_app
from app.database import AsyncSessionLocal
from app.models.follow_up import FollowUp
from app.models.follow_up_models import FollowUpRule, FollowUpExecution
from app.models.lead import Lead
from app.models.broker import Broker
from app.modules.follow_up.service import FollowUpOrchestratorService

logger = logging.getLogger(__name__)


from app.core.async_runner import run_async


async def _reviewed_legacy_execution(sess, follow_up, lead):
    """Validate an existing exact review without creating or consuming authority."""
    if (lead is None or lead.deleted_at is not None or not lead.organization_id
        or (lead.status or '').lower() in {'converted','lost'}):
        return None
    execution_id=str(uuid.uuid5(uuid.NAMESPACE_URL,f'wefylabs:legacy-followup:{follow_up.id}'))
    execution=await sess.scalar(select(FollowUpExecution).where(FollowUpExecution.id==execution_id,
        FollowUpExecution.organization_id==str(lead.organization_id),FollowUpExecution.lead_id==str(lead.id))
        .with_for_update().execution_options(populate_existing=True))
    if (execution is None or execution.status not in {'SCHEDULED','DISPATCHING'}
        or execution.response_detected or execution.message_body != follow_up.message):
        return None
    scheduled=execution.scheduled_for_utc
    if not isinstance(scheduled,datetime):return None
    if scheduled.tzinfo is None:scheduled=scheduled.replace(tzinfo=timezone.utc)
    if scheduled > datetime.now(timezone.utc):return None
    proofs=[fact['approved_decision'] for fact in (execution.grounded_facts or [])
        if isinstance(fact,dict) and isinstance(fact.get('approved_decision'),dict)]
    if len(proofs)!=1:return None
    from app.modules.communication.channels import Channel
    from app.modules.sales_action.approval_store import ApprovalStore
    from app.modules.sales_action.dto import SalesActionDecisionDTO
    try:
        decision=SalesActionDecisionDTO.model_validate(proofs[0])
        if (decision.organization_id!=execution.organization_id or decision.lead_id!=execution.lead_id
            or decision.draft_message_body!=execution.message_body
            or decision.draft_message_subject!=execution.message_subject
            or Channel.normalize(decision.recommended_channel)!=Channel.normalize(execution.channel)):
            return None
        reviewed=decision.scheduled_for_utc
        if reviewed is not None:
            if reviewed.tzinfo is None:reviewed=reviewed.replace(tzinfo=timezone.utc)
            if reviewed > datetime.now(timezone.utc):return None
        await ApprovalStore(sess).verify_dispatch(decision,execution.broker_id,f'followup:{execution.id}',consume=False)
    except (TypeError,ValueError):
        return None
    return execution


# ── Backward Compatible Legacy Helpers ─────────────────────────────────────────

async def async_send_follow_up(follow_up_id_str: str, session: Optional[AsyncSession] = None) -> bool:
    """Bridge legacy schedules to the Hub and report only confirmed sends."""
    try:
        follow_up_uuid = uuid.UUID(follow_up_id_str)
    except Exception:
        return False

    async def _execute(sess: AsyncSession) -> bool:
        stmt = select(FollowUp).where(FollowUp.id == follow_up_uuid).options(selectinload(FollowUp.lead)).with_for_update()
        result = await sess.execute(stmt)
        follow_up = result.scalars().first()

        if not follow_up or follow_up.status != "scheduled":
            return False

        lead = follow_up.lead
        if not lead or lead.deleted_at or (lead.status or "").lower() in ("converted", "lost"):
            follow_up.status = "cancelled"
            await sess.commit()
            return False

        if not lead.organization_id:
            follow_up.status = "failed"
            await sess.commit()
            return False

        execution = await _reviewed_legacy_execution(sess,follow_up,lead)
        if execution is None:
            follow_up.status = 'failed'
            await sess.commit()
            return False
        execution_id = execution.id

        from app.modules.communication.channels import ChannelNotSendableError
        try:
            await FollowUpOrchestratorService(sess).dispatch_execution(execution_id, str(lead.organization_id))
        except (ValueError, ChannelNotSendableError):
            execution.status = "SUPPRESSED"
            execution.suppression_reason = "LEGACY_DISPATCH_NOT_PERMITTED"
            follow_up.status = "failed"
            await sess.commit()
            return False

        from app.models.communication_models import ChannelMessage
        message = await sess.scalar(select(ChannelMessage).where(
            ChannelMessage.organization_id == str(lead.organization_id),
            ChannelMessage.lead_id == str(lead.id),
            ChannelMessage.idempotency_key == f"followup:{execution_id}",
        ))
        if message and message.provider_message_id and message.sent_at and (message.delivery_status or "").upper() in {"SENT", "DELIVERED", "READ"}:
            follow_up.status = "sent"
            follow_up.sent_at = message.sent_at
            await sess.commit()
            return True
        if message and (message.delivery_status or "").upper() in {"FAILED", "CANCELLED"}:
            follow_up.status = "failed"
        # A queued message remains pending in the legacy schedule until reconciled.
        await sess.commit()
        return False

    if session:
        return await _execute(session)
    else:
        async with AsyncSessionLocal() as sess:
            return await _execute(sess)


async def async_check_and_schedule_followups(session: Optional[AsyncSession] = None) -> int:
    """Queue due legacy records only after validating their current exact review."""
    now = datetime.now(timezone.utc)

    async def _execute(sess: AsyncSession) -> int:
        # This is only a candidate filter. Each exact review is reloaded and
        # verified below; JSON presence alone never grants queue authority.
        candidate=select(FollowUpExecution.id).where(
            FollowUpExecution.lead_id==cast(FollowUp.lead_id,String),
            FollowUpExecution.status.in_(['SCHEDULED','DISPATCHING']),
            FollowUpExecution.grounded_facts!=[]).exists()
        stmt = select(FollowUp).where(FollowUp.scheduled_at <= now, FollowUp.status == "scheduled",candidate).options(selectinload(FollowUp.lead))
        result = await sess.execute(stmt)
        due_followups = result.scalars().all()

        dispatched_count = 0
        for f in due_followups:
            if await _reviewed_legacy_execution(sess,f,f.lead) is None:
                continue
            send_follow_up.delay(str(f.id))
            dispatched_count += 1

        return dispatched_count

    if session:
        return await _execute(session)
    else:
        async with AsyncSessionLocal() as sess:
            return await _execute(sess)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=7200)
def send_follow_up(self, follow_up_id: str):
    """Legacy Celery task to send a single scheduled follow-up message."""
    try:
        run_async(async_send_follow_up(follow_up_id))
    except Exception as exc:
        logger.error(f"[Celery Task Error] send_follow_up {follow_up_id}: {exc}")


@celery_app.task
def check_and_schedule_followups():
    """Legacy Celery beat periodic task."""
    return run_async(async_check_and_schedule_followups())


# ── Part 27 Enterprise Bounded Automation Tasks ────────────────────────────────

async def async_evaluate_followups(batch_size: int = 250) -> Dict[str, Any]:
    """
    Periodic evaluator:
    - Checks active response SLA breaches
    - Evaluates organization follow-up rules for active leads in bounded batches
    """
    async with AsyncSessionLocal() as session:
        service = FollowUpOrchestratorService(session)

        # 1. Evaluate SLA breaches across organizations
        breaches = await service.sla_service.evaluate_sla_breaches()

        # 2. Process active leads batch
        processed_leads = await service.process_active_leads_batch(batch_size=batch_size, offset=0)

        logger.info(f"[Celery FollowUp] Evaluated {processed_leads} active leads, recorded {len(breaches)} SLA breaches.")
        return {
            "processed_leads": processed_leads,
            "recorded_breaches": len(breaches)
        }


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60)
def evaluate_followups(self, batch_size: int = 250):
    """
    Bounded Celery task running periodically to evaluate SLAs and lead follow-up rules.
    """
    try:
        return run_async(async_evaluate_followups(batch_size=batch_size))
    except Exception as exc:
        logger.error(f"[Celery Task Error] evaluate_followups: {exc}")
        try:
            self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            logger.error("[Celery Task Max Retries Exceeded] evaluate_followups")


async def async_escalate_stale_lead(organization_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Detects uncontacted hot leads and stale leads, escalating directly to managers.
    """
    async with AsyncSessionLocal() as session:
        service = FollowUpOrchestratorService(session)
        escalated_hot = await service.escalation_service.scan_and_escalate_hot_leads(organization_id)
        reengaged_stale = await service.escalation_service.scan_and_reengage_stale_leads(organization_id)

        logger.info(f"[Celery Escalation] Escalated {len(escalated_hot)} hot leads, re-engaged {len(reengaged_stale)} stale leads.")
        return {
            "escalated_hot_leads": len(escalated_hot),
            "reengaged_stale_leads": len(reengaged_stale)
        }


@celery_app.task(bind=True, max_retries=2, default_retry_delay=120)
def escalate_stale_lead(self, organization_id: Optional[str] = None):
    """
    Celery task to escalate uncontacted hot leads and re-engage stale leads.
    """
    try:
        return run_async(async_escalate_stale_lead(organization_id=organization_id))
    except Exception as exc:
        logger.error(f"[Celery Task Error] escalate_stale_lead: {exc}")


async def async_process_followup_rule(rule_id: str, lead_id: str, trigger_event: str) -> bool:
    """Executes a single rule against a lead with idempotency protection."""
    async with AsyncSessionLocal() as session:
        service = FollowUpOrchestratorService(session)

        stmt_r = select(FollowUpRule).where(FollowUpRule.id == rule_id, FollowUpRule.enabled.is_(True))
        res_r = await session.execute(stmt_r)
        rule = res_r.scalar_one_or_none()
        if rule is None:
            return False

        try:
            lead_pk = uuid.UUID(str(lead_id))
        except Exception:
            lead_pk = lead_id

        try:
            rule_org = uuid.UUID(rule.organization_id)
        except ValueError:
            return False
        stmt_l = select(Lead).where(Lead.id == lead_pk, Lead.organization_id == rule_org, Lead.deleted_at.is_(None))
        res_l = await session.execute(stmt_l)
        lead = res_l.scalar_one_or_none()

        if not rule or not lead:
            return False

        policy = await service.get_or_create_policy(rule.organization_id)
        event = await service.rule_engine.execute_rule(
            rule=rule,
            lead=lead,
            trigger_event=trigger_event,
            policy=policy
        )
        return event is not None


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def process_followup_rule(self, rule_id: str, lead_id: str, trigger_event: str):
    """Celery task to execute a specific follow-up rule for a lead."""
    try:
        return run_async(async_process_followup_rule(rule_id, lead_id, trigger_event))
    except Exception as exc:
        logger.error(f"[Celery Task Error] process_followup_rule: {exc}")
        try:
            self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            pass


async def async_send_daily_briefing() -> int:
    """Generates daily CRM briefing for all active brokers."""
    async with AsyncSessionLocal() as session:
        from app.models.organization import Organization, OrganizationMember
        stmt = select(Broker, OrganizationMember.organization_id).join(
            OrganizationMember, OrganizationMember.broker_id == Broker.id,
        ).join(Organization, Organization.id == OrganizationMember.organization_id).where(
            Broker.subscription_status.in_(["active", "trial"]), Organization.deleted_at.is_(None),
        )
        res = await session.execute(stmt)
        brokers = res.all()

        service = FollowUpOrchestratorService(session)
        count = 0
        for b, organization_id in brokers:
            await service.briefing_service.get_daily_briefing_data(b.id, str(organization_id))
            count += 1
        return count


@celery_app.task
def send_daily_briefing():
    """Celery beat task running daily to prepare agent briefings."""
    return run_async(async_send_daily_briefing())
