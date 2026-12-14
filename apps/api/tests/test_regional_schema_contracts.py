"""Real ORM persistence checks for the retained regional configuration schema.

The PostgreSQL lane copies a verified migrated disposable rehearsal database.
It never creates ORM tables, connects to a hosted target or changes its source.
"""
import asyncio
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base
from app.models.organization import Organization
from app.models.global_models import (
    Country, DataResidencyPolicy, Market, MarketConfiguration, MarketFeatureFlag,
    RegionalPipeline, RegionalPipelineStage,
)
from app.modules.global_.data_residency.region_router import TenantRegionResolver
from app.modules.global_.feature_flags.market_flag_service import MarketFlagService
from app.modules.global_.pipelines.regional_pipeline_service import RegionalPipelineService


@pytest.fixture(scope="session")
def regional_postgres_clone():
    if os.environ.get("V6_LOCAL_POSTGRES_ALLOWED") != "1":
        pytest.skip("requires guarded owned local PostgreSQL and a completed synthetic migration rehearsal")
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root / "scripts/research/v6_schema"))
    from inspect_schema import owned_runtime
    from local_services import LABEL

    runtime = owned_runtime()
    evidence = root / "docs/neon/evidence"
    label = "v12-rehearsal"
    allocation = json.loads((evidence / (label + "-allocation.json")).read_text(encoding="utf-8"))
    result = json.loads((evidence / (label + "-result.json")).read_text(encoding="utf-8"))
    process = json.loads((evidence / (label + "-process.json")).read_text(encoding="utf-8"))
    source = allocation["database"]
    expected_marker = "wefylabs-neon-synthetic:" + LABEL + ":" + source
    assert re.fullmatch(r"neon_rehearsal_[0-9a-f]{32}", source)
    assert allocation["marker"] == expected_marker
    assert result["status"] == "PASS" and result["source_database"] == source
    assert result["all_table_row_counts_and_hashes_match"]
    assert process["exit_code"] == 0 and process["owned_process_cleanup_verified"]
    assert not process["parent_timed_out"]

    run_id = uuid4().hex
    database = "neon_regional_" + run_id
    marker = "wefylabs-v7-regional:" + LABEL + ":" + run_id
    base = urlsplit(runtime["database_url"].replace("postgresql+asyncpg://", "postgresql://"))
    assert base.hostname == "127.0.0.1" and base.path == "/wefylabs_v6"

    async def allocate():
        import asyncpg
        admin = await asyncpg.connect(urlunsplit(base), timeout=10, command_timeout=60)
        try:
            actual = await admin.fetchval(
                "SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=$1", source)
            assert actual == expected_marker, "Source rehearsal identity mismatch"
            assert not await admin.fetchval(
                "SELECT EXISTS(SELECT 1 FROM pg_stat_activity WHERE datname=$1)", source), "Source rehearsal still in use"
            await admin.execute(f'CREATE DATABASE "{database}" TEMPLATE "{source}"')
            await admin.execute(f'COMMENT ON DATABASE "{database}" IS \'{marker}\'')
        finally:
            await admin.close()
        connection = await asyncpg.connect(urlunsplit(base._replace(path="/" + database)), timeout=10)
        try:
            assert await connection.fetchval(
                "SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()") == marker
            assert await connection.fetchval("SELECT version_num FROM alembic_version") == result["migration_head"]
            # These tests deliberately count whole regional tables. Refuse an
            # unsuitable template instead of deleting or replacing any fixture.
            for table in ("data_residency_policies", "regional_pipelines", "regional_pipeline_stages", "market_feature_flags"):
                assert await connection.fetchval(f'SELECT count(*) FROM "{table}"') == 0
        finally:
            await connection.close()

    asyncio.run(allocate())
    (evidence / ("v7-regional-postgres-clone-" + run_id + ".json")).write_text(json.dumps({
        "source_database": source, "database": database, "marker": marker,
        "source_migration_head": result["migration_head"],
        "scope": "New retained owned local clone of actual migrated schema; per-test outer rollback; no source writes or create_all",
    }, indent=2), encoding="utf-8")
    return urlunsplit(base._replace(scheme="postgresql+asyncpg", path="/" + database))


@pytest.fixture(params=["sqlite", "postgresql"])
def regional_target(request):
    # Resolve the session clone before entering the per-test asyncio loop.
    if request.param == "postgresql":
        return request.getfixturevalue("regional_postgres_clone")
    return None


