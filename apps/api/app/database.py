import os
import sys
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncAttrs, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.ext.compiler import compiles
from app.config import settings
from app.common.config.validated_settings import database_connection_options


@compiles(PostgreSQLUUID, 'sqlite')
def _sqlite_uuid_text_storage(type_, compiler, **kwargs):
    # SQLite's otherwise-unrecognized UUID type has NUMERIC affinity: a valid
    # all-digit UUID hex can become a float and collide with another identity.
    # Keep the existing UUID bind/result processors and native PostgreSQL DDL.
    return 'CHAR(32)'

# ─── Connection Pool Configuration ───────────────────────────────────────────
# Standard PostgreSQL with explicit connection budget accounting:
# Total Connection Budget Formula:
#   C_max = Sum_s [ I_s * P_s * (pool_size_s + overflow_s) ] + C_other
# Declared Render values are validated by scripts/connection_budget.py:
# Current preview: 1 API process * (3 pool + 2 overflow) = 5 per replica.
# With 2x release overlap and an illustrative reserve of 10, peak = 20.
# Worker/Beat startup remains disabled in preview. If separately authorized,
# count worker concurrency * (2 + 1) and Beat (1 + 0) in the same formula.
# Capacity is operator-supplied; hosted capacity and active topology are not inferred.
# Explicit environment overrides below remain authoritative for other deployments.
_IS_SQLITE = settings.DATABASE_URL.startswith("sqlite")
_IS_PROD = settings.ENV.lower() in ("production", "prod", "staging")
_IS_TEST = settings.ENV.lower() in ("testing", "test")

_engine_kwargs: dict = {
    "echo": False,
    "pool_pre_ping": True,          # Drop stale connections before use
    "pool_recycle": settings.DATABASE_POOL_RECYCLE,
    "hide_parameters": True,
}

_USE_NULLPOOL = settings.DATABASE_USE_NULLPOOL or (
    _IS_TEST and bool(os.getenv("PYTEST_CURRENT_TEST"))
)

if _USE_NULLPOOL:
    # Under test runners (pytest-asyncio), NullPool prevents connections
    # from outliving individual test event loops.
    _engine_kwargs["poolclass"] = NullPool
elif _IS_SQLITE:
    pass
else:
    # PostgreSQL / asyncpg pool settings with topology awareness
    _proc_cmd = " ".join(sys.argv).lower()
    _is_celery_beat = "beat" in _proc_cmd or "celerybeat" in _proc_cmd
    _is_celery_worker = "celery" in _proc_cmd and not _is_celery_beat

    if settings.DATABASE_POOL_SIZE is not None:
        pool_size = settings.DATABASE_POOL_SIZE
    elif _is_celery_beat:
        pool_size = 1
    elif _is_celery_worker:
        pool_size = 2
    else:
        pool_size = 3

    if settings.DATABASE_MAX_OVERFLOW is not None:
        max_overflow = settings.DATABASE_MAX_OVERFLOW
    elif _is_celery_beat:
        max_overflow = 0
    elif _is_celery_worker:
        max_overflow = 1
    else:
        max_overflow = 2

    pool_timeout = settings.DATABASE_POOL_TIMEOUT

    _engine_kwargs["pool_size"] = pool_size
    _engine_kwargs["max_overflow"] = max_overflow
    _engine_kwargs["pool_timeout"] = pool_timeout

_proc_cmd = " ".join(sys.argv).lower()
_app_name = 'wefylabs-beat' if 'beat' in _proc_cmd else ('wefylabs-worker' if 'celery' in _proc_cmd else 'wefylabs-api')
_url, _engine_kwargs['connect_args'] = database_connection_options(
    settings.DATABASE_URL, connect_timeout=settings.DATABASE_CONNECT_TIMEOUT,
    command_timeout=settings.DATABASE_COMMAND_TIMEOUT,
    statement_timeout=settings.DATABASE_STATEMENT_TIMEOUT,
    application_name=_app_name, schema=settings.DB_SCHEMA)
engine = create_async_engine(_url, **_engine_kwargs)

# Neon transaction pooling does not track search_path/statement_timeout across
# transactions. Set them locally on every BEGIN, never as persistent SET state.
def _configure_pooled_transaction(connection):
    connection.execute(text("SELECT set_config('statement_timeout', :value, true)"),
                       {'value': str(settings.DATABASE_STATEMENT_TIMEOUT)})
    if settings.DB_SCHEMA:
        connection.execute(text("SELECT set_config('search_path', :value, true)"),
                           {'value': f'{settings.DB_SCHEMA}, public'})


_host = (_url.host or '').lower()
if _host.endswith('.neon.tech') and '-pooler' in _host.split('.')[0]:
    event.listen(engine.sync_engine, 'begin', _configure_pooled_transaction)

# Async session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)
async_session_maker = AsyncSessionLocal
async_session_factory = AsyncSessionLocal


class Base(AsyncAttrs, DeclarativeBase):
    """Base model class for SQLAlchemy 2.0 declarative models."""
    pass


async def get_db():
    """Async dependency yielding a database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
