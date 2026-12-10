from app.common.redis import rate_limiter


class _FakeAtomicRedis:
    """Minimal Redis double simulating Lua INCR+EXPIRE atomicity on a fixed window."""

    def __init__(self):
        self.counts: dict[str, int] = {}
        self.expiries: dict[str, int] = {}
        self.eval_calls: list[tuple[str, int, str, int]] = []
        self.expire_calls: list[tuple[str, int]] = []

    def eval(self, script: str, numkeys: int, key: str, window_seconds: int):
        assert numkeys == 1
        assert "KEYS[1]" in script and "EXPIRE" in script and "INCR" in script
        self.eval_calls.append((script, numkeys, key, int(window_seconds)))
        count = self.counts.get(key, 0) + 1
        self.counts[key] = count
        if count == 1:
            self.expiries[key] = int(window_seconds)
            self.expire_calls.append((key, int(window_seconds)))
        return count


def test_rate_limiter_status_reports_memory_fallback(monkeypatch):
    rate_limiter.clear_rate_limits()
    monkeypatch.setattr(rate_limiter, "_redis_unavailable", True)

    status = rate_limiter.get_rate_limiter_status()

    assert status["backend"] == "memory"
    assert status["degraded"] is True
    assert status["distributed"] is False


def test_rate_limiter_status_default_shape():
    rate_limiter.clear_rate_limits()

    status = rate_limiter.get_rate_limiter_status()

    assert set(status) == {"backend", "degraded", "distributed"}
    assert isinstance(status["degraded"], bool)
    assert isinstance(status["distributed"], bool)


def test_atomic_lua_receives_one_key_and_sets_expiry_only_on_first_increment(monkeypatch):
    rate_limiter.clear_rate_limits()
    fake = _FakeAtomicRedis()
    monkeypatch.setattr(rate_limiter, "_get_redis", lambda: fake)

    assert rate_limiter.check_rate_limit("1.2.3.4", prefix="rl:auth", limit=2, window_seconds=60) is True
    assert rate_limiter.check_rate_limit("1.2.3.4", prefix="rl:auth", limit=2, window_seconds=60) is True
    assert rate_limiter.check_rate_limit("1.2.3.4", prefix="rl:auth", limit=2, window_seconds=60) is False

    assert len(fake.eval_calls) == 3
    assert all(call[1] == 1 and call[2] == "rl:auth:1.2.3.4" and call[3] == 60 for call in fake.eval_calls)
    # Expiry must be established strictly on the first increment and not reset later.
    assert fake.expire_calls == [("rl:auth:1.2.3.4", 60)]


def test_tiered_rate_limit_isolates_tenant_prefixes(monkeypatch):
    rate_limiter.clear_rate_limits()
    fake = _FakeAtomicRedis()
    monkeypatch.setattr(rate_limiter, "_get_redis", lambda: fake)

    allowed_a1, count_a1, _ = rate_limiter.check_tiered_rate_limit(
        rate_limiter.RateLimitTier.AUTHENTICATED, "10.0.0.1", tenant_id="tenant-a"
    )
    allowed_b1, count_b1, _ = rate_limiter.check_tiered_rate_limit(
        rate_limiter.RateLimitTier.AUTHENTICATED, "10.0.0.1", tenant_id="tenant-b"
    )
    allowed_a2, count_a2, _ = rate_limiter.check_tiered_rate_limit(
        rate_limiter.RateLimitTier.AUTHENTICATED, "10.0.0.1", tenant_id="tenant-a"
    )

    assert (allowed_a1, count_a1) == (True, 1)
    assert (allowed_b1, count_b1) == (True, 1)
    assert (allowed_a2, count_a2) == (True, 2)
    assert fake.counts["wefylabs:tenant-a:rl:authenticated:10.0.0.1"] == 2
    assert fake.counts["wefylabs:tenant-b:rl:authenticated:10.0.0.1"] == 1


def test_redis_eval_failure_enters_degraded_fallback_and_clear_resets(monkeypatch):
    rate_limiter.clear_rate_limits()

    class BrokenEvalRedis:
        def eval(self, *args, **kwargs):
            raise RuntimeError("redis eval crashed")

    monkeypatch.setattr(rate_limiter, "_get_redis", lambda: BrokenEvalRedis())

    assert rate_limiter.check_rate_limit("5.6.7.8", prefix="rl:auth", limit=1, window_seconds=60) is True
    assert rate_limiter.get_rate_limiter_status()["degraded"] is True
    assert rate_limiter.check_rate_limit("5.6.7.8", prefix="rl:auth", limit=1, window_seconds=60) is False

    rate_limiter.clear_rate_limits()
    status = rate_limiter.get_rate_limiter_status()
    assert status["degraded"] is False
    assert status["distributed"] is True
