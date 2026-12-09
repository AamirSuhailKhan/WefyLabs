"""Provider connection regressions; never connect to a hosted database."""
import asyncio
import ssl
from unittest.mock import patch

import pytest
from sqlalchemy.dialects.postgresql.asyncpg import PGDialect_asyncpg
from sqlalchemy.engine import make_url


def test_existing_libpq_query_reaches_unsupported_driver_keyword():
    # Reproduces the pre-migration failure without DNS or credentials.
    from sqlalchemy.ext.asyncio import create_async_engine
    candidate = create_async_engine('postgresql+asyncpg://synthetic:synthetic@127.0.0.1:1/test?sslmode=require')
    async def probe():
        with pytest.raises(TypeError, match='sslmode'):
            async with candidate.connect():
                pass
        await candidate.dispose()
    asyncio.run(probe())


def test_runtime_builds_supported_verified_tls_connection():
    from app.common.config.validated_settings import database_connection_options
    url, options = database_connection_options(
        'postgresql://synthetic:synthetic@ep-synthetic-pooler.eu-central-1.aws.neon.tech/test?sslmode=require')
    positional, keywords = PGDialect_asyncpg().create_connect_args(url)
    assert not positional and 'sslmode' not in keywords
    assert options['ssl'].check_hostname
    assert options['ssl'].verify_mode == ssl.CERT_REQUIRED
    assert options['timeout'] == 10


def test_channel_binding_requirement_is_not_silently_discarded():
    from app.common.config.validated_settings import database_connection_options
    with pytest.raises(ValueError, match='channel_binding'):
        database_connection_options('postgresql://u:private@ep-test.neon.tech/db?channel_binding=require')


@pytest.mark.parametrize('url', [
    'postgresql://u:private@ep-test.neon.tech/db?sslmode=disable',
    'postgresql://u:private@ep-test.neon.tech/db?sslmode=prefer',
    'postgresql://u:private@ep-test.neon.tech/db?sslmode=require&ssl=disable',
    'postgresql://u:private@ep-test.neon.tech/db?options=-c%20search_path=unsafe',
    'not-a-url-with-private-credential',
])
def test_unsafe_or_unsupported_configuration_is_sanitized(url):
    from app.common.config.validated_settings import database_connection_options
    with pytest.raises(ValueError) as error:
        database_connection_options(url)
    assert 'private' not in str(error.value)


def test_local_postgres_does_not_require_tls():
    from app.common.config.validated_settings import database_connection_options
    url, options = database_connection_options('postgres://u:p@127.0.0.1/test')
    assert url.drivername == 'postgresql+asyncpg'
    assert 'ssl' not in options


def test_neon_without_tls_parameter_still_verifies_certificate():
    from app.common.config.validated_settings import database_connection_options
    _, options = database_connection_options('postgresql://u:p@ep-test.neon.tech/test')
    assert options['ssl'].check_hostname


def test_schema_validation_rejects_injection():
    from app.common.config.validated_settings import EnterpriseSettings
    with pytest.raises(ValueError):
        EnterpriseSettings(_env_file=None, DB_SCHEMA='public; DROP TABLE leads')


@pytest.mark.parametrize('field,value', [('DATABASE_POOL_SIZE', 0), ('DATABASE_MAX_OVERFLOW', -1),
    ('DATABASE_CONNECT_TIMEOUT', 0), ('DATABASE_STATEMENT_TIMEOUT', 0), ('DATABASE_POOL_TIMEOUT', -1)])
def test_pool_and_timeout_configuration_is_bounded(field, value):
    from app.common.config.validated_settings import EnterpriseSettings
    with pytest.raises(ValueError):
        EnterpriseSettings(_env_file=None, **{field: value})


