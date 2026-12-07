"""Explicit supplemental fake Redis, only for the existing emergency pause test."""
import pytest


class MemoryRedis:
    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value):
        self.values[key] = value

    def delete(self, key):
        self.values.pop(key, None)


@pytest.fixture(autouse=True)
def audit_redis_for_explicit_pause_case(request, monkeypatch):
    if request.node.name != "test_emergency_payment_pause":
        yield
        return
    from app.common.redis import rate_limiter

    memory = MemoryRedis()
    monkeypatch.setattr(rate_limiter, "_get_redis", lambda: memory)
    yield
