from app.common.redis import rate_limiter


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
