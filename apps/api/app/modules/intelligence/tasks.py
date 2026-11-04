"""
Master Build 14 — Asynchronous Intelligence Background Tasks
==============================================================
Celery tasks for:
- Periodic data quality scanning
- Intelligence snapshot generation
- Actionable insight detection
- Async outcome event recording
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from app.celery_app import celery_app
from app.database import AsyncSessionLocal
from app.modules.intelligence.service import IntelligenceService
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)


from app.core.async_runner import run_async as _run_async


async def process_periodic_page(
    mode: str, cursor: str | None, cutoff: datetime, batch_size: int = 25
) -> dict[str, Any]:
    """Bounded tenant page, with one committed transaction per real organization."""
    from app.models.organization import Organization
    from app.modules.intelligence.periodic import (
        OrganizationUnavailable,
        generate_snapshot,
        scan_quality,
        summarize_verified_feedback,
    )
    from sqlalchemy import select

    if mode not in ("quality", "verified_feedback") or not 1 <= batch_size <= 100:
        raise ValueError("Invalid periodic analytics operation or batch size.")
    if cutoff.tzinfo is None or cutoff > datetime.now(UTC):
        raise ValueError("Analytics cutoff must be an elapsed timezone-aware time.")
    async with AsyncSessionLocal() as session:
        stmt = select(Organization.id).where(
            Organization.deleted_at.is_(None), Organization.created_at <= cutoff
        )
        if cursor:
            stmt = stmt.where(Organization.id > uuid.UUID(cursor))
        keys = list(
            (
                await session.execute(
                    stmt.order_by(Organization.id).limit(batch_size + 1)
                )
            )
            .scalars()
            .all()
        )
        processed = []
        for key in keys[:batch_size]:
            organization_id = str(key)
            try:
                if mode == "quality":
                    report = await scan_quality(session, organization_id)
                    evidence = {
                        "evaluated_checks": report.evaluated_checks,
                        "failed_checks": report.failed_checks,
                    }
                else:
                    snapshot = await generate_snapshot(
                        session, organization_id, "DAILY", cutoff
                    )
                    profile = await summarize_verified_feedback(
                        session, organization_id, cutoff
                    )
                    evidence = {
                        "snapshot_id": snapshot.id,
                        "verified_signal_count": profile.total_learning_events,
                        "summary_period_end": profile.derived_from_period_end.isoformat(),
                    }
            except OrganizationUnavailable:
                await session.rollback()
                processed.append(
                    {
                        "organization_id": organization_id,
                        "status": "SKIPPED_REMOVED_ORGANIZATION",
                    }
                )
                continue
            await session.commit()
            processed.append({"organization_id": organization_id, **evidence})
        return {
            "status": "SUCCESS",
            "operation": mode,
            "cutoff": cutoff.isoformat(),
            "processed": processed,
            "next_cursor": str(keys[batch_size - 1])
            if len(keys) > batch_size
            else None,
            "model_trained": False,
            "policy_promoted": False,
        }


def _run_periodic_task(task, mode, cursor=None, cutoff=None, batch_size=25):
    # Freeze the cutoff before retry/pagination so every page uses the same period.
    as_of = datetime.fromisoformat(cutoff) if cutoff else datetime.now(UTC)
    kwargs = {"cursor": cursor, "cutoff": as_of.isoformat(), "batch_size": batch_size}
    try:
        result = _run_async(process_periodic_page(mode, cursor, as_of, batch_size))
        if result["next_cursor"]:
            task.apply_async(
                kwargs={**kwargs, "cursor": result["next_cursor"]},
                queue="analytics_queue",
            )
        result["continuation_scheduled"] = bool(result["next_cursor"])
        return result
    except Exception as exc:  # noqa: BLE001 - Celery boundary retries the frozen page.
        # Committed tenants are safe to replay: snapshots and DQ issue identities
        # are deterministic; verified feedback summaries do not train policy.
        raise task.retry(exc=exc, args=(), kwargs=kwargs, countdown=30)


@celery_app.task(
    name="intelligence.run_data_quality_scan",
    bind=True,
    max_retries=3,
    soft_time_limit=240,
    time_limit=300,
)
def run_data_quality_scan(self, cursor=None, cutoff=None, batch_size=25):
    return _run_periodic_task(self, "quality", cursor, cutoff, batch_size)


@celery_app.task(
    name="intelligence.run_nightly_learning_cycle",
    bind=True,
    max_retries=3,
    soft_time_limit=240,
    time_limit=300,
)
def run_nightly_learning_cycle(self, cursor=None, cutoff=None, batch_size=25):
    """Refresh measured snapshots and verified feedback counts; no model training."""
    return _run_periodic_task(self, "verified_feedback", cursor, cutoff, batch_size)


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    retry_backoff=True,
    autoretry_for=(Exception,),
)
def scan_data_quality_task(self, organization_id: str) -> dict[str, Any]:
    """Runs data quality verification scan for an organization in the background."""
    logger.info(
        f"[CELERY_INTELLIGENCE] Starting data quality scan for org={organization_id}"
    )

    async def _run():
        async with AsyncSessionLocal() as session:
            service = IntelligenceService()
            report = await service.scan_data_quality(session, organization_id)
            await session.commit()
            return {
                "status": "success",
                "organization_id": organization_id,
                "overall_quality_score": report.overall_quality_score,
                "total_issues": report.total_issues,
                "unresolved_issues": report.unresolved_issues,
            }

    try:
        return _run_async(_run())
    except Exception as exc:  # noqa: BLE001 - Celery boundary records and retries failure.
        logger.error(f"[CELERY_INTELLIGENCE] Data quality scan failed: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=60,
    retry_backoff=True,
    autoretry_for=(Exception,),
)
def generate_intelligence_snapshot_task(
    self, organization_id: str, period_type: str = "DAILY"
) -> dict[str, Any]:
    """Computes and persists an immutable intelligence snapshot."""
    logger.info(
        f"[CELERY_INTELLIGENCE] Generating snapshot ({period_type}) for org={organization_id}"
    )

    async def _run():
        async with AsyncSessionLocal() as session:
            service = IntelligenceService()
            snapshot = await service.generate_intelligence_snapshot(
                session, organization_id, period_type
            )
            await session.commit()
            return {
                "status": "success",
                "snapshot_id": snapshot.id,
                "organization_id": organization_id,
                "period_type": period_type,
                "computed_at": snapshot.computed_at.isoformat(),
            }

    try:
        return _run_async(_run())
    except Exception as exc:  # noqa: BLE001 - Celery boundary records and retries failure.
        logger.error(f"[CELERY_INTELLIGENCE] Snapshot generation failed: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    retry_backoff=True,
    autoretry_for=(Exception,),
)
def generate_actionable_insights_task(self, organization_id: str) -> dict[str, Any]:
    """Evaluates telemetry and creates actionable insight records."""
    logger.info(f"[CELERY_INTELLIGENCE] Generating insights for org={organization_id}")

    async def _run():
        async with AsyncSessionLocal() as session:
            service = IntelligenceService()
            insights = await service.generate_actionable_insights(
                session, organization_id
            )
            await session.commit()
            return {
                "status": "success",
                "organization_id": organization_id,
                "insights_generated_count": len(insights),
            }

    try:
        return _run_async(_run())
    except Exception as exc:  # noqa: BLE001 - Celery boundary records and retries failure.
        logger.error(f"[CELERY_INTELLIGENCE] Insight generation failed: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    max_retries=2,
    default_retry_delay=60,
    retry_backoff=True,
    name="intelligence.advance_policy_rollouts",
)
def advance_policy_rollouts_task(self) -> dict[str, Any]:
    """
    Sprint 1F — Progressive Rollout Controller.

    Scans all active AdaptivePolicyRollout records and advances traffic_pct
    by increment_pct for each rollout that:
      - is not emergency_paused
      - is not is_rolled_back
      - has waited at least increment_interval_hours since last_increment_at
      - passes guardrail checks (sample size)

    Scheduled: every 1 hour at minute 30.

    Sprint 1F Gate: G-02
    """
    logger.info(
        "[CELERY_INTELLIGENCE] [Sprint 1F] Starting policy rollout advancement scan."
    )

    async def _run():
        from app.models.intelligence_models import (
            AdaptivePolicyRollout,
        )
        from app.modules.intelligence.adaptive_policy_service import (
            AdaptivePolicyService,
        )
        from sqlalchemy import select

        adaptive_service = AdaptivePolicyService()
        advanced_count = 0
        skipped_count = 0
        error_count = 0

        async with AsyncSessionLocal() as session:
            # Find all active, non-paused, non-rolled-back rollouts
            q = select(AdaptivePolicyRollout).where(
                AdaptivePolicyRollout.is_rolled_back.is_(False)
            )
            rollouts = list((await session.execute(q)).scalars().all())

            for rollout in rollouts:
                if rollout.emergency_pause:
                    skipped_count += 1
                    continue
                if rollout.fully_deployed_at is not None:
                    skipped_count += 1
                    continue

                try:
                    updated = await adaptive_service.advance_rollout(
                        session=session,
                        policy_entry_id=rollout.policy_entry_id,
                        org_id=rollout.organization_id,
                    )
                    if updated and updated.traffic_pct != rollout.traffic_pct:
                        advanced_count += 1
                    else:
                        skipped_count += 1
                except (SQLAlchemyError, ValueError) as exc:
                    logger.error(
                        f"[CELERY_INTELLIGENCE] Rollout advance failed for "
                        f"policy={rollout.policy_entry_id}: {exc}"
                    )
                    error_count += 1

            await session.commit()

        logger.info(
            f"[CELERY_INTELLIGENCE] Rollout advancement complete: "
            f"advanced={advanced_count} skipped={skipped_count} errors={error_count}"
        )
        return {
            "status": "partial" if error_count else "success",
            "advanced_count": advanced_count,
            "skipped_count": skipped_count,
            "error_count": error_count,
        }

    try:
        return _run_async(_run())
    except Exception as exc:  # noqa: BLE001 - Celery boundary records and retries failure.
        logger.error(f"[CELERY_INTELLIGENCE] Policy rollout advancement failed: {exc}")
        raise self.retry(exc=exc)
