"""Bounded follow-up dashboard lists with full counts and explicit tenant scope."""

import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.models.crm_intelligence_models import SlaBreach, SlaInstance
from app.models.crm_models import Task
from app.models.follow_up_models import ContactFatigue, FollowUpExecution
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember
from sqlalchemy import func, or_, select


async def dashboard_summary(db, broker_id, organization_id):
    org_pk = uuid.UUID(str(organization_id))
    organization_id = str(org_pk)
    org = await db.scalar(
        select(Organization)
        .join(OrganizationMember)
        .where(
            Organization.id == org_pk,
            Organization.deleted_at.is_(None),
            OrganizationMember.broker_id == broker_id,
        )
    )
    if org is None:
        raise ValueError("Dashboard is not available in this organization.")
    now = datetime.now(UTC)
    tz = ZoneInfo(org.default_timezone or "UTC")
    start = now.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    end = (start + timedelta(days=1)).astimezone(UTC)
    horizon = (start + timedelta(days=8)).astimezone(UTC)
    start = start.astimezone(UTC)
    common = [
        Task.broker_id == broker_id,
        Task.organization_id == organization_id,
        Task.status.in_(["pending", "in_progress"]),
    ]
    queries = {
        "due_today": select(Task).where(
            *common, Task.due_at >= start, Task.due_at < end
        ),
        "overdue": select(Task).where(*common, Task.due_at < now),
        "upcoming": select(Task).where(
            *common, Task.due_at >= end, Task.due_at < horizon
        ),
    }
    counts, rows = {}, {}
    for name, query in queries.items():
        counts[name] = (
            await db.scalar(select(func.count()).select_from(query.subquery())) or 0
        )
        tasks = (
            (await db.execute(query.order_by(Task.due_at, Task.id).limit(100)))
            .scalars()
            .all()
        )
        rows[name] = [
            {
                "id": task.id,
                "title": task.title,
                "description": task.description,
                "due_at": task.due_at.isoformat() if task.due_at else None,
                "priority": task.priority,
                "status": task.status,
                "lead_id": str(task.lead_id) if task.lead_id else None,
            }
            for task in tasks
        ]
    counts["today_and_overdue"] = (
        await db.scalar(
            select(func.count()).select_from(Task).where(*common, Task.due_at < end)
        )
        or 0
    )
    breaches = (
        select(SlaBreach)
        .join(SlaInstance, SlaBreach.instance_id == SlaInstance.id)
        .where(
            SlaBreach.organization_id == organization_id,
            SlaBreach.broker_id == str(broker_id),
            SlaInstance.organization_id == organization_id,
            SlaInstance.status == "BREACHED",
        )
    )
    counts["sla_breaches"] = (
        await db.scalar(select(func.count()).select_from(breaches.subquery())) or 0
    )
    breach_rows = (
        (
            await db.execute(
                breaches.order_by(SlaBreach.breached_at_utc.desc(), SlaBreach.id).limit(
                    20
                )
            )
        )
        .scalars()
        .all()
    )
    counts["awaiting_first_contact"] = (
        await db.scalar(
            select(func.count(Lead.id)).where(
                Lead.broker_id == broker_id,
                Lead.organization_id == org_pk,
                Lead.pipeline_stage.in_(["new", "lead_captured"]),
                Lead.status.in_(["pending", "active"]),
                Lead.deleted_at.is_(None),
            )
        )
        or 0
    )
    return {
        "counts": counts,
        "tasks_due_today": rows["due_today"],
        "tasks_overdue": rows["overdue"],
        "tasks_upcoming": rows["upcoming"],
        "tenant_timezone": str(tz),
        "list_limits": {"tasks_per_section": 100, "sla_breaches": 20},
        "sla_breaches": [
            {
                "id": breach.id,
                "lead_id": breach.lead_id,
                "sla_type": breach.sla_type,
                "overdue_minutes": breach.overdue_minutes,
                "breached_at": breach.breached_at_utc.isoformat(),
            }
            for breach in breach_rows
        ],
    }


async def followup_analytics(db, organization_id):
    from app.modules.follow_up.dto.follow_up_schemas import FollowUpAnalyticsDTO

    scope = FollowUpExecution.organization_id == organization_id
    statuses = dict(
        (
            await db.execute(
                select(FollowUpExecution.status, func.count())
                .where(scope)
                .group_by(FollowUpExecution.status)
            )
        ).all()
    )
    dispatched_states = ["DISPATCHED", "SENT", "DELIVERED", "READ", "RESPONDED"]
    dispatched = sum(statuses.get(value, 0) for value in dispatched_states)
    delivered = sum(
        statuses.get(value, 0) for value in ["DELIVERED", "READ", "RESPONDED"]
    )
    responded = (
        await db.scalar(
            select(func.count())
            .select_from(FollowUpExecution)
            .where(
                scope,
                FollowUpExecution.status.in_(dispatched_states),
                or_(
                    FollowUpExecution.response_detected.is_(True),
                    FollowUpExecution.status == "RESPONDED",
                ),
            )
        )
        or 0
    )
    channels = dict(
        (
            await db.execute(
                select(FollowUpExecution.channel, func.count())
                .where(scope, FollowUpExecution.status.in_(dispatched_states))
                .group_by(FollowUpExecution.channel)
            )
        ).all()
    )
    reason = func.coalesce(FollowUpExecution.suppression_reason, "UNSPECIFIED")
    reasons = dict(
        (
            await db.execute(
                select(reason, func.count())
                .where(scope, FollowUpExecution.status == "SUPPRESSED")
                .group_by(reason)
            )
        ).all()
    )
    fatigue = await db.scalar(
        select(func.avg(ContactFatigue.current_fatigue_score)).where(
            ContactFatigue.organization_id == organization_id
        )
    )
    return FollowUpAnalyticsDTO(
        organization_id=organization_id,
        total_evaluations=sum(statuses.values()),
        total_dispatched=dispatched,
        total_suppressed=statuses.get("SUPPRESSED", 0),
        delivery_rate_pct=round(delivered / dispatched * 100, 1)
        if dispatched
        else None,
        response_rate_pct=round(responded / dispatched * 100, 1)
        if dispatched
        else None,
        average_fatigue_score=float(fatigue) if fatigue is not None else None,
        channel_distribution=channels,
        top_suppression_reasons=reasons,
        total_delivery_confirmed=delivered,
        total_responded=responded,
        status_distribution=statuses,
        delivery_rate_method="provider_acknowledged_deliveries_over_hub_dispatched_executions",
    )
