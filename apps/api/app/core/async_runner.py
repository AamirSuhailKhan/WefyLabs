"""
Centralized Persistent Event Loop and Async Task Runner for Celery Workers
========================================================================
Solves the SQLAlchemy / asyncpg / Celery event loop lifecycle problem:
1. Maintains a persistent, open event loop per worker process / thread via threading.local.
2. Does NOT close the loop after running coroutines, preventing pooled
   asyncpg connections from becoming attached to a closed event loop.
3. Automatically disposes the SQLAlchemy engine connection pool if an event
   loop is ever replaced or closed, preventing checkout of stranded connections.
4. Provides lifecycle hooks for Celery worker_process_init and worker_process_shutdown.
"""

import asyncio
import logging
import os
import threading
from typing import Any, Coroutine, Optional, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Thread-local storage to provide thread-isolated persistent event loops
_local = threading.local()
_pool_pid = os.getpid()


def get_worker_event_loop() -> asyncio.AbstractEventLoop:
    """
    Returns an open, active event loop for the current process/thread.
    If no loop exists or if the current loop was closed, creates a new one
    and disposes any stale connections in the SQLAlchemy pool.
    """
    loop = getattr(_local, "loop", None)
    inherited = _detach_inherited_pool()
    if inherited or loop is None or loop.is_closed():
        if not inherited and loop is not None:
            # A closed loop can no longer service async driver I/O.
            from app.database import engine
            engine.sync_engine.dispose(close=False)
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        _local.loop = loop
    return loop


def _detach_inherited_pool() -> bool:
    """After fork discard the inherited pool without closing parent sockets."""
    global _pool_pid
    if _pool_pid == os.getpid():
        return False
    from app.database import engine
    engine.sync_engine.dispose(close=False)
    _pool_pid = os.getpid()
    _local.loop = None
    return True


def run_async(coro: Coroutine[Any, Any, T]) -> T:
    """
    Runs an asynchronous coroutine synchronously using the persistent loop.
    Does NOT close the loop after execution, preserving connection pool state.
    """
    try:
        running_loop = asyncio.get_running_loop()
    except RuntimeError:
        running_loop = None

    if running_loop is not None and running_loop.is_running():
        # Already inside an active running loop (e.g. during async tests)
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            return executor.submit(lambda: asyncio.run(coro)).result()

    loop = get_worker_event_loop()
    return loop.run_until_complete(coro)


def reset_worker_event_loop() -> None:
    """
    Called upon worker process initialization (e.g., Celery fork).
    Clears any inherited loop and disposes inherited database connection pools.
    """
    close_worker_event_loop()


def close_worker_event_loop() -> None:
    """
    Called upon worker process shutdown.
    Disposes engine pool and closes the worker event loop.
    """
    if _detach_inherited_pool():
        return
    loop = getattr(_local, "loop", None)
    if loop is None:
        return
    from app.database import engine
    if loop.is_closed():
        engine.sync_engine.dispose(close=False)
    else:
        if loop.is_running():
            raise RuntimeError("Cannot close a running worker event loop")
        # Async drivers need both the owning loop and SQLAlchemy's greenlet
        # bridge. Calling sync_engine.dispose() here strands the connection.
        loop.run_until_complete(engine.dispose())
        loop.close()
        asyncio.set_event_loop(None)
    _local.loop = None
