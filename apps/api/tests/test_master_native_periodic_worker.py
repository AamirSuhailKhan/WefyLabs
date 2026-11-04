"""Opt-in local Celery worker proof, isolated by queue and a checked UUID fence."""

import asyncio
import json
import os
import subprocess
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import pytest
from app.celery_app import celery_app
from app.config import settings
from app.models.broker import Broker
from app.models.intelligence_models import (
    DataQualityIssue,
    IntelligenceSnapshot,
    LearningEvent,
    OrganizationLearningProfile,
    OutcomeEvent,
)
from app.models.lead import Lead
from app.models.organization import Organization
from sqlalchemy import delete, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool


@pytest.mark.asyncio
async def test_real_periodic_worker_replays_one_snapshot_profile_and_issue():
    target = make_url(settings.DATABASE_URL)
    broker_target = urlsplit(celery_app.conf.broker_url)
    if (
        os.getenv("MASTER_PERIODIC_WORKER_VERIFICATION") != "1"
        or target.host not in ("127.0.0.1", "localhost")
        or target.port != 55432
        or target.database != "wefylabs_master_test"
    ):
        pytest.skip(
            "Requires explicitly isolated local PostgreSQL and dedicated worker queue"
        )
    assert (
        broker_target.hostname in ("127.0.0.1", "localhost")
        and broker_target.port == 56379
    )
    assert broker_target.path == "/15"
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    fence = uuid.UUID("ffffffff-ffff-ffff-ffff-fffffffffffc")
    org_id = uuid.UUID("ffffffff-ffff-ffff-ffff-fffffffffffe")
    broker_id, lead_id = uuid.uuid4(), uuid.uuid4()
    created = False
    completed = False
    try:
        async with factory() as db:
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(Organization)
                    .where(Organization.id > fence)
                )
                == 0
            )
            db.add_all(
                [
                    Organization(
                        id=org_id,
                        name="Synthetic periodic worker tenant",
                        slug="master-periodic-worker",
                    ),
                    Broker(
                        id=broker_id,
                        name="Synthetic periodic owner",
                        email=broker_id.hex + "@example.com",
                    ),
                ]
            )
            await db.flush()
            db.add(
                Lead(
                    id=lead_id,
                    broker_id=broker_id,
                    organization_id=org_id,
                    name="Synthetic periodic lead",
                    phone="+971501234569",
                    status="active",
                )
            )
            previous_day = datetime.now(UTC).replace(
                hour=0, minute=0, second=0, microsecond=0
            ) - timedelta(hours=1)
            source = OutcomeEvent(
                organization_id=str(org_id),
                entity_type="LEAD",
                entity_id=str(lead_id),
                event_type="LEAD_CREATED",
                channel="web",
                actor_type="HUMAN",
                source_system="synthetic_test",
                occurred_at=previous_day,
            )
            db.add(source)
            await db.flush()
            db.add_all(
                [
                    OutcomeEvent(
                        organization_id=str(org_id),
                        entity_type="LEAD",
                        entity_id=str(lead_id),
                        event_type="LEAD_QUALIFIED",
                        channel=None,
                        actor_type="HUMAN",
                        source_system="synthetic_test",
                        occurred_at=previous_day,
                    ),
                    LearningEvent(
                        organization_id=str(org_id),
                        event_type="LEARNING_SIGNAL",
                        signal_type="HUMAN_ACCEPT",
                        source_event_id=source.id,
                        source_table="outcome_events",
                        entity_type="LEAD",
                        entity_id=str(lead_id),
                        actor_type="HUMAN",
                        is_verified=True,
                        verified_by=str(broker_id),
                        verified_at=previous_day + timedelta(minutes=1),
                        occurred_at=previous_day,
                    ),
                ]
            )
            await db.commit()
            created = True
        cutoff = datetime.now(UTC).isoformat()
        evidence = []
        for task in [
            "intelligence.run_nightly_learning_cycle",
            "intelligence.run_nightly_learning_cycle",
            "intelligence.run_data_quality_scan",
            "intelligence.run_data_quality_scan",
        ]:
            result = celery_app.send_task(
                task,
                kwargs={"cursor": str(fence), "cutoff": cutoff, "batch_size": 1},
                queue="master_periodic_verification",
            )
            payload = await asyncio.to_thread(result.get, timeout=90, interval=0.25)
            assert (
                payload["status"] == "SUCCESS" and not payload["continuation_scheduled"]
            )
            assert not payload["model_trained"] and not payload["policy_promoted"]
            assert len(payload["processed"]) == 1 and payload["processed"][0][
                "organization_id"
            ] == str(org_id)
            evidence.append({"task_id": result.id, "task": task, "result": payload})
        assert (
            evidence[0]["result"]["processed"][0]["snapshot_id"]
            == evidence[1]["result"]["processed"][0]["snapshot_id"]
        )
        sql = f"""SELECT json_build_object(
            'snapshots',(SELECT count(*) FROM intelligence_snapshots WHERE organization_id='{org_id}'),
            'profiles',(SELECT count(*) FROM organization_learning_profiles WHERE organization_id='{org_id}'),
            'verified_signals',(SELECT total_learning_events FROM organization_learning_profiles WHERE organization_id='{org_id}'),
            'quality_issues',(SELECT count(*) FROM data_quality_issues WHERE organization_id='{org_id}'),
            'source_events',(SELECT source_event_count FROM intelligence_snapshots WHERE organization_id='{org_id}')
        );"""
        result = await asyncio.to_thread(
            subprocess.run,
            [
                "docker",
                "exec",
                "wefylabs-master-postgres",
                "psql",
                "-U",
                "wefylabs_test",
                "-d",
                "wefylabs_master_test",
                "-Atc",
                sql,
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        proof = json.loads(result.stdout)
        assert proof == {
            "snapshots": 1,
            "profiles": 1,
            "verified_signals": 1,
            "quality_issues": 1,
            "source_events": 2,
        }
        print(
            "Actual Celery task evidence: "
            + json.dumps({"tasks": evidence, "independent_psql": proof}, sort_keys=True)
        )
        completed = True
    finally:
        if created and completed:
            async with factory() as cleanup:
                for model in [
                    IntelligenceSnapshot,
                    OrganizationLearningProfile,
                    DataQualityIssue,
                    LearningEvent,
                    OutcomeEvent,
                ]:
                    await cleanup.execute(
                        delete(model).where(model.organization_id == str(org_id))
                    )
                await cleanup.execute(delete(Lead).where(Lead.id == lead_id))
                await cleanup.execute(delete(Broker).where(Broker.id == broker_id))
                await cleanup.execute(
                    delete(Organization).where(Organization.id == org_id)
                )
                await cleanup.commit()
        await engine.dispose()
