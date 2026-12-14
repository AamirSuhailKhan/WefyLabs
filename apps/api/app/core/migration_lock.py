"""Bounded database-wide migration serialization on the migration session.

Session locks survive the commits required by concurrent-index migrations.
Runtime application sessions never acquire this lock.
"""
from contextlib import contextmanager
import sys
import time

from sqlalchemy import text


_LOCK_PARAMETERS = {'namespace': 0x57454659, 'key': 0x4D494752}


class MigrationLockTimeout(RuntimeError):
    """Another migration runner owns the database migration lock."""


@contextmanager
def migration_lock(connection, *, timeout_seconds=5):
    """Serialize the entire Alembic run without committing caller transactions."""
    if connection.dialect.name != 'postgresql':
        yield
        return
    external_transaction = connection.in_transaction()
    acquired = False
    deadline = time.monotonic() + timeout_seconds
    try:
        while True:
            acquired = connection.execute(text(
                'SELECT pg_try_advisory_lock(:namespace, :key)'), _LOCK_PARAMETERS).scalar_one()
            if acquired:
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise MigrationLockTimeout('Database migration lock is held by another runner; retry after it finishes')
            time.sleep(min(.05, remaining))
        yield
    finally:
        active_error = sys.exc_info()[0] is not None
        # PostgreSQL rejects unlock queries inside an aborted transaction.
        # Roll back only transactions owned by this migration invocation.
        if active_error and not external_transaction:
            connection.rollback()
        if acquired:
            try:
                released = connection.execute(text(
                    'SELECT pg_advisory_unlock(:namespace, :key)'), _LOCK_PARAMETERS).scalar_one()
                if not released:
                    raise RuntimeError('Migration session no longer owns its advisory lock')
            except BaseException:
                # An aborted externally owned transaction cannot be rolled back
                # here. Closing its session releases the lock without committing
                # caller work or returning a locked connection to a pool.
                connection.invalidate()
                if not active_error:
                    raise RuntimeError('Could not release the database migration lock; session discarded') from None
        if not external_transaction and connection.in_transaction():
            connection.rollback()
