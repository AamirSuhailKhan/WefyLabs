"""Exercise lock ownership on an explicitly owned loopback Redis."""
import os
from urllib.parse import urlsplit
import uuid

import pytest
from app.common.redis import distributed_lock as locks


def test_no_local_substitute_for_required_shared_lock(monkeypatch):
    monkeypatch.setattr(locks, "_get_redis_sync", lambda: None)
    key = uuid.uuid4().hex
    assert locks.RedisDistributedLock.acquire(key, fail_closed=True) == (False, None)
    acquired, token = locks.RedisDistributedLock.acquire(key)
    assert acquired and locks.RedisDistributedLock.release(key, token)


def test_fallback_owner_can_release_after_redis_recovers(monkeypatch):
    from unittest.mock import Mock
    key = uuid.uuid4().hex
    monkeypatch.setattr(locks, "_get_redis_sync", lambda: None)
    acquired, token = locks.RedisDistributedLock.acquire(key)
    assert acquired
    recovered = Mock()
    recovered.eval.return_value = 0
    monkeypatch.setattr(locks, "_get_redis_sync", lambda: recovered)
    try:
        assert locks.RedisDistributedLock.release(key, token)
        recovered.eval.assert_not_called()
        assert "lock:" + key not in locks._in_memory_locks
    finally:
        locks._in_memory_locks.pop("lock:" + key, None)


def test_connector_failure_is_closed_and_redacted(monkeypatch, caplog):
    def unavailable():
        raise ConnectionError("synthetic-connector-detail")
    monkeypatch.setattr(locks, "_get_redis_sync", unavailable)
    assert locks.RedisDistributedLock.acquire("required", fail_closed=True) == (False, None)
    assert "synthetic-connector-detail" not in caplog.text


def test_replaced_owner_cannot_release_redis_lock(monkeypatch):
    import redis
    if os.getenv("V6_LOCAL_POSTGRES_ALLOWED") != "1":
        pytest.skip("Requires owned local Redis")
    url = os.environ["REDIS_URL"]
    assert urlsplit(url).hostname == "127.0.0.1"
    key = "synthetic-" + uuid.uuid4().hex
    lock = locks.RedisDistributedLock
    with redis.Redis.from_url(url, socket_timeout=2) as client:
        monkeypatch.setattr(locks, "_get_redis_sync", lambda: client)
        ok, first = lock.acquire(key, fail_closed=True)
        assert ok
        assert client.expire("lock:" + key, 0)
        ok, second = lock.acquire(key, fail_closed=True)
        assert ok and second != first
        assert not lock.release(key, first)
        assert lock.acquire(key, fail_closed=True) == (False, None)
        assert lock.release(key, second)
