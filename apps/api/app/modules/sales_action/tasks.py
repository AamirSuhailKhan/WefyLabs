"""
Part 21.5 — Sales Action Background Celery Tasks
================================================
Idempotent, tenant-scoped background workers for automated action evaluations,
scheduled follow-up dispatches, and stale proposal expiration.
"""
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

try:
    from app.celery_app import celery_app
except ImportError:
    celery_app = None


def _get_async_session():
    from app.database import AsyncSessionLocal
    return AsyncSessionLocal()


if celery_app:
    @celery_app.task(name="sales_action.evaluate_due_actions", bind=True, max_retries=3)
    def evaluate_due_sales_actions_task(self, organization_id: str, limit: int = 50) -> Dict[str, Any]:
        """
        Background task scanning active pipeline leads and computing Next Best Actions.
        """
        import uuid
        from app.core.async_runner import run_async
        org_pk = uuid.UUID(str(organization_id))
        if not 1 <= limit <= 500:
            raise ValueError('Evaluation limit must be between 1 and 500.')
        async def _run():
            async with _get_async_session() as session:
                from sqlalchemy import select, or_
                from app.models.lead import Lead
                from app.modules.sales_action.service import SalesActionDomainService

                service = SalesActionDomainService(session)
                stmt = (
                    select(Lead)
                    .where(
                        Lead.organization_id == org_pk,
                        Lead.deleted_at.is_(None),
                        Lead.status.in_(["new", "active", "qualified"]),
                        or_(Lead.pipeline_stage.is_(None), Lead.pipeline_stage.notin_(
                            ["CONVERTED", "LOST", "DO_NOT_CONTACT", "CLOSED", "PAUSED", "HUMAN_HANDOFF"]))
                    )
                    .order_by(Lead.id)
                    .limit(limit)
                )
                res = await session.execute(stmt)
                leads = list(res.scalars().all())

                evaluated_count = 0
                for lead in leads:
                    try:
                        await service.evaluate_next_sales_action(
                            lead_id=str(lead.id),
                            organization_id=organization_id,
                        )
                        evaluated_count += 1
                    except Exception as e:
                        await session.rollback()
                        logger.warning(f"[SALES_ACTION_TASK] Error evaluating lead {lead.id}: {e}")

                return {"status": "SUCCESS", "evaluated_leads": evaluated_count}

        return run_async(_run())


    @celery_app.task(name="sales_action.process_scheduled_followups", bind=True, max_retries=3)
    def process_scheduled_followups_task(self, limit: int = 100) -> Dict[str, Any]:
        """
        Processes and dispatches scheduled follow-up actions whose execution time has arrived.
        """
        # Approved scheduled work is persisted as OutboundQueue + ChannelMessage.
        # Never re-plan a due action or treat a FollowUpExecution ID as approval.
        from app.modules.communication.workers.delivery_tasks import process_outbound_queue_task
        result = process_outbound_queue_task.run(batch_size=limit)
        return {'status':result['status'], 'processed_count':result['processed_count']}
