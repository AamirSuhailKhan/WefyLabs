"""
WefyLabs Distributed Redis Rate Limiter
======================================

Redis-backed rate limiting shared across replicas, with an in-memory fallback.
When Redis is unavailable, the service remains available but rate limiting is
per-process only. The fallback state is observable through helper functions so
health/readiness endpoints or diagnostics can mark the service degraded.
"""
from __future__ import annotations

import logging
import time
from collections import defaultdict
from enum import Enum
from typing import Dict, List, Optional

from fastapi import HTTPException, Request, status

logger = logging.getLogger("beetlelabs.rate_limiter")

_redis_client = None
_redis_unavailable = False
_last_redis_warning_at = 0.0
_REDIS_WARNING_INTERVAL_SECONDS = 60.0

_ATOMIC_INCREMENT_WITH_EXPIRY = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


def _increment_with_expiry(redis_client, key: str, window_seconds: int) -> int:
    """Atomically increment a fixed-window counter and set its first expiry."""
    if window_seconds <= 0:
        raise ValueError("window_seconds must be greater than zero")

    return int(
        redis_client.eval(
            _ATOMIC_INCREMENT_WITH_EXPIRY,
            1,
            key,
            int(window_seconds),
        )
    )


def _warn_redis_fallback(message: str, exc: Exception | None = None, prefix: str | None = None) -> None:
    """Throttle Redis outage warnings so auth routes do not flood logs or leak credentials."""
    global _last_redis_warning_at
    now = time.time()
    if now - _last_redis_warning_at >= _REDIS_WARNING_INTERVAL_SECONDS:
        _last_redis_warning_at = now
        exc_name = type(exc).__name__ if exc is not None else "unknown"
        if prefix is not None:
            logger.warning("%s (prefix=%s, %s)", message, prefix, exc_name)
        elif exc is not None:
            logger.warning("%s (%s)", message, exc_name)
        else:
            logger.warning("%s", message)


def is_rate_limiter_degraded() -> bool:
    """True when Redis-backed distributed limiting is unavailable."""
    return bool(_redis_unavailable)


def get_rate_limiter_status() -> dict[str, object]:
    """Small diagnostics payload for health/ops endpoints."""
    return {
        "backend": "memory" if _redis_unavailable else "redis",
        "distributed": not _redis_unavailable,
        "degraded": _redis_unavailable,
    }


def _get_redis():
    """Returns a synchronous redis client, or None when fallback is active."""
    global _redis_client, _redis_unavailable

    if _redis_unavailable:
        return None

    if _redis_client is not None:
        return _redis_client

    try:
        import redis
        from app.config import settings

        _redis_client = redis.from_url(
            settings.REDIS_URL,
            socket_timeout=0.5,
            socket_connect_timeout=0.5,
            decode_responses=True,
        )
        _redis_client.ping()
        logger.info("[RateLimiter] Redis connection established; distributed rate limiting active")
        return _redis_client
    except Exception as exc:
        _redis_unavailable = True
        _warn_redis_fallback(
            "[RateLimiter] Redis unavailable; falling back to per-process in-memory rate limiting",
            exc,
        )
        return None


_fallback_store: Dict[str, List[float]] = defaultdict(list)


def _check_inmemory(key: str, limit: int, window: float) -> bool:
    now = time.time()
    timestamps = [ts for ts in _fallback_store[key] if now - ts < window]
    if len(timestamps) >= limit:
        _fallback_store[key] = timestamps
        return False
    timestamps.append(now)
    _fallback_store[key] = timestamps
    return True


def clear_rate_limits() -> None:
    """Resets fallback store and Redis circuit-breaker. Used in tests."""
    _fallback_store.clear()
    global _redis_client, _redis_unavailable, _last_redis_warning_at
    _redis_client = None
    _redis_unavailable = False
    _last_redis_warning_at = 0.0


