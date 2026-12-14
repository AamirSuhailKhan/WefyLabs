"""Offline proof of asynchronous worker pool cleanup without worker startup."""
import asyncio
import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.parametrize("action", ["reset_worker_event_loop", "close_worker_event_loop"])
def test_async_pool_released_on_owning_loop(monkeypatch, action):
    from app import database
    from app.core import async_runner

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    monkeypatch.setattr(database, "engine", engine)
    observed = []

    async def ping():
        async with engine.connect() as connection:
            assert await connection.scalar(text("SELECT 1")) == 1
            return (await connection.get_raw_connection()).driver_connection

    @event.listens_for(engine.sync_engine, "close")
    def closed(conn, record):
        try:
            current = asyncio.get_running_loop()
        except RuntimeError:
            current = None
        observed.append(current)

    raw = async_runner.run_async(ping())
    loop = async_runner.get_worker_event_loop()
    try:
        getattr(async_runner, action)()
        assert observed == [loop]
        assert loop.is_closed()
        with pytest.raises(ValueError, match="no active connection"):
            _ = raw._conn
    finally:
        asyncio.run(raw.close())
        if not loop.is_closed():
            loop.close()
        asyncio.set_event_loop(None)
