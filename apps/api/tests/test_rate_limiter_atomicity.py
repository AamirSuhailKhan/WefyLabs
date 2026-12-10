from dataclasses import dataclass, field

import pytest
from starlette.requests import Request

from app.common.redis import rate_limiter
from app.config import settings


@dataclass
class FakeRedis:
    counts: dict[str, int] = field(default_factory=dict)
    expiry_calls: dict[str, list[int]] = field(default_factory=dict)
    eval_calls: list[tuple] = field(default_factory=list)
    fail: bool = False

    def eval(self, script, number_of_keys, key, window_seconds):
        self.eval_calls.append(
            (script, number_of_keys, key, int(window_seconds))
        )

        if self.fail:
            raise RuntimeError("synthetic redis failure")

        count = self.counts.get(key, 0) + 1
        self.counts[key] = count

        if count == 1:
            self.expiry_calls.setdefault(key, []).append(
                int(window_seconds)
            )

        return count


def _make_request(
    *,
    client_host: str = "203.0.113.10",
    organization_header: str | None = None,
) -> Request:
    headers = []

    if organization_header:
        headers.append(
            (
                b"x-wefylabs-organization-id",
                organization_header.encode("ascii"),
            )
        )

    scope = {
        "type": "http",
        "method": "GET",
        "scheme": "https",
        "path": "/synthetic",
        "raw_path": b"/synthetic",
        "query_string": b"",
        "headers": headers,
        "client": (client_host, 41000),
        "server": ("testserver", 443),
    }

    return Request(scope)


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    rate_limiter.clear_rate_limits()
    yield
    rate_limiter.clear_rate_limits()


def test_atomic_increment_uses_one_redis_key():
    fake = FakeRedis()

    count = rate_limiter._increment_with_expiry(
        fake,
        "rl:test:subject",
        60,
    )

    assert count == 1
    assert len(fake.eval_calls) == 1

    _, number_of_keys, key, window = fake.eval_calls[0]

    assert number_of_keys == 1
    assert key == "rl:test:subject"
    assert window == 60


def test_expiry_is_set_only_on_first_increment():
    fake = FakeRedis()

    first = rate_limiter._increment_with_expiry(
        fake,
        "rl:test:subject",
        60,
    )
    second = rate_limiter._increment_with_expiry(
        fake,
        "rl:test:subject",
        60,
    )

    assert first == 1
    assert second == 2
    assert fake.expiry_calls["rl:test:subject"] == [60]


def test_invalid_window_is_rejected():
    fake = FakeRedis()

    with pytest.raises(ValueError):
        rate_limiter._increment_with_expiry(
            fake,
            "rl:test:subject",
            0,
        )


def test_check_rate_limit_uses_atomic_counter(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(rate_limiter, "_get_redis", lambda: fake)

    assert rate_limiter.check_rate_limit(
        "subject",
        prefix="rl:test",
        limit=2,
        window_seconds=60,
    )
    assert rate_limiter.check_rate_limit(
        "subject",
        prefix="rl:test",
        limit=2,
        window_seconds=60,
    )
    assert not rate_limiter.check_rate_limit(
        "subject",
        prefix="rl:test",
        limit=2,
        window_seconds=60,
    )

    assert fake.counts["rl:test:subject"] == 3
    assert fake.expiry_calls["rl:test:subject"] == [60]


def test_redis_failure_enters_inmemory_fallback(monkeypatch):
    fake = FakeRedis(fail=True)
    monkeypatch.setattr(rate_limiter, "_get_redis", lambda: fake)

    assert rate_limiter.check_rate_limit(
        "subject",
        prefix="rl:fallback",
        limit=1,
        window_seconds=60,
    )

    assert not rate_limiter.check_rate_limit(
        "subject",
        prefix="rl:fallback",
        limit=1,
        window_seconds=60,
    )


def test_tenant_prefixes_do_not_share_counters(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(rate_limiter, "_get_redis", lambda: fake)
    monkeypatch.setitem(
        rate_limiter.TIER_LIMITS,
        rate_limiter.RateLimitTier.AUTHENTICATED,
        (1, 60),
    )

    allowed_a, _, _ = rate_limiter.check_tiered_rate_limit(
        rate_limiter.RateLimitTier.AUTHENTICATED,
        identifier="broker",
        tenant_id="tenant-a",
    )
    allowed_b, _, _ = rate_limiter.check_tiered_rate_limit(
        rate_limiter.RateLimitTier.AUTHENTICATED,
        identifier="broker",
        tenant_id="tenant-b",
    )
    denied_a, _, _ = rate_limiter.check_tiered_rate_limit(
        rate_limiter.RateLimitTier.AUTHENTICATED,
        identifier="broker",
        tenant_id="tenant-a",
    )

    assert allowed_a is True
    assert allowed_b is True
    assert denied_a is False


@pytest.mark.asyncio
async def test_pre_auth_limiter_ignores_unverified_tenant_header(
    monkeypatch,
):
    calls = []

    def fake_check(*, tier, identifier, tenant_id):
        calls.append(
            {
                "tier": tier,
                "identifier": identifier,
                "tenant_id": tenant_id,
            }
        )
        return True, 1, 120

    monkeypatch.setattr(
        rate_limiter,
        "check_tiered_rate_limit",
        fake_check,
    )
    monkeypatch.setattr(
        settings,
        "ENV",
        "development",
    )

    request = _make_request(
        organization_header=(
            "11111111-1111-4111-8111-111111111111"
        )
    )

    dependency = rate_limiter.enforce_rate_limit(
        rate_limiter.RateLimitTier.AUTHENTICATED
    )
    await dependency(request)

    assert calls == [
        {
            "tier": rate_limiter.RateLimitTier.AUTHENTICATED,
            "identifier": "203.0.113.10",
            "tenant_id": None,
        }
    ]
