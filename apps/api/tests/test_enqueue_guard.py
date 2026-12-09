import pytest

from app.config import settings
from app.tasks.guards import BackgroundExecutionBlocked, guard_enqueue, safe_delay


def test_enqueue_blocked_in_recovery_preview(monkeypatch):
    monkeypatch.setattr(settings, "ENV", "testing")
    monkeypatch.setattr(settings, "APPLICATION_PROFILE", "recovery_preview")
    monkeypatch.setattr(settings, "LIVE_EXTERNAL_ACTIONS_ENABLED", False)

    with pytest.raises(BackgroundExecutionBlocked):
        guard_enqueue("enrich_lead")

    assert guard_enqueue("enrich_lead", soft=True) is False


def test_enqueue_allowed_when_legacy_development_enabled(monkeypatch):
    monkeypatch.setattr(settings, "ENV", "testing")
    monkeypatch.setattr(settings, "APPLICATION_PROFILE", "legacy_development")
    monkeypatch.setattr(settings, "LIVE_EXTERNAL_ACTIONS_ENABLED", False)

    assert guard_enqueue("enrich_lead") is True


def test_safe_delay_skips_in_recovery_preview(monkeypatch):
    monkeypatch.setattr(settings, "ENV", "testing")
    monkeypatch.setattr(settings, "APPLICATION_PROFILE", "recovery_preview")
    monkeypatch.setattr(settings, "LIVE_EXTERNAL_ACTIONS_ENABLED", False)

    called = False

    class FakeTask:
        name = "fake_task"

        def delay(self, *args, **kwargs):
            nonlocal called
            called = True
            return "task-id"

    assert safe_delay(FakeTask(), "123") is None
    assert called is False