@pytest_asyncio.fixture
async def regional_db(regional_target):
    if regional_target is not None:
        engine = create_async_engine(regional_target, hide_parameters=True)
        try:
            async with engine.connect() as connection:
                outer = await connection.begin()
                before = await connection.scalar(text("SELECT count(*) FROM organizations"))
                try:
                    async with AsyncSession(bind=connection, expire_on_commit=False,
                                            join_transaction_mode="create_savepoint") as session:
                        yield session
                finally:
                    await outer.rollback()
                assert await connection.scalar(text("SELECT count(*) FROM organizations")) == before
        finally:
            await engine.dispose()
        return
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    tables = [model.__table__ for model in (
        Organization, Country, Market, MarketConfiguration, DataResidencyPolicy,
        RegionalPipeline, RegionalPipelineStage, MarketFeatureFlag,
    )]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            yield session
    finally:
        await engine.dispose()


async def organization(db):
    org = Organization(name="Synthetic regional contract", slug=uuid4().hex)
    db.add(org)
    await db.flush()
    return org.id


async def pipeline(db, org_id):
    row = RegionalPipeline(
        organization_id=org_id, name="Synthetic pipeline", slug=uuid4().hex,
        is_default=True, is_active=True,
    )
    db.add(row)
    await db.flush()
    return row


@pytest.mark.asyncio
async def test_residency_uses_canonical_regions_and_retained_policy_controls(regional_db):
    db = regional_db
    org_id = await organization(db)
    row = DataResidencyPolicy(
        organization_id=org_id, policy_key="synthetic-residency",
        primary_region="EUROPE", backup_region="INDIA",
        allowed_processing_regions=["EUROPE"], requires_encryption=False,
        is_active=True,
    )
    db.add(row)
    await db.commit()
    db.expunge_all()
    resolved = await TenantRegionResolver(db).resolve(str(org_id), "IN")
    assert resolved.primary_region == "EUROPE"
    assert resolved.backup_region == "INDIA"
    assert resolved.allowed_processing_regions == ["EUROPE"]
    assert resolved.pii_encryption_required is False
    assert resolved.resolved_from == "policy"
    assert resolved.policy_id == str(row.id)


@pytest.mark.asyncio
async def test_inactive_and_other_tenant_residency_policies_are_not_selected(regional_db):
    db = regional_db
    org_id, other_id = await organization(db), await organization(db)
    db.add_all([
        DataResidencyPolicy(organization_id=org_id, policy_key="inactive",
                            primary_region="EUROPE", is_active=False),
        DataResidencyPolicy(organization_id=other_id, policy_key="other",
                            primary_region="NORTH_AMERICA", is_active=True),
    ])
    await db.commit()
    resolver = TenantRegionResolver(db)
    assert (await resolver.resolve(str(org_id), "IN")).primary_region == "INDIA"
    assert (await resolver.resolve(str(org_id), "AE")).primary_region == "MIDDLE_EAST"
    assert (await resolver.resolve(str(org_id))).resolved_from == "system_default"


@pytest.mark.asyncio
async def test_pipeline_order_labels_and_both_terminal_representations(regional_db):
    db = regional_db
    org_id = await organization(db)
    row = await pipeline(db, org_id)
    db.add_all([
        RegionalPipelineStage(pipeline_id=row.id, stage_key="new", stage_label="New",
                              order_index=0, allowed_next_stage_keys=["won"]),
        # Historical rows retain these booleans while 0053 supplied stage_type=open.
        RegionalPipelineStage(pipeline_id=row.id, stage_key="won", stage_label="Won",
                              order_index=2, is_terminal=True, is_won=True, stage_type="open"),
        RegionalPipelineStage(pipeline_id=row.id, stage_key="lost", stage_label="Lost",
                              order_index=1, stage_type="closed_lost"),
    ])
    await db.commit()
    db.expunge_all()
    service = RegionalPipelineService(db)
    stages = await service.get_pipeline_stages(pipeline_id=str(row.id), organization_id=str(org_id))
    assert [stage.stage_key for stage in stages] == ["new", "lost", "won"]
    assert [stage.label for stage in stages] == ["New", "Lost", "Won"]
    assert stages[0].allowed_next_stages == ["won"]
    assert stages[1].is_terminal and not stages[1].is_won
    assert stages[2].is_terminal and stages[2].is_won
    assert (await service.validate_transition("won", "new", pipeline_id=str(row.id),
                                               organization_id=str(org_id))).blocked_reason == "TERMINAL_STAGE"


