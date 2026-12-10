import pytest
from fastapi import HTTPException

from app import dependencies


def _set_setting(monkeypatch, name: str, value) -> None:
    """Set an existing Pydantic setting without weakening production validation."""
    monkeypatch.setattr(dependencies.settings, name, value)


def test_hs256_is_the_only_supported_algorithm(monkeypatch):
    _set_setting(monkeypatch, "JWT_ACCEPTED_ALGORITHMS", "HS256")

    assert dependencies._configured_jwt_algorithms() == ["HS256"]


def test_algorithm_name_is_normalized(monkeypatch):
    _set_setting(monkeypatch, "JWT_ACCEPTED_ALGORITHMS", " hs256 ")

    assert dependencies._configured_jwt_algorithms() == ["HS256"]


def test_rs256_is_rejected_without_public_key_verifier(monkeypatch):
    _set_setting(monkeypatch, "JWT_ACCEPTED_ALGORITHMS", "RS256")

    with pytest.raises(HTTPException) as exc_info:
        dependencies._configured_jwt_algorithms()

    assert exc_info.value.status_code == 500
    assert "HS256 only" in str(exc_info.value.detail)


def test_mixed_algorithm_configuration_is_rejected(monkeypatch):
    _set_setting(monkeypatch, "JWT_ACCEPTED_ALGORITHMS", "HS256,RS256")

    with pytest.raises(HTTPException) as exc_info:
        dependencies._configured_jwt_algorithms()

    assert exc_info.value.status_code == 500


def test_empty_algorithm_configuration_uses_hs256_default(monkeypatch):
    _set_setting(monkeypatch, "JWT_ACCEPTED_ALGORITHMS", "")

    assert dependencies._configured_jwt_algorithms() == ["HS256"]