def test_nullpool_keeps_timeouts_and_schema():
    from app.common.config.validated_settings import database_connection_options
    _, options = database_connection_options('postgresql://u:p@127.0.0.1/test',
        schema='synthetic', statement_timeout=3210, command_timeout=4, connect_timeout=2)
    assert options['server_settings']['search_path'] == 'synthetic, public'
    assert options['server_settings']['statement_timeout'] == '3210'
    assert options['command_timeout'] == 4 and options['timeout'] == 2


def test_migrations_choose_direct_url_and_reject_neon_pooler():
    from app.common.config.validated_settings import migration_database_url
    with patch.dict('os.environ', {'DATABASE_URL': 'postgresql://u:p@ep-test-pooler.neon.tech/db',
        'DATABASE_DIRECT_URL': 'postgresql://u:p@ep-test.neon.tech/db'}, clear=True):
        assert make_url(migration_database_url()).host == 'ep-test.neon.tech'
    with patch.dict('os.environ', {'DATABASE_URL': 'postgresql://u:p@ep-test-pooler.neon.tech/db'}, clear=True):
        with pytest.raises(ValueError, match='direct'):
            migration_database_url()


def test_alembic_override_wins_over_direct_url():
    from app.common.config.validated_settings import migration_database_url
    with patch.dict('os.environ', {'DATABASE_DIRECT_URL': 'postgresql://u:p@direct/db',
        'ALEMBIC_DATABASE_URL': 'postgresql://u:p@explicit/db'}, clear=True):
        assert make_url(migration_database_url()).host == 'explicit'


def test_pooled_startup_does_not_leak_untracked_session_settings():
    from app.common.config.validated_settings import database_connection_options
    _, options = database_connection_options('postgresql://u:p@ep-test-pooler.neon.tech/db', schema='tenant')
    assert options['server_settings'] == {'application_name': 'wefylabs-api'}
    _, uppercase = database_connection_options('postgresql://u:p@EP-TEST-POOLER.NEON.TECH/db', schema='tenant')
    assert uppercase['server_settings'] == {'application_name': 'wefylabs-api'}


@pytest.mark.asyncio
async def test_real_transaction_settings_reset_on_pool_return(monkeypatch):
    import os
    from sqlalchemy import event, text
    from sqlalchemy.ext.asyncio import create_async_engine
    from app.config import settings
    from app.database import _configure_pooled_transaction
    from app.common.config.validated_settings import database_connection_options
    if os.environ.get('V6_LOCAL_POSTGRES_ALLOWED') != '1':
        pytest.skip('Requires verified owned local PostgreSQL runner')
    monkeypatch.setattr(settings, 'DB_SCHEMA', 'public')
    monkeypatch.setattr(settings, 'DATABASE_STATEMENT_TIMEOUT', 3210)
    url, options = database_connection_options(settings.DATABASE_URL, statement_timeout=None)
    engine = create_async_engine(url, connect_args=options, pool_size=1, max_overflow=0)
    event.listen(engine.sync_engine, 'begin', _configure_pooled_transaction)
    try:
        for _ in range(2):
            async with engine.begin() as connection:
                assert await connection.scalar(text("SELECT current_setting('statement_timeout')")) == '3210ms'
                assert await connection.scalar(text("SELECT current_setting('search_path')")) == 'public, public'
        raw = await engine.raw_connection()
        try:
            assert await raw.driver_connection.fetchval("SELECT current_setting('statement_timeout')") == '0'
        finally:
            raw.close()
    finally:
        await engine.dispose()


def test_release_target_and_query_credentials_are_sanitized():
    from importlib.util import spec_from_file_location, module_from_spec
    from pathlib import Path
    spec = spec_from_file_location('neon_release', Path(__file__).resolve().parents[1]/'scripts/release_migration.py')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    with patch.dict('os.environ', {'DATABASE_DIRECT_URL': 'postgresql://u:p@direct/db',
        'DATABASE_URL': 'postgresql://u:p@pooled/db'}, clear=True):
        assert make_url(module.resolve_target_url()).host == 'direct'
    assert 'private' not in module.sanitize_url('postgresql://u:private@direct/db?password=private')


