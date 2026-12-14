"""Migration serialization: no hosted targets or application data are used."""
from contextlib import nullcontext
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import context
from alembic.config import Config


class ConnectionProbe:
    def __init__(self, *, busy=False):
        self.dialect = SimpleNamespace(name='postgresql')
        self.statements = []
        self.busy = busy
        self.locked = False
        self.transaction = False

    def in_transaction(self):
        return self.transaction

    def execute(self, statement, parameters=None):
        self.transaction = True
        sql = str(statement)
        self.statements.append(sql)
        if 'pg_try_advisory_lock' in sql:
            acquired = not self.busy
            self.locked = acquired
            return SimpleNamespace(scalar_one=lambda: acquired)
        if 'pg_advisory_unlock' in sql:
            self.locked = False
            return SimpleNamespace(scalar_one=lambda: True)
        assert self.locked, 'Bootstrap DDL ran without the migration session lock'
        return SimpleNamespace(scalar_one=lambda: None)

    def commit(self):
        self.transaction = False

    def rollback(self):
        self.transaction = False

    def invalidate(self):
        self.locked = False


def load_environment(monkeypatch, connection, migration):
    config = Config()
    config.attributes['connection'] = connection
    monkeypatch.setattr(context, 'config', config, raising=False)
    monkeypatch.setattr(context, 'is_offline_mode', lambda: False)
    monkeypatch.setattr(context, 'configure', lambda **kwargs: None)
    monkeypatch.setattr(context, 'begin_transaction', nullcontext)
    monkeypatch.setattr(context, 'run_migrations', migration)
    path = Path(__file__).resolve().parents[1] / 'alembic/env.py'
    spec = spec_from_file_location('migration_environment_lock_probe', path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)


def test_environment_holds_session_lock_before_bootstrap_and_through_migrations(monkeypatch):
    connection = ConnectionProbe()

    def migrate():
        assert connection.locked
        # Concurrent-index revisions commit; a transaction lock would be lost.
        connection.commit()
        assert connection.locked

    load_environment(monkeypatch, connection, migrate)
    assert not connection.locked
    assert 'pg_try_advisory_lock' in connection.statements[0]


def test_environment_releases_lock_when_migration_fails(monkeypatch):
    connection = ConnectionProbe()

    def fail():
        raise RuntimeError('synthetic migration failure')

    with pytest.raises(RuntimeError, match='synthetic migration failure'):
        load_environment(monkeypatch, connection, fail)
    assert not connection.locked
    assert any('pg_advisory_unlock' in sql for sql in connection.statements)


def test_contention_times_out_before_migration_body_without_unlocking_owner():
    from app.core.migration_lock import MigrationLockTimeout, migration_lock
    connection = ConnectionProbe(busy=True)
    with pytest.raises(MigrationLockTimeout):
        with migration_lock(connection, timeout_seconds=0):
            pytest.fail('A competing migration entered the protected section')
    assert not any('pg_advisory_unlock' in sql for sql in connection.statements)
    assert not connection.in_transaction()


def test_success_preserves_externally_owned_transaction():
    from app.core.migration_lock import migration_lock
    connection = ConnectionProbe()
    connection.transaction = True
    with migration_lock(connection):
        assert connection.locked
    assert connection.in_transaction()
    assert not connection.locked


def test_failed_external_transaction_discards_session_without_masking_error():
    from app.core.migration_lock import migration_lock

    class AbortedConnection(ConnectionProbe):
        aborted = False
        invalidated = False

        def execute(self, statement, parameters=None):
            if self.aborted:
                raise RuntimeError('synthetic aborted transaction')
            return super().execute(statement, parameters)

        def rollback(self):
            pytest.fail('Must not roll back the caller transaction')

        def invalidate(self):
            self.invalidated = True
            super().invalidate()

    connection = AbortedConnection()
    connection.transaction = True
    with pytest.raises(ValueError, match='original migration error'):
        with migration_lock(connection):
            connection.aborted = True
            raise ValueError('original migration error')
    assert connection.invalidated
    assert not connection.locked


def test_sqlite_bypasses_postgresql_lock():
    from sqlalchemy import create_engine
    from app.core.migration_lock import migration_lock
    with create_engine('sqlite://').connect() as connection:
        with migration_lock(connection):
            assert not connection.in_transaction()


@pytest.mark.asyncio
async def test_real_postgres_migration_lock_contention_commit_and_error_cleanup():
    """Exercise real session locks on a fresh marked local database only."""
    import asyncio
    import importlib.util
    import json
    import os
    import sys
    import time
    import uuid
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool
    from app.core.migration_lock import migration_lock, MigrationLockTimeout

    if os.environ.get('V6_LOCAL_POSTGRES_ALLOWED') != '1':
        pytest.skip('Requires verified owned local PostgreSQL runner')
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root / 'scripts/launch'))
    spec = importlib.util.spec_from_file_location('migration_lock_local_rehearsal', root / 'scripts/neon/rehearse.py')
    rehearsal = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rehearsal)
    rehearsal.start()  # verifies container label, loopback binding and identity
    runtime = json.loads((root / 'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
    name = 'neon_rehearsal_' + uuid.uuid4().hex
    marker = 'wefylabs-v7-lock-synthetic:' + name
    url = await rehearsal.allocate(runtime, name, marker)
    identity = await rehearsal.identity(url, marker)
    await identity.close()
    engine = create_async_engine(url, poolclass=NullPool, hide_parameters=True)

    def enter(connection):
        manager = migration_lock(connection, timeout_seconds=.3)
        manager.__enter__()
        return manager

    def contender(connection, timeout=.2):
        with migration_lock(connection, timeout_seconds=timeout):
            assert connection.scalar(text('SELECT 1')) == 1

    try:
        async with engine.connect() as owner, engine.connect() as other:
            manager = await owner.run_sync(enter)
            try:
                # A session lock must survive both boundaries used by migrations.
                await owner.commit()
                await owner.rollback()
                started = time.monotonic()
                with pytest.raises(MigrationLockTimeout):
                    await other.run_sync(contender)
                elapsed = time.monotonic() - started
                assert .15 <= elapsed < 2, 'Lock contention did not respect the bounded deadline'
                assert await other.scalar(text("SELECT to_regclass('public.alembic_version')")) is None
                await other.rollback()

                async def release_owner():
                    await asyncio.sleep(.08)
                    await owner.run_sync(lambda connection: manager.__exit__(None, None, None))

                release = asyncio.create_task(release_owner())
                await other.run_sync(lambda connection: contender(connection, timeout=1))
                await release
                manager = None
            finally:
                if manager is not None:
                    await owner.run_sync(lambda connection: manager.__exit__(None, None, None))

            def interrupted(connection):
                with migration_lock(connection):
                    connection.execute(text('SELECT 1/0'))

            with pytest.raises(DBAPIError):
                await owner.run_sync(interrupted)
            await other.run_sync(contender)

        # A new physical session is not blocked by the previous failed runner.
        async with engine.connect() as connection:
            await connection.run_sync(contender)
    finally:
        await engine.dispose()
