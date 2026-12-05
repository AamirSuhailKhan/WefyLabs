"""Keep unreviewed background consumers/schedulers out of the HTTP preview."""
from celery import Celery
from celery.apps.beat import Beat
from celery.apps.worker import Worker
from celery.worker.worker import WorkController
from kombu.utils.objects import cached_property

from app.config import settings
from app.infrastructure.security.recovery_profile import LEGACY_DEVELOPMENT, resolve_application_profile


class RecoveryBackgroundUnavailable(RuntimeError):
    pass


def require_background_startup():
    if resolve_application_profile(settings.ENV, settings.APPLICATION_PROFILE,
            live_external_actions=settings.LIVE_EXTERNAL_ACTIONS_ENABLED) != LEGACY_DEVELOPMENT:
        raise RecoveryBackgroundUnavailable(
            'RECOVERY_BACKGROUND_UNAVAILABLE: Recovery preview workers and schedulers are unavailable; '
            'an approved background execution lane has not been established.'
        )


class ProfileWorker(Worker):
    def __init__(self, *args, **kwargs):
        require_background_startup()
        super().__init__(*args, **kwargs)


class ProfileWorkController(WorkController):
    def __init__(self, *args, **kwargs):
        require_background_startup()
        super().__init__(*args, **kwargs)


class ProfileBeat(Beat):
    def __init__(self, *args, **kwargs):
        require_background_startup()
        super().__init__(*args, **kwargs)


class ProfiledCelery(Celery):
    @cached_property
    def Worker(self):
        return self.subclass_with_self(ProfileWorker, name='Worker', reverse='Worker')

    @cached_property
    def WorkController(self):
        return self.subclass_with_self(ProfileWorkController, name='WorkController', reverse='WorkController')

    @cached_property
    def Beat(self):
        return self.subclass_with_self(ProfileBeat, name='Beat', reverse='Beat')
