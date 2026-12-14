"""
BeetleLabs Alembic Migration Environment
==========================================
Async Alembic configuration for PostgreSQL (production) and SQLite (testing).

To generate a new migration:
    alembic revision --autogenerate -m "description_of_change"

To apply migrations:
    alembic upgrade head

To rollback one step:
    alembic downgrade -1

To show current revision:
    alembic current
"""
import asyncio
import os
from logging.config import fileConfig
# Central settings owns ENV_FILE/default dotenv precedence. Do not preload a
# different environment's credentials before an explicit migration env file.

from sqlalchemy import pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config
from alembic import context

from app.config import settings
from app.common.config.validated_settings import database_connection_options, migration_database_url
from app.core.migration_lock import migration_lock

# Import Base and ALL 401 models so Alembic can detect complete schema changes.
from app.database import Base
import app.models

config = context.config

if config.config_file_name:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """
    Run migrations in 'offline' mode.
    Used for generating SQL scripts without a live DB connection.
    """
    x_args = context.get_x_argument(as_dictionary=True)
    raw_url = migration_database_url(x_args.get('db_url'), settings.DATABASE_URL)
    url = raw_url.replace("+asyncpg", "").replace("+aiosqlite", "")
    target_schema = config.attributes.get("target_schema") or os.getenv("ALEMBIC_SCHEMA")
    if target_schema and not __import__("re").fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", target_schema):
        raise ValueError("Invalid Alembic target schema")
    kwargs = {
        "url": url,
        "target_metadata": target_metadata,
        "literal_binds": True,
        "dialect_opts": {"paramstyle": "named"},
        "render_as_batch": True,  # SQLite compatibility for ALTER TABLE
        "compare_type": True,
        "compare_server_default": True,
        "transaction_per_migration": True,
    }
    if target_schema:
        kwargs["version_table_schema"] = target_schema
    context.configure(**kwargs)
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    # Acquire before bootstrap DDL as well as revision reads. A session lock
    # remains held across Alembic's per-revision and autocommit boundaries.
    external_transaction = connection.in_transaction()
    with migration_lock(connection, timeout_seconds=settings.DATABASE_MIGRATION_LOCK_TIMEOUT / 1000):
        _run_locked_migrations(connection, external_transaction=external_transaction)


def _run_locked_migrations(connection: Connection, *, external_transaction: bool) -> None:
    target_schema = config.attributes.get("target_schema") or os.getenv("ALEMBIC_SCHEMA")
    if target_schema and not __import__("re").fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", target_schema):
        raise ValueError("Invalid Alembic target schema")
    if target_schema:
        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {target_schema}"))
        search_scope = "LOCAL" if external_transaction else "SESSION"
        connection.execute(text(f"SET {search_scope} search_path TO {target_schema}, public, extensions"))
        table_name = f"{target_schema}.alembic_version"
    else:
        table_name = "alembic_version"

    # Ensure version_num column can hold longer revision names (e.g. 0039_build09_revenue_intelligence is 35 chars)
    if "postgresql" in connection.dialect.name:
        connection.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {table_name} (
                version_num VARCHAR(64) NOT NULL PRIMARY KEY
            )
        """))
        connection.execute(text(f"""
            ALTER TABLE {table_name} ALTER COLUMN version_num TYPE VARCHAR(64)
        """))

    # Bootstrap DDL must not become an externally owned transaction from
    # Alembic's perspective. Concurrent-index migrations require Alembic to
    # control their transaction boundary. Never commit a caller's transaction.
    if not external_transaction:
        connection.commit()

    kwargs = {
        "connection": connection,
        "target_metadata": target_metadata,
        "render_as_batch": True,   # SQLite compatibility
        "compare_type": True,
        "compare_server_default": True,
        "transaction_per_migration": True,
    }
    if target_schema:
        kwargs["version_table_schema"] = target_schema
    context.configure(**kwargs)

    with context.begin_transaction():
        context.run_migrations()


from sqlalchemy.ext.asyncio import create_async_engine

async def run_async_migrations() -> None:
    """Creates async engine and runs migrations against live database."""
    x_args = context.get_x_argument(as_dictionary=True)
    raw_url = migration_database_url(x_args.get('db_url'), settings.DATABASE_URL)
    url, connect_args = database_connection_options(raw_url,
        connect_timeout=settings.DATABASE_CONNECT_TIMEOUT,
        command_timeout=None, statement_timeout=settings.DATABASE_MIGRATION_STATEMENT_TIMEOUT,
        application_name='wefylabs-migration')
    if url.drivername == 'postgresql+asyncpg':
        connect_args['server_settings']['lock_timeout'] = str(settings.DATABASE_MIGRATION_LOCK_TIMEOUT)

    connectable = create_async_engine(
        url,
        poolclass=pool.NullPool,
        connect_args=connect_args,
        hide_parameters=True,
    )
    try:
        async with connectable.connect() as connection:
            await connection.run_sync(do_run_migrations)
            await connection.commit()
    finally:
        await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode against a live database."""
    supplied_connection = config.attributes.get("connection")
    if supplied_connection is not None:
        do_run_migrations(supplied_connection)
    else:
        asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