def test_optional_direct_url_accepts_empty_environment_template():
    from app.common.config.validated_settings import EnterpriseSettings
    assert EnterpriseSettings(_env_file=None, DATABASE_DIRECT_URL='').DATABASE_DIRECT_URL is None


def test_restore_constraint_canonicalization_preserves_predicate():
    from importlib.util import spec_from_file_location, module_from_spec
    from pathlib import Path
    spec = spec_from_file_location('neon_rehearse', Path(__file__).resolve().parents[3]/'scripts/neon/rehearse.py')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    original = "CHECK (status = ANY ((ARRAY['ACTIVE'::character varying, 'PENDING'::character varying])::text[]))"
    restored = "CHECK (status = ANY (ARRAY[('ACTIVE'::character varying)::text, ('PENDING'::character varying)::text]))"
    assert module.canonical_constraint(original) == restored
    assert module.canonical_constraint(original) != restored.replace('PENDING', 'GRANTED')


@pytest.mark.asyncio
async def test_database_health_logs_exception_type_without_values(caplog):
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock
    from app.presentation.api.health import dependency_health_registry
    @asynccontextmanager
    async def failing_session():
        raise ConnectionError('sensitive-database-error-marker')
        yield
    with patch('app.database.AsyncSessionLocal', failing_session), patch(
            'app.presentation.api.health._get_health_redis', return_value=AsyncMock()):
        await dependency_health_registry()
    assert 'sensitive-database-error-marker' not in caplog.text
    assert 'ConnectionError' in caplog.text


def test_settings_repr_hides_database_credentials():
    from app.common.config.validated_settings import EnterpriseSettings
    settings = EnterpriseSettings(_env_file=None, DATABASE_URL='postgresql://synthetic:SYNTHETIC_CREDENTIAL_MARKER@127.0.0.1/test',
        DATABASE_DIRECT_URL='postgresql://synthetic:SYNTHETIC_DIRECT_MARKER@127.0.0.1/test')
    assert 'SYNTHETIC_CREDENTIAL_MARKER' not in repr(settings)
    assert 'SYNTHETIC_DIRECT_MARKER' not in repr(settings)


def test_direct_settings_validation_hides_connection_input():
    from app.common.config.validated_settings import EnterpriseSettings
    with pytest.raises(ValueError) as error:
        EnterpriseSettings(_env_file=None, DATABASE_URL='postgres://u:LOCAL_SECRET@h/d?x=1')
    assert 'LOCAL_SECRET' not in str(error.value)


def _probe_settings_module(monkeypatch):
    import importlib.util
    import sys
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/'app/common/config/validated_settings.py'
    spec=importlib.util.spec_from_file_location('neon_settings_source_probe',path)
    module=importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules,spec.name,module)
    spec.loader.exec_module(module)
    return module


def test_missing_explicit_env_file_never_loads_default_credentials(monkeypatch,tmp_path):
    from unittest.mock import Mock
    loader=Mock(return_value=False)
    monkeypatch.setattr('dotenv.load_dotenv',loader)
    monkeypatch.setenv('ENV_FILE',str(tmp_path/'missing.env'))
    monkeypatch.setenv('DATABASE_URL','sqlite+aiosqlite:///:memory:')
    _probe_settings_module(monkeypatch)
    loader.assert_not_called()


def test_missing_env_file_without_explicit_database_fails_closed(monkeypatch,tmp_path):
    from unittest.mock import Mock
    loader=Mock(return_value=False)
    monkeypatch.setattr('dotenv.load_dotenv',loader)
    monkeypatch.setenv('ENV_FILE',str(tmp_path/'missing.env'))
    monkeypatch.delenv('DATABASE_URL',raising=False)
    with pytest.raises(RuntimeError,match='ENV_FILE'):
        _probe_settings_module(monkeypatch)
    loader.assert_not_called()
