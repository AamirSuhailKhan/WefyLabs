"""Resource regressions for in-memory SQLite test databases."""
import pytest
from sqlalchemy import event


@pytest.mark.asyncio
async def test_sprint_database_closes_connections_before_loop_shutdown():
    from tests.test_sprint1f_production_activation import engine, tables

    await assert_fixture_closes(engine.__wrapped__(), tables)


@pytest.mark.asyncio
async def test_part8_database_closes_connections_before_loop_shutdown():
    from tests.test_part8_final_integration import test_db_engine, db_session

    await assert_fixture_closes(test_db_engine.__wrapped__(), db_session)


async def assert_fixture_closes(db, fixture_factory):
    opened, closed = [], []
    event.listen(db.sync_engine, "connect", lambda conn, record: opened.append(id(conn)))
    event.listen(db.sync_engine, "close", lambda conn, record: closed.append(id(conn)))
    fixture = fixture_factory.__wrapped__(db)
    try:
        await anext(fixture)
        with pytest.raises(StopAsyncIteration):
            await anext(fixture)
        assert opened and sorted(closed) == sorted(opened)
    finally:
        await fixture.aclose()
        await db.dispose()
