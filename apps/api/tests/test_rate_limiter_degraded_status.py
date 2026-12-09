from app.common.redis import rate_limiter


def test_rate_limiter_status_defaults_to_redis_mode_after_clear():
    rate_limiter.clear_rate_limits()

    status = rate_limiter.get_rate_limiter_status()

    assert status["backend"] == "redis"
    assert status["distributed"] is True
    assert status["degraded"] is False


def test_rate_limiter_status_reports_degraded_when_redis_unavailable(monkeypatch):
    rate_limiter.clear_rate_limits()

    def broken_get_redis():
        rate_limiter._redis_unavailable = True
        return None

    monkeypatch.setattr(rate_limiter, "_get_redis", broken_get_redis)

    allowed = rate_limiter.check_rate_limit("127.0.0.1", limit=2, window_seconds=60)
    status = rate_limiter.get_rate_limiter_status()

    assert allowed is True
    assert status["backend"] == "memory"
    assert status["distributed"] is False
    assert status["degraded"] is True


def test_health_readiness_exposes_rate_limiter_degraded_status(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    rate_limiter.clear_rate_limits()

    def broken_get_redis():
        rate_limiter._redis_unavailable = True
        return None

    monkeypatch.setattr(rate_limiter, "_get_redis", broken_get_redis)
    rate_limiter.check_rate_limit("127.0.0.1", limit=2, window_seconds=60)

    try:
        client = TestClient(app)
        resp = client.get("/health/readiness")
        data = resp.json()
        assert data["degraded"] is True
        assert data["checks"]["rate_limiter"]["degraded"] is True
        assert data["checks"]["rate_limiter"]["backend"] == "memory"
    finally:
        rate_limiter.clear_rate_limits()
