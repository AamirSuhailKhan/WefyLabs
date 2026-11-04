"""Real concurrent DDL on one explicitly owned local probe table."""

import importlib.util
import uuid
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from app.config import settings
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.master_native_fixture import is_master_postgres_fixture


@pytest.mark.asyncio
async def test_native_concurrent_index_coverage_retry_and_conflict():
    target = make_url(settings.DATABASE_URL)
    if not is_master_postgres_fixture(target):
        pytest.skip("Requires explicitly isolated local PostgreSQL fixture")
    name = "wefylabs_0057_probe_" + uuid.uuid4().hex
    index_name = "ix_0057_" + uuid.uuid4().hex
    spec = importlib.util.spec_from_file_location(
        "isolated_0057_" + uuid.uuid4().hex,
        Path(__file__).resolve().parents[1]
        / "alembic/versions/0057_runtime_index_coverage.py",
    )
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    migration.INDEXES = [
        {"table": name, "name": index_name, "columns": ["a", "b"]},
        {"table": name, "name": index_name + "_prefix", "columns": ["a"]},
    ]
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)

    def upgrade(connection):
        context = MigrationContext.configure(
            connection, opts={"transaction_per_migration": True}
        )
        migration.op = Operations(context)
        with context.begin_transaction(_per_migration=True):
            migration.upgrade()

    try:
        async with engine.begin() as connection:
            await connection.execute(
                text(f'CREATE TABLE public."{name}" (a int, b int, c text)')
            )
            await connection.execute(
                text(f"INSERT INTO public.\"{name}\" VALUES (1,2,'preserved')")
            )
            # A valid, differently shaped same-name index must survive refusal.
            await connection.execute(
                text(f'CREATE INDEX "{index_name}" ON public."{name}" (b)')
            )
        async with engine.connect() as connection:
            with pytest.raises(RuntimeError, match="name/shape conflict"):
                await connection.run_sync(upgrade)
            await connection.rollback()
            assert await connection.scalar(
                text(
                    "SELECT indisvalid FROM pg_index WHERE indexrelid=to_regclass(:name)"
                ),
                {"name": index_name},
            )
            await connection.execute(text(f'DROP INDEX public."{index_name}"'))
            await connection.commit()

        # An active writer forces a real interrupted concurrent build, leaving
        # this exact owned nonunique index invalid rather than faking catalog data.
        async with engine.connect() as writer, engine.connect() as builder:
            await writer.execute(
                text(f"INSERT INTO public.\"{name}\" VALUES (3,4,'rolled back')")
            )
            await builder.execute(text("SET statement_timeout='300ms'"))
            await builder.commit()
            with pytest.raises(DBAPIError):
                await builder.run_sync(upgrade)
            await builder.rollback()
            await writer.rollback()
        async with engine.connect() as connection:
            invalid = await connection.scalar(
                text(
                    "SELECT NOT indisvalid FROM pg_index WHERE indexrelid=to_regclass(:name)"
                ),
                {"name": index_name},
            )
            assert invalid is True
            await connection.rollback()
            await connection.run_sync(upgrade)
            await connection.run_sync(upgrade)
            actual = [
                dict(row)
                for row in (
                    await connection.execute(migration.INDEX_CATALOG)
                ).mappings()
                if row["table_name"] == name
            ]
            assert len(actual) == 1 and actual[0]["valid"]
            assert actual[0]["columns"] == ["a", "b"]
            rows = (
                await connection.execute(text(f'SELECT a,b,c FROM public."{name}"'))
            ).all()
            assert rows == [(1, 2, "preserved")]
            assert await connection.scalar(text("SHOW lock_timeout")) == "0"
            assert await connection.scalar(text("SHOW statement_timeout")) == "0"
    finally:
        async with engine.begin() as connection:
            await connection.execute(text(f'DROP TABLE IF EXISTS public."{name}"'))
        await engine.dispose()