def check_rate_limit(
    identifier: str,
    *,
    prefix: str = "rl:auth",
    limit: int = 5,
    window_seconds: int = 60,
) -> bool:
    """Check and increment a rate limit counter."""
    r = _get_redis()
    key = f"{prefix}:{identifier}"

    if r is not None:
        try:
            count = _increment_with_expiry(r, key, window_seconds)
            return count <= limit
        except Exception as exc:
            global _redis_unavailable
            _redis_unavailable = True
            _warn_redis_fallback(
                "[RateLimiter] Redis error during rate check; falling back to per-process memory",
                exc,
                prefix=prefix,
            )

    return _check_inmemory(key, limit, float(window_seconds))


def get_remaining(identifier: str, *, prefix: str = "rl:auth", limit: int = 5) -> Optional[int]:
    r = _get_redis()
    if r is None:
        return None
    try:
        key = f"{prefix}:{identifier}"
        count = r.get(key)
        if count is None:
            return limit
        return max(0, limit - int(count))
    except Exception:
        return None


class RateLimitTier(str, Enum):
    PUBLIC = "PUBLIC"
    AUTHENTICATED = "AUTHENTICATED"
    AI_EXPENSIVE = "AI_EXPENSIVE"
    ADMIN = "ADMIN"
    WEBHOOK = "WEBHOOK"
    BACKGROUND = "BACKGROUND"


TIER_LIMITS: Dict[RateLimitTier, tuple[int, int]] = {
    RateLimitTier.PUBLIC: (30, 60),
    RateLimitTier.AUTHENTICATED: (120, 60),
    RateLimitTier.AI_EXPENSIVE: (20, 60),
    RateLimitTier.ADMIN: (60, 60),
    RateLimitTier.WEBHOOK: (300, 60),
    RateLimitTier.BACKGROUND: (600, 60),
}


def check_tiered_rate_limit(
    tier: RateLimitTier,
    identifier: str,
    tenant_id: Optional[str] = None
) -> tuple[bool, int, int]:
    limit, window = TIER_LIMITS.get(tier, (60, 60))
    org = tenant_id if tenant_id else "global"
    prefix = f"wefylabs:{org}:rl:{tier.value.lower()}"
    key = f"{prefix}:{identifier}"

    r = _get_redis()
    if r is not None:
        try:
            count = _increment_with_expiry(r, key, window)
            return count <= limit, count, limit
        except Exception as exc:
            global _redis_unavailable
            _redis_unavailable = True
            _warn_redis_fallback(
                "[TieredRateLimiter] Redis error; using per-process fallback",
                exc,
                prefix=prefix,
            )

    now = time.time()
    timestamps = [ts for ts in _fallback_store[key] if now - ts < window]
    count = len(timestamps) + 1
    if len(timestamps) >= limit:
        _fallback_store[key] = timestamps
        return False, count, limit

    timestamps.append(now)
    _fallback_store[key] = timestamps
    return True, count, limit


def enforce_rate_limit(tier: RateLimitTier):
    """Create a pre-authentication IP rate-limit dependency.

    This dependency deliberately does not trust
    X-WefyLabs-Organization-Id. That header is a workspace selector, not
    proof of membership.

    Authenticated tenant limits must be applied separately after the server has
    resolved a validated TenantContext.
    """

    async def dependency(request: Request):
        from app.config import settings

        if settings.ENV in ("testing", "test"):
            return

        client_ip = (
            request.client.host
            if request.client and request.client.host
            else "unknown"
        )

        allowed, count, limit = check_tiered_rate_limit(
            tier=tier,
            identifier=client_ip,
            tenant_id=None,
        )

        if allowed:
            return

        from app.infrastructure.security.secops import (
            SecurityEventType,
            record_security_event,
        )

        record_security_event(
            SecurityEventType.RATE_LIMIT,
            tenant_id=None,
            ip=client_ip,
            details=(
                f"Global IP rate limit exceeded on {tier.value} tier "
                f"({count}/{limit})"
            ),
        )

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Rate limit exceeded for tier '{tier.value}'. "
                f"Maximum {limit} requests per minute."
            ),
            headers={"Retry-After": "60"},
        )

    return dependency
