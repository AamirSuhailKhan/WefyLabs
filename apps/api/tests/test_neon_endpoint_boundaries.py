"""Neon DNS endpoint spelling must preserve TLS and migration boundaries.

These tests inspect connection configuration without resolving or contacting Neon.
"""
import ssl

import pytest

from app.common.config.validated_settings import (
    database_connection_options,
    migration_database_url,
)


def test_absolute_neon_hostname_requires_verified_tls():
    _, options = database_connection_options(
        "postgresql://synthetic:synthetic@ep-synthetic.NEON.TECH./synthetic"
    )
    assert isinstance(options.get("ssl"), ssl.SSLContext)
    assert options["ssl"].check_hostname
    assert options["ssl"].verify_mode == ssl.CERT_REQUIRED


def test_absolute_neon_hostname_cannot_disable_tls():
    with pytest.raises(ValueError, match="Neon cannot disable TLS"):
        database_connection_options(
            "postgresql://synthetic:synthetic@ep-synthetic.neon.tech./synthetic?sslmode=disable"
        )


def test_absolute_neon_pooler_cannot_run_migrations():
    with pytest.raises(ValueError, match="direct"):
        migration_database_url(
            explicit="postgresql://synthetic:synthetic@ep-synthetic-pooler.neon.tech./synthetic"
        )


def test_absolute_neon_pooler_uses_transaction_local_configuration():
    url, options = database_connection_options(
        "postgresql://synthetic:synthetic@ep-synthetic-pooler.NEON.TECH./synthetic",
        schema="synthetic",
    )
    assert "search_path" not in options["server_settings"]
    assert "statement_timeout" not in options["server_settings"]
    # Runtime begin-hook registration consumes this normalized engine URL.
    assert url.host == "ep-synthetic-pooler.neon.tech"
