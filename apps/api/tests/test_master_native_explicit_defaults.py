"""Native insert semantics, with every fixture and DDL change rolled back."""

import importlib.util
import uuid
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from app.config import settings
from app.models.global_models import ProviderConfiguration
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from tests.master_native_fixture import is_master_postgres_fixture
from tests.test_master_delivery_replay import fixture


@pytest.mark.asyncio
async def test_native_default_upgrade_does_not_invent_measurements_or_consent():
    target = make_url(settings.DATABASE_URL)
    if not is_master_postgres_fixture(target):
        pytest.skip("Requires explicitly isolated local PostgreSQL fixture")
    spec = importlib.util.spec_from_file_location(
        "isolated_0058_" + uuid.uuid4().hex,
        Path(__file__).resolve().parents[1]
        / "alembic/versions/0058_explicit_schema_defaults.py",
    )
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            try:
                head = await connection.scalar(
                    text("SELECT version_num FROM alembic_version")
                )
                if head not in (
                    "0057_runtime_index_coverage",
                    "0058_explicit_schema_defaults",
                ):
                    pytest.skip("Requires reviewed 0057/0058 schema baseline")

                def upgrade(sync):
                    migration.op = Operations(MigrationContext.configure(sync))
                    migration.upgrade()

                # No earlier change may apply if any later default has drifted.
                async with connection.begin_nested() as savepoint:
                    await connection.execute(
                        text(
                            "ALTER TABLE provider_health ALTER COLUMN status SET DEFAULT 'CUSTOM_REVIEW_REQUIRED'"
                        )
                    )
                    first = migration.DEFAULTS[0]
                    before = await connection.run_sync(
                        lambda sync: migration._default(sync, first)
                    )
                    with pytest.raises(RuntimeError, match="Unreviewed default"):
                        await connection.run_sync(upgrade)
                    assert (
                        await connection.run_sync(
                            lambda sync: migration._default(sync, first)
                        )
                        == before
                    )
                    await savepoint.rollback()
                await connection.run_sync(upgrade)
                await connection.run_sync(upgrade)
                for row in migration.DEFAULTS:
                    current = await connection.run_sync(
                        lambda sync, row=row: migration._default(sync, row)
                    )
                    assert migration._matches(current, row["new"])

                async with AsyncSession(
                    connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                ) as db:
                    org, _, lead, _ = await fixture(db)
                    provider = ProviderConfiguration(
                        organization_id=org.id,
                        provider_type="EMAIL",
                        provider_code="synthetic_no_network",
                        is_active=False,
                    )
                    db.add(provider)
                    await db.flush()
                    row = (
                        await db.execute(
                            text("""INSERT INTO provider_health (id,provider_config_id,error_count_1h,success_count_1h)
                        VALUES (:id,:provider,0,0) RETURNING status,last_checked_at,created_at,updated_at"""),
                            {"id": uuid.uuid4(), "provider": provider.id},
                        )
                    ).one()
                    assert row.status == "UNKNOWN" and row.last_checked_at is None
                    assert row.created_at is not None and row.updated_at is not None
                    # GRANTED without an explicit purpose must never become marketing consent.
                    with pytest.raises(IntegrityError, match="purpose"):
                        async with db.begin_nested():
                            await db.execute(
                                text("""INSERT INTO consent_records
                                (id,organization_id,lead_id,channel,status,source)
                                VALUES (:id,:org,:lead,'EMAIL','GRANTED','EXPLICIT')"""),
                                {"id": uuid.uuid4(), "org": org.id, "lead": lead.id},
                            )
            finally:
                if outer.is_active:
                    await outer.rollback()
    finally:
        await engine.dispose()
