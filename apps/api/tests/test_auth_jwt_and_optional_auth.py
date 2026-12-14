from datetime import datetime, timezone, timedelta
import uuid

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies import get_current_broker, get_optional_broker
from app.models.broker import Broker
from app.modules.auth.service import create_access_token


@pytest.mark.asyncio
async def test_optional_auth_returns_none_only_when_credentials_absent(db: AsyncSession):
    assert await get_optional_broker(credentials=None, db=db) is None


@pytest.mark.asyncio
async def test_optional_auth_rejects_malformed_supplied_token(db: AsyncSession):
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="not-a-jwt")
    with pytest.raises(HTTPException) as exc:
        await get_optional_broker(credentials=creds, db=db)
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_wrong_algorithm_is_rejected(monkeypatch, db: AsyncSession):
    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", "synthetic-wrong-algorithm-only-" * 2)
    monkeypatch.setattr(settings, "JWT_ACCEPTED_ALGORITHMS", "HS256")

    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            "iat": datetime.now(timezone.utc),
        },
        settings.SUPABASE_JWT_SECRET,
        algorithm="HS384",
    )
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with pytest.raises(HTTPException) as exc:
        await get_current_broker(credentials=creds, db=db)

    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_valid_hs256_token_resolves_existing_broker(monkeypatch, db: AsyncSession):
    monkeypatch.setattr(settings, "JWT_ACCEPTED_ALGORITHMS", "HS256")

    broker = Broker(
        email="jwt-user@example.com",
        phone="+919900000001",
        name="JWT User",
        whatsapp_number="+919900000001",
        subscription_status="trial",
        onboarding_status="ONBOARDED",
    )
    db.add(broker)
    await db.commit()
    await db.refresh(broker)

    token = create_access_token({"sub": str(broker.id), "auth_version": broker.auth_version or 0})
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    resolved = await get_current_broker(credentials=creds, db=db)
    assert resolved.id == broker.id


@pytest.mark.asyncio
async def test_audience_is_verified_when_configured(monkeypatch, db: AsyncSession):
    monkeypatch.setattr(settings, "JWT_ACCEPTED_ALGORITHMS", "HS256")
    monkeypatch.setattr(settings, "JWT_AUDIENCE", "wefylabs-api")

    broker = Broker(
        email="aud-user@example.com",
        phone="+919900000002",
        name="Audience User",
        whatsapp_number="+919900000002",
        subscription_status="trial",
        onboarding_status="ONBOARDED",
    )
    db.add(broker)
    await db.commit()
    await db.refresh(broker)

    token = jwt.encode(
        {
            "sub": str(broker.id),
            "auth_version": broker.auth_version or 0,
            "aud": "wrong-audience",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            "iat": datetime.now(timezone.utc),
        },
        settings.SUPABASE_JWT_SECRET,
        algorithm="HS256",
    )

    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    with pytest.raises(HTTPException) as exc:
        await get_current_broker(credentials=creds, db=db)

    assert exc.value.status_code == 401


def test_configured_jwt_algorithms_accepts_hs256(monkeypatch):
    from app import dependencies

    monkeypatch.setattr(dependencies.settings, "ENV", "production")
    monkeypatch.setattr(
        dependencies.settings,
        "JWT_ACCEPTED_ALGORITHMS",
        "HS256",
        raising=False,
    )

    assert dependencies._configured_jwt_algorithms() == ["HS256"]


def test_configured_jwt_algorithms_rejects_rs256_without_public_key_verifier(
    monkeypatch,
):
    from app import dependencies

    monkeypatch.setattr(dependencies.settings, "ENV", "production")
    monkeypatch.setattr(
        dependencies.settings,
        "JWT_ACCEPTED_ALGORITHMS",
        "RS256",
        raising=False,
    )

    with pytest.raises(HTTPException) as exc_info:
        dependencies._configured_jwt_algorithms()

    assert exc_info.value.status_code == 500
    assert "algorithm" in str(exc_info.value.detail).lower()


def test_deployed_environment_rejects_multiple_jwt_algorithms(monkeypatch):
    from app import dependencies

    monkeypatch.setattr(dependencies.settings, "ENV", "staging")
    monkeypatch.setattr(
        dependencies.settings,
        "JWT_ACCEPTED_ALGORITHMS",
        "HS256,RS256",
        raising=False,
    )

    with pytest.raises(HTTPException) as exc_info:
        dependencies._configured_jwt_algorithms()

    assert exc_info.value.status_code == 500
