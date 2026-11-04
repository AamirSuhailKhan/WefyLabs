"""Factual period analytics, retry identities and real tenant pagination."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from app.models.intelligence_models import (
    DataQualityIssue,
    IntelligenceSnapshot,
    LearningEvent,
    OutcomeEvent,
)
from app.models.organization import Organization
from app.modules.intelligence.dto import (
    IntelligenceSnapshotResponse,
    OrganizationLearningProfileResponse,
)
from app.modules.intelligence.periodic import (
    completed_period,
    generate_snapshot,
    scan_quality,
    summarize_verified_feedback,
)
from sqlalchemy import func, select

from tests.test_master_delivery_replay import fixture


def analytics_app(session_factory, broker, organization_id):
    from app.database import get_db
    from app.dependencies import get_current_broker
    from app.modules.intelligence.router import router
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    async def get_session():
        async with session_factory() as session:
            yield session

    async def get_owner():
        return SimpleNamespace(id=broker.id, organization_id=str(organization_id))

    app.dependency_overrides[get_db] = get_session
    app.dependency_overrides[get_current_broker] = get_owner
    return app


CUTOFF = datetime(2026, 10, 31, 12, tzinfo=UTC)
START, END = completed_period("DAILY", CUTOFF)


def outcome(
    org,
    event_type,
    entity_id=None,
    channel="email",
    currency="INR",
    revenue=None,
    occurred_at=None,
):
    return OutcomeEvent(
        organization_id=str(org.id),
        event_type=event_type,
        entity_type="LEAD",
        entity_id=entity_id or str(uuid.uuid4()),
        channel=channel,
        source_system="synthetic_test",
        actor_type="HUMAN",
        currency=currency,
        revenue_impact=revenue,
        occurred_at=occurred_at or START + timedelta(hours=12),
    )


def test_completed_utc_periods_are_stable_and_validate_timezone_and_kind():
    assert completed_period("DAILY", CUTOFF) == (
        datetime(2026, 10, 30, tzinfo=UTC),
        datetime(2026, 10, 31, tzinfo=UTC),
    )
    assert completed_period("WEEKLY", CUTOFF) == (
        datetime(2026, 10, 19, tzinfo=UTC),
        datetime(2026, 10, 26, tzinfo=UTC),
    )
    assert completed_period("MONTHLY", CUTOFF) == (
        datetime(2026, 9, 1, tzinfo=UTC),
        datetime(2026, 10, 1, tzinfo=UTC),
    )
    with pytest.raises(ValueError):
        completed_period("DAILY", CUTOFF.replace(tzinfo=None))
    with pytest.raises(ValueError):
        completed_period("UNSUPPORTED", CUTOFF)


@pytest.mark.asyncio
async def test_snapshot_counts_unique_entities_actual_channels_and_separate_currencies(
    db_session,
):
    org, _, lead, _ = await fixture(db_session)
    other = Organization(
        name="Synthetic other analytics tenant", slug="other-intel-" + uuid.uuid4().hex
    )
    db_session.add(other)
    await db_session.flush()
    db_session.add_all(
        [
            outcome(org, "LEAD_CREATED", str(lead.id)),
            outcome(org, "LEAD_QUALIFIED", str(lead.id), channel="web"),
            outcome(org, "REVENUE_REALIZED", str(lead.id), revenue=Decimal("100.00")),
            outcome(
                org,
                "REVENUE_REALIZED",
                str(lead.id),
                channel=None,
                currency="AED",
                revenue=Decimal("50.00"),
            ),
            outcome(other, "LEAD_CREATED"),
            outcome(org, "LEAD_CREATED", occurred_at=END),
            outcome(org, "LEAD_CREATED", occurred_at=START - timedelta(seconds=1)),
        ]
    )
    await db_session.commit()
    first = await generate_snapshot(db_session, str(org.id), as_of=CUTOFF)
    await db_session.commit()
    second = await generate_snapshot(
        db_session, str(org.id), as_of=CUTOFF + timedelta(hours=1)
    )
    assert first.id == second.id and first.source_event_count == 4
    assert first.funnel_metrics["total_leads"] == 1
    assert first.channel_metrics == {"email": 2, "web": 1, "unattributed": 1}
    assert {
        k: Decimal(v) for k, v in first.revenue_metrics["totals_by_currency"].items()
    } == {"INR": Decimal(100), "AED": Decimal(50)}
    assert (
        "total_revenue" not in first.revenue_metrics
        and first.data_quality_metrics["score"] == 0.75
    )
    response = IntelligenceSnapshotResponse.model_validate(first)
    assert response.trend_direction is None and response.anomaly_count is None
    assert (
        await db_session.scalar(select(func.count()).select_from(IntelligenceSnapshot))
        == 1
    )


@pytest.mark.asyncio
async def test_quality_measures_all_events_without_repeated_issue_rows_or_score_floor(
    db_session,
):
    org, _, _, _ = await fixture(db_session)
    db_session.add_all([outcome(org, "LEAD_CREATED", channel=None) for _ in range(35)])
    await db_session.commit()
    first = await scan_quality(db_session, str(org.id))
    await db_session.commit()
    second = await scan_quality(db_session, str(org.id))
    assert (
        first.check_counts["missing_channel_events"]
        == second.check_counts["missing_channel_events"]
        == 35
    )
    assert first.failed_checks == 35 and first.evaluated_checks == 37
    assert first.overall_quality_score == round(2 / 37, 4)
    assert first.total_issues == second.total_issues == 1
    assert first.recent_issues[0].id == second.recent_issues[0].id
    assert (
        await db_session.scalar(select(func.count()).select_from(DataQualityIssue)) == 1
    )


@pytest.mark.asyncio
async def test_no_data_has_unknown_quality_and_no_invented_channel_or_trend(db_session):
    org = Organization(
        name="Synthetic empty analytics tenant", slug="empty-intel-" + uuid.uuid4().hex
    )
    db_session.add(org)
    await db_session.commit()
    report = await scan_quality(db_session, str(org.id))
    snapshot = await generate_snapshot(db_session, str(org.id), as_of=CUTOFF)
    assert report.evaluated_checks == 0 and report.overall_quality_score is None
    assert (
        snapshot.channel_metrics == {}
        and snapshot.data_quality_metrics["score"] is None
    )
    assert snapshot.trend_direction is None


@pytest.mark.asyncio
async def test_feedback_summary_uses_verified_tenant_sources_and_remains_descriptive(
    db_session,
):
    org, _, _, _ = await fixture(db_session)
    source = outcome(org, "LEAD_QUALIFIED", channel="email")
    db_session.add(source)
    await db_session.flush()
    for verified in (True, False):
        db_session.add(
            LearningEvent(
                organization_id=str(org.id),
                event_type="LEARNING_SIGNAL",
                signal_type="HUMAN_ACCEPT",
                source_event_id=source.id,
                source_table="outcome_events",
                entity_type="LEAD",
                entity_id=source.entity_id,
                actor_type="HUMAN",
                is_verified=verified,
                verified_by=str(uuid.uuid4()) if verified else None,
                verified_at=START + timedelta(hours=13) if verified else None,
                occurred_at=START + timedelta(hours=12),
            )
        )
    await db_session.commit()
    first = await summarize_verified_feedback(db_session, str(org.id), CUTOFF)
    await db_session.commit()
    repeat = await summarize_verified_feedback(db_session, str(org.id), CUTOFF)
    assert first.id == repeat.id and first.total_learning_events == 1
    assert first.preferred_channels["counts"] == {"email": 1}
    assert first.preferred_channels["recommendation_derived"] is False
    assert (
        OrganizationLearningProfileResponse.model_validate(first).outcome_density_score
        is None
    )
    latest = await summarize_verified_feedback(
        db_session, str(org.id), CUTOFF + timedelta(days=1)
    )
    latest_end = latest.derived_from_period_end
    old_retry = await summarize_verified_feedback(db_session, str(org.id), CUTOFF)
    assert old_retry.derived_from_period_end == latest_end


@pytest.mark.asyncio
async def test_periodic_pages_cover_each_real_tenant_once_and_exclude_deleted(
    db_session, monkeypatch
):
    from app.modules.intelligence import tasks

    class Context:
        async def __aenter__(self):
            return db_session

        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr(tasks, "AsyncSessionLocal", lambda: Context())
    ids = []
    now = datetime.now(UTC)
    for n in range(4):
        org = Organization(
            name="Synthetic paginated tenant",
            slug="page-" + uuid.uuid4().hex,
            created_at=now - timedelta(days=2),
        )
        if n == 3:
            org.deleted_at = now
        db_session.add(org)
        await db_session.flush()
        if n < 3:
            ids.append(str(org.id))
    await db_session.commit()
    first = await tasks.process_periodic_page("quality", None, now, 2)
    second = await tasks.process_periodic_page("quality", first["next_cursor"], now, 2)
    seen = [
        item["organization_id"] for item in first["processed"] + second["processed"]
    ]
    assert len(seen) == 3 and set(seen) == set(ids) and second["next_cursor"] is None
    assert not first["model_trained"] and not first["policy_promoted"]
    assert tasks.run_data_quality_scan.name == "intelligence.run_data_quality_scan"
    assert (
        tasks.run_nightly_learning_cycle.name
        == "intelligence.run_nightly_learning_cycle"
    )


@pytest.mark.asyncio
async def test_snapshot_quality_and_profile_http_contracts_commit_before_return(
    db_session,
):
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy.ext.asyncio import async_sessionmaker

    org, broker, _, _ = await fixture(db_session)
    factory = async_sessionmaker(db_session.bind, expire_on_commit=False)
    app = analytics_app(factory, broker, org.id)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        first = await client.post("/api/v1/intelligence/snapshots/generate")
        assert first.status_code == 200, first.text
        repeat = await client.post("/api/v1/intelligence/snapshots/generate")
        assert repeat.status_code == 200 and repeat.json()["id"] == first.json()["id"]
        assert (
            first.json()["anomaly_count"] is None
            and first.json()["trend_direction"] is None
        )
        report = await client.get("/api/v1/intelligence/data-quality/report")
        assert report.status_code == 200 and report.json()["evaluated_checks"] == 2
        profile = await client.get("/api/v1/intelligence/learning/profile")
        assert profile.status_code == 200, profile.text
        assert profile.json()["data_coverage_score"] is None
    async with factory() as independent:
        assert (
            await independent.scalar(
                select(func.count())
                .select_from(IntelligenceSnapshot)
                .where(IntelligenceSnapshot.organization_id == str(org.id))
            )
            == 1
        )
        from app.models.intelligence_models import OrganizationLearningProfile

        assert (
            await independent.scalar(
                select(func.count())
                .select_from(OrganizationLearningProfile)
                .where(OrganizationLearningProfile.organization_id == str(org.id))
            )
            == 1
        )
