"""Measured, tenant-scoped periodic analytics; no provider or policy training."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.models.intelligence_models import (
    AIActionOutcome,
    DataQualityIssue,
    IntelligenceSnapshot,
    LearningEvent,
    OrganizationLearningProfile,
    OutcomeEvent,
)
from app.models.lead import Lead
from app.models.organization import Organization
from app.modules.intelligence.dto import (
    DataQualityIssueResponse,
    DataQualityReportResponse,
)
from sqlalchemy import func, or_, select


class OrganizationUnavailable(ValueError):
    """A queued tenant was removed before its transaction could begin."""


async def require_organization(session, organization_id):
    key = uuid.UUID(str(organization_id))
    org = await session.scalar(
        select(Organization)
        .where(
            Organization.id == key,
            Organization.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if org is None:
        raise OrganizationUnavailable("Organization is not available.")
    return str(key)


def completed_period(period_type, as_of=None):
    now = as_of or datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError("Analytics cutoff must include a timezone.")
    end = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    if period_type == "DAILY":
        return end - timedelta(days=1), end
    if period_type == "WEEKLY":
        end -= timedelta(days=end.weekday())
        return end - timedelta(days=7), end
    if period_type == "MONTHLY":
        end = end.replace(day=1)
        return (end - timedelta(days=1)).replace(day=1), end
    raise ValueError("Analytics period must be DAILY, WEEKLY or MONTHLY.")


async def generate_snapshot(session, organization_id, period_type="DAILY", as_of=None):
    organization_id = await require_organization(session, organization_id)
    start, end = completed_period(period_type, as_of)
    existing = await session.scalar(
        select(IntelligenceSnapshot).where(
            IntelligenceSnapshot.organization_id == organization_id,
            IntelligenceSnapshot.period_type == period_type,
            IntelligenceSnapshot.period_start == start,
        )
    )
    if existing:
        return existing  # Immutable period: replay does not append or rewrite it.
    where = [
        OutcomeEvent.organization_id == organization_id,
        OutcomeEvent.occurred_at >= start,
        OutcomeEvent.occurred_at < end,
    ]
    counts = dict(
        (
            await session.execute(
                select(
                    OutcomeEvent.event_type,
                    func.count(func.distinct(OutcomeEvent.entity_id)),
                )
                .where(*where)
                .group_by(OutcomeEvent.event_type)
            )
        ).all()
    )
    leads = await session.scalar(
        select(func.count(func.distinct(OutcomeEvent.entity_id))).where(
            *where, OutcomeEvent.entity_type == "LEAD"
        )
    )
    channel_key = func.coalesce(
        func.nullif(func.lower(func.trim(OutcomeEvent.channel)), ""), "unattributed"
    ).label("source_channel")
    channels = dict(
        (
            await session.execute(
                select(channel_key, func.count()).where(*where).group_by(channel_key)
            )
        ).all()
    )
    count, min_id, max_id = (
        await session.execute(
            select(
                func.count(), func.min(OutcomeEvent.id), func.max(OutcomeEvent.id)
            ).where(*where)
        )
    ).one()
    revenue = {
        currency: str(value)
        for currency, value in (
            await session.execute(
                select(OutcomeEvent.currency, func.sum(OutcomeEvent.revenue_impact))
                .where(*where, OutcomeEvent.event_type == "REVENUE_REALIZED")
                .group_by(OutcomeEvent.currency)
            )
        ).all()
        if value is not None
    }
    ai_where = [
        AIActionOutcome.organization_id == organization_id,
        AIActionOutcome.captured_at >= start,
        AIActionOutcome.captured_at < end,
    ]
    total_ai = (
        await session.scalar(
            select(func.count()).select_from(AIActionOutcome).where(*ai_where)
        )
        or 0
    )
    accepted = (
        await session.scalar(
            select(func.count())
            .select_from(AIActionOutcome)
            .where(*ai_where, AIActionOutcome.human_decision == "ACCEPTED")
        )
        or 0
    )
    missing = channels.get("unattributed", 0)
    row = IntelligenceSnapshot(
        organization_id=organization_id,
        period_type=period_type,
        period_start=start,
        period_end=end,
        funnel_metrics={
            "total_leads": leads or 0,
            "bookings": counts.get("BOOKING_CREATED", 0),
            "unique_entities_by_event_type": counts,
            "method": "distinct_entity_ids_in_recorded_outcomes",
        },
        channel_metrics=channels,
        ai_metrics={
            "total_ai_actions": total_ai,
            "accepted_ai_actions": accepted,
            "acceptance_rate": round(accepted / total_ai, 4) if total_ai else None,
        },
        revenue_metrics={
            "totals_by_currency": revenue,
            "method": "recorded_revenue_realized_events",
            "fx_conversion_applied": False,
        },
        data_quality_metrics={
            "score": round(1 - missing / count, 4) if count else None,
            "method": "outcome_channel_completeness",
            "evaluated_events": count,
            "missing_channel_events": missing,
            "anomaly_detection_performed": False,
            "trend_comparison_performed": False,
        },
        trend_direction=None,
        anomaly_count=0,
        source_event_count=count,
        source_event_min_id=min_id,
        source_event_max_id=max_id,
        computed_at=datetime.now(UTC),
    )
    session.add(row)
    await session.flush()
    return row


async def scan_quality(session, organization_id):
    organization_id = await require_organization(session, organization_id)
    org_pk = uuid.UUID(organization_id)
    missing_channel = or_(
        OutcomeEvent.channel.is_(None), func.trim(OutcomeEvent.channel) == ""
    )
    events = (
        await session.scalar(
            select(func.count())
            .select_from(OutcomeEvent)
            .where(OutcomeEvent.organization_id == organization_id)
        )
        or 0
    )
    missing = (
        await session.scalar(
            select(func.count())
            .select_from(OutcomeEvent)
            .where(OutcomeEvent.organization_id == organization_id, missing_channel)
        )
        or 0
    )
    lead_where = [Lead.organization_id == org_pk, Lead.deleted_at.is_(None)]
    lead_count = (
        await session.scalar(select(func.count()).select_from(Lead).where(*lead_where))
        or 0
    )
    phones = (
        await session.scalar(
            select(func.count())
            .select_from(Lead)
            .where(*lead_where, Lead.phone.is_not(None), func.trim(Lead.phone) != "")
        )
        or 0
    )
    duplicates = (
        select(func.count(Lead.id).label("n"))
        .where(*lead_where, Lead.phone.is_not(None), func.trim(Lead.phone) != "")
        .group_by(func.trim(Lead.phone))
        .having(func.count(Lead.id) > 1)
        .subquery()
    )
    duplicate_groups, duplicate_excess = (
        await session.execute(
            select(
                func.count(), func.coalesce(func.sum(duplicates.c.n - 1), 0)
            ).select_from(duplicates)
        )
    ).one()
    rules = [
        (
            "MISSING_SOURCE_ATTRIBUTION",
            "outcome_events",
            "aggregate:missing_channel",
            missing,
            "LOW",
            "COMPLETENESS",
            "Recorded outcome events lack channel attribution.",
        ),
        (
            "DUPLICATE_LEAD",
            "leads",
            "aggregate:duplicate_phone",
            duplicate_groups,
            "HIGH",
            "UNIQUENESS",
            "Active leads share an identical trimmed phone value.",
        ),
        (
            "MISSING_IDENTITY",
            "leads",
            "aggregate:missing_phone",
            lead_count - phones,
            "MEDIUM",
            "COMPLETENESS",
            "Active leads lack a usable phone value.",
        ),
    ]
    now = datetime.now(UTC)
    for kind, table, entity, affected, severity, dimension, description in rules:
        if not affected:
            continue
        key = str(
            uuid.uuid5(
                uuid.NAMESPACE_URL, f"wefylabs:dq:{organization_id}:{kind}:{entity}"
            )
        )
        if await session.get(DataQualityIssue, key) is None:
            session.add(
                DataQualityIssue(
                    id=key,
                    organization_id=organization_id,
                    issue_type=kind,
                    entity_type=table,
                    entity_id=entity,
                    severity=severity,
                    dimension=dimension,
                    description=description,
                    detection_method="FULL_TENANT_AGGREGATE",
                    is_resolved=False,
                    detected_at=now,
                )
            )
    await session.flush()
    quality_where = [DataQualityIssue.organization_id == organization_id]
    total = (
        await session.scalar(
            select(func.count()).select_from(DataQualityIssue).where(*quality_where)
        )
        or 0
    )
    active = quality_where + [
        DataQualityIssue.is_resolved.is_(False),
        DataQualityIssue.status != "IGNORED",
    ]
    severities = dict(
        (
            await session.execute(
                select(DataQualityIssue.severity, func.count())
                .where(*active)
                .group_by(DataQualityIssue.severity)
            )
        ).all()
    )
    recent = (
        (
            await session.execute(
                select(DataQualityIssue)
                .where(*quality_where)
                .order_by(DataQualityIssue.detected_at.desc(), DataQualityIssue.id)
                .limit(25)
            )
        )
        .scalars()
        .all()
    )
    checks = events + lead_count + phones
    failed = missing + (lead_count - phones) + int(duplicate_excess)
    return DataQualityReportResponse(
        overall_quality_score=round(1 - failed / checks, 4) if checks else None,
        total_issues=total,
        unresolved_issues=sum(severities.values()),
        issues_by_severity=severities,
        recent_issues=[
            DataQualityIssueResponse(
                id=i.id,
                organization_id=i.organization_id,
                issue_type=i.issue_type,
                affected_table=i.entity_type,
                affected_record_id=i.entity_id,
                severity=i.severity,
                description=i.description,
                is_resolved=i.is_resolved,
                created_at=i.detected_at,
            )
            for i in recent
        ],
        evaluated_checks=checks,
        failed_checks=failed,
        measurement_method="equally_weighted_source_attribution_phone_presence_and_trimmed_phone_uniqueness",
        check_counts={
            "outcome_events": events,
            "missing_channel_events": missing,
            "active_leads": lead_count,
            "missing_phone_leads": lead_count - phones,
            "duplicate_phone_groups": duplicate_groups,
            "duplicate_phone_excess_records": int(duplicate_excess),
        },
    )


async def summarize_verified_feedback(session, organization_id, as_of=None):
    """Refresh descriptive counts from verified feedback; never train/promote policy."""
    organization_id = await require_organization(session, organization_id)
    _, end = completed_period("DAILY", as_of)
    start = end - timedelta(days=30)
    conditions = [
        LearningEvent.organization_id == organization_id,
        LearningEvent.is_verified.is_(True),
        LearningEvent.verified_by.is_not(None),
        LearningEvent.verified_at < end,
        LearningEvent.occurred_at >= start,
        LearningEvent.occurred_at < end,
    ]
    verified = (
        await session.scalar(
            select(func.count()).select_from(LearningEvent).where(*conditions)
        )
        or 0
    )
    channel_counts = dict(
        (
            await session.execute(
                select(OutcomeEvent.channel, func.count())
                .select_from(LearningEvent)
                .join(
                    OutcomeEvent,
                    (OutcomeEvent.id == LearningEvent.source_event_id)
                    & (OutcomeEvent.organization_id == LearningEvent.organization_id),
                )
                .where(
                    *conditions,
                    LearningEvent.source_table == "outcome_events",
                    OutcomeEvent.channel.is_not(None),
                    func.trim(OutcomeEvent.channel) != "",
                )
                .group_by(OutcomeEvent.channel)
            )
        ).all()
    )
    profile = await session.scalar(
        select(OrganizationLearningProfile).where(
            OrganizationLearningProfile.organization_id == organization_id
        )
    )
    if profile and profile.derived_from_period_end:
        previous_end = profile.derived_from_period_end
        if previous_end.tzinfo is None:
            previous_end = previous_end.replace(tzinfo=UTC)
        if previous_end > end:
            return profile
    if profile is None:
        profile = OrganizationLearningProfile(organization_id=organization_id)
        session.add(profile)
    profile.preferred_channels = {
        "method": "verified_feedback_source_counts",
        "counts": channel_counts,
        "verified_signal_count": verified,
        "linked_signal_count": sum(channel_counts.values()),
        "recommendation_derived": False,
    }
    profile.total_learning_events = verified
    profile.total_outcomes_sampled = (
        await session.scalar(
            select(func.count())
            .select_from(OutcomeEvent)
            .where(
                OutcomeEvent.organization_id == organization_id,
                OutcomeEvent.occurred_at >= start,
                OutcomeEvent.occurred_at < end,
            )
        )
        or 0
    )
    profile.data_coverage_score = (
        Decimal(str(round(sum(channel_counts.values()) / verified, 2)))
        if verified
        else None
    )
    profile.outcome_density_score = None
    profile.learning_loop_maturity = "FOUNDATIONAL" if verified else "INITIAL"
    profile.derived_from_period_start, profile.derived_from_period_end = start, end
    profile.last_computed_at = datetime.now(UTC)
    await session.flush()
    return profile
