import os
import sys
from sqlalchemy.ext.asyncio import AsyncAttrs, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.ext.compiler import compiles
from app.config import settings


@compiles(PostgreSQLUUID, 'sqlite')
def _sqlite_uuid_text_storage(type_, compiler, **kwargs):
    # SQLite's otherwise-unrecognized UUID type has NUMERIC affinity: a valid
    # all-digit UUID hex can become a float and collide with another identity.
    # Keep the existing UUID bind/result processors and native PostgreSQL DDL.
    return 'CHAR(32)'

# ─── Connection Pool Configuration ───────────────────────────────────────────
# Tuned for Supabase PostgreSQL with explicit connection budget accounting:
# Total Connection Budget Formula:
#   C_max = Sum_s [ I_s * P_s * (pool_size_s + overflow_s) ] + C_other
# Declared Render values are validated by scripts/connection_budget.py:
# API: 4 processes * (3 pool + 2 overflow) = 20 per replica.
# Worker: 4 processes * (2 pool + 1 overflow) = 12 per replica.
# Beat: 1 process * (1 pool + 0 overflow) = 1 per replica.
# With one replica each, reserve 10 and full 2x release overlap, peak = 76.
# Capacity is operator-supplied; hosted capacity and active topology are not inferred.
# Explicit environment overrides below remain authoritative for other deployments.
_IS_SQLITE = settings.DATABASE_URL.startswith("sqlite")
_IS_PROD = settings.ENV.lower() in ("production", "prod", "staging")
_IS_TEST = settings.ENV.lower() in ("testing", "test")

_engine_kwargs: dict = {
    "echo": False,
    "pool_pre_ping": True,          # Drop stale connections before use
    "pool_recycle": 1800,           # Recycle connections every 30 minutes
}

_USE_NULLPOOL = os.getenv("DATABASE_USE_NULLPOOL", "").lower() in ("true", "1") or (
    _IS_TEST and bool(os.getenv("PYTEST_CURRENT_TEST"))
)

if _USE_NULLPOOL:
    # Under test runners (pytest-asyncio), NullPool prevents connections
    # from outliving individual test event loops.
    _engine_kwargs["poolclass"] = NullPool
    if _IS_SQLITE:
        _engine_kwargs["connect_args"] = {"check_same_thread": False}
elif _IS_SQLITE:
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    # PostgreSQL / asyncpg pool settings with topology awareness
    _proc_cmd = " ".join(sys.argv).lower()
    _is_celery_beat = "beat" in _proc_cmd or "celerybeat" in _proc_cmd
    _is_celery_worker = "celery" in _proc_cmd and not _is_celery_beat

    if os.getenv("DATABASE_POOL_SIZE"):
        pool_size = int(os.getenv("DATABASE_POOL_SIZE"))
    elif _is_celery_beat:
        pool_size = 1
    elif _is_celery_worker:
        pool_size = 3
    elif _IS_PROD:
        pool_size = 5
    else:
        pool_size = 20

    if os.getenv("DATABASE_MAX_OVERFLOW"):
        max_overflow = int(os.getenv("DATABASE_MAX_OVERFLOW"))
    elif _is_celery_beat:
        max_overflow = 1
    elif _is_celery_worker:
        max_overflow = 2
    elif _IS_PROD:
        max_overflow = 5
    else:
        max_overflow = 20

    pool_timeout = int(os.getenv("DATABASE_POOL_TIMEOUT", "30"))

    _engine_kwargs["pool_size"] = pool_size
    _engine_kwargs["max_overflow"] = max_overflow
    _engine_kwargs["pool_timeout"] = pool_timeout
    _app_name = "wefylabs-beat" if _is_celery_beat else ("wefylabs-worker" if _is_celery_worker else "wefylabs-api")
    _server_settings = {
        "application_name": _app_name,
    }
    _schema = getattr(settings, "DB_SCHEMA", None) or os.getenv("DB_SCHEMA")
    if _schema:
        _server_settings["search_path"] = f"{_schema}, public"

    _engine_kwargs["connect_args"] = {
        "command_timeout": 20,                   # Kill queries exceeding 20s
        "server_settings": _server_settings,
    }

engine = create_async_engine(settings.DATABASE_URL, **_engine_kwargs)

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
