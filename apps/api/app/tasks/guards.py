"""Guards for Celery task production under the recovery_preview profile."""
from __future__ import annotations

import logging

from fastapi import HTTPException, status

from app.config import settings
from app.infrastructure.security.recovery_profile import (
    RECOVERY_PREVIEW,
    resolve_application_profile,
)

logger = logging.getLogger("beetlelabs.tasks.guards")


class BackgroundExecutionBlocked(HTTPException):
    def __init__(self, task_name: str):
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "BACKGROUND_EXECUTION_UNAVAILABLE",
                "message": "Background processing is not available in this release profile.",
                "task": task_name,
            },
        )


def workers_enabled() -> bool:
    """Workers run only outside recovery_preview and when not disabled."""
    try:
        profile = resolve_application_profile(
            settings.ENV,
            getattr(settings, "APPLICATION_PROFILE", None),
            live_external_actions=bool(getattr(settings, "LIVE_EXTERNAL_ACTIONS_ENABLED", False)),
        )
    except Exception:
        return False

    if profile == RECOVERY_PREVIEW:
        return False
    return bool(getattr(settings, "WORKERS_ENABLED", True))


def guard_enqueue(task_name: str, *, soft: bool = False) -> bool:
    """Call before .delay()/.apply_async().

    soft=False (default): raise 503 so the caller fails fast and does not enqueue.
    soft=True: return False so the caller can skip enqueue and continue a degraded path.
    """
    if workers_enabled():
        return True

    logger.info("Enqueue blocked in recovery_preview for task '%s'", task_name)
    if soft:
        return False
    raise BackgroundExecutionBlocked(task_name)


def safe_delay(task, *args, soft: bool = True, **kwargs):
    """Enqueue a task only if workers are enabled; otherwise skip safely."""
    if not guard_enqueue(getattr(task, "name", str(task)), soft=soft):
        return None
    return task.delay(*args, **kwargs)