@pytest.mark.asyncio
async def test_pipeline_scope_is_enforced_before_and_after_cache_population(regional_db):
    db = regional_db
    org_id, other_id = await organization(db), await organization(db)
    row = await pipeline(db, org_id)
    db.add(RegionalPipelineStage(pipeline_id=row.id, stage_key="private", stage_label="Private",
                                order_index=0))
    await db.commit()
    service = RegionalPipelineService(db)
    assert await service.get_default_pipeline() is None
    assert await service.get_pipeline_stages(pipeline_id=str(row.id)) == []
    assert await service.get_pipeline_stages(pipeline_id=str(row.id), organization_id=str(org_id))
    assert await service.get_pipeline_stages(pipeline_id=str(row.id), organization_id=str(other_id)) == []
    assert await service.get_pipeline_stages(pipeline_id=str(row.id), organization_id=str(org_id),
                                             market_id=str(uuid4())) == []


@pytest.mark.asyncio
async def test_flag_config_persists_and_unbound_read_cannot_select_another_tenant(regional_db):
    db = regional_db
    org_id, other_id = await organization(db), await organization(db)
    service = MarketFlagService(db)
    await service.set_flag("synthetic.contract", True, organization_id=str(org_id),
                           config_json={"owner": "alpha"})
    await db.commit()
    db.expunge_all()
    service = MarketFlagService(db)
    assert await service.get_config("synthetic.contract") is None
    assert await service.get_config("synthetic.contract", organization_id=str(other_id)) is None
    assert await service.get_config("synthetic.contract", organization_id=str(org_id)) == {"owner": "alpha"}
    await service.set_flag("synthetic.contract", True, organization_id=str(org_id),
                           config_json={"owner": "updated"})
    await db.commit()
    db.expunge_all()
    assert await MarketFlagService(db).get_config("synthetic.contract", organization_id=str(org_id)) == {"owner": "updated"}


@pytest.mark.asyncio
async def test_flag_rollout_cache_keeps_user_assignments_separate(regional_db):
    db = regional_db
    org_id = await organization(db)
    flag = MarketFeatureFlag(organization_id=org_id, flag_key="synthetic.rollout",
                             is_enabled=True, rollout_percentage=50)
    db.add(flag)
    await db.commit()
    users = {enabled: next(str(index) for index in range(100)
                           if MarketFlagService._apply_rollout(flag, str(index)) is enabled)
             for enabled in (True, False)}
    service = MarketFlagService(db)
    assert await service.is_enabled(flag.flag_key, organization_id=str(org_id), user_id=users[True]) is True
    assert await service.is_enabled(flag.flag_key, organization_id=str(org_id), user_id=users[False]) is False


@pytest.mark.asyncio
async def test_pipeline_seed_requires_org_and_uses_its_enabled_configured_market(regional_db):
    db = regional_db
    org_id = await organization(db)
    country = Country(
        iso_alpha2="IN", iso_alpha3="IND", numeric_code="356", name="Synthetic India",
        native_name="Synthetic India", default_currency_code="INR",
        default_timezone="Asia/Kolkata", default_language_code="en", phone_country_code="+91",
        is_enabled=True,
    )
    db.add(country)
    await db.flush()
    configured = Market(country_id=country.id, name="Configured", slug=uuid4().hex,
                        display_name="Configured", timezone="Asia/Kolkata", currency_code="INR",
                        is_enabled=True)
    unconfigured = Market(country_id=country.id, name="Other", slug=uuid4().hex,
                          display_name="Other", timezone="Asia/Kolkata", currency_code="INR",
                          is_enabled=True)
    db.add_all([configured, unconfigured])
    await db.flush()
    db.add(MarketConfiguration(organization_id=org_id, market_id=configured.id, is_enabled=True))
    await db.commit()
    service = RegionalPipelineService(db)
    with pytest.raises(ValueError, match="organization_id"):
        await service.seed_default_pipelines()
    await service.seed_default_pipelines(organization_id=str(org_id))
    await service.seed_default_pipelines(organization_id=str(org_id))
    await db.commit()
    assert await db.scalar(select(func.count()).select_from(RegionalPipeline)) == 1
    assert await db.scalar(select(func.count()).select_from(RegionalPipelineStage)) == 8
    row = await db.scalar(select(RegionalPipeline))
    assert row.organization_id == org_id and row.market_id == configured.id
    stages = await service.get_pipeline_stages(pipeline_id=str(row.id), organization_id=str(org_id))
    assert {stage.stage_key for stage in stages if stage.is_terminal} == {"won", "lost", "disqualified"}
