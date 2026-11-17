"""Server-side authorization for AI-proposed actions.

LLM `confirmed=true` is never sufficient. A human confirmation must create
an authorization record that tools verify before EXECUTE/CONFIRM actions.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Union

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.tenancy.scope import require_organization_id
from app.models.ai_foundation_models import AIActionAuthorization
from app.models.broker import Broker
from app.models.organization import Organization, OrganizationMember

READ = "READ"
SUGGEST = "SUGGEST"
CONFIRM = "CONFIRM"
EXECUTE = "EXECUTE"


class AIActionAuthorizer:
    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def hash_parameters(parameters: Optional[Dict[str, Any]]) -> str:
        value = {} if parameters is None else parameters
        if type(value) is not dict:
            raise ValueError("Approval parameters must be a bounded JSON object.")
        def check(item, depth=0):
            if depth > 32:
                raise ValueError("Approval parameters exceed the nesting bound.")
            if type(item) is dict:
                if any(type(key) is not str for key in item):
                    raise ValueError("Approval parameter keys must be strings.")
                for child in item.values():
                    check(child, depth + 1)
            elif type(item) is list:
                for child in item:
                    check(child, depth + 1)
            elif item is not None and type(item) not in {str, int, float, bool}:
                raise ValueError("Approval parameters must contain JSON values only.")
        try:
            check(value)
            payload = json.dumps(value, sort_keys=True, separators=(",", ":"),
                                 ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (TypeError, OverflowError, RecursionError, UnicodeError):
            raise ValueError("Approval parameters must be finite bounded JSON.") from None
        if len(payload) > 65536:
            raise ValueError("Approval parameters exceed the size bound.")
        return hashlib.sha256(payload).hexdigest()

    @staticmethod
    def _text(value, limit):
        if type(value) is not str or not value.strip() or value != value.strip() or len(value) > limit:
            raise ValueError("An explicit bounded approval identifier is required.")
        return value

    async def _member(self, org, actor_id):
        try:
            actor = uuid.UUID(str(actor_id))
        except (ValueError, TypeError, AttributeError):
            raise PermissionError("AI action authorization is unavailable.") from None
        query = select(OrganizationMember.role).join(
            Organization, Organization.id == OrganizationMember.organization_id).join(
            Broker, Broker.id == OrganizationMember.broker_id).where(
                OrganizationMember.organization_id == org, OrganizationMember.broker_id == actor,
                Organization.deleted_at.is_(None), Broker.onboarding_status != "SUSPENDED"
            ).with_for_update(read=True, of=(OrganizationMember, Organization, Broker))
        role = await self.db.scalar(query)
        if not role or role.upper() not in {"OWNER", "ADMIN", "MANAGER", "AGENT"}:
            raise PermissionError("AI action authorization is unavailable.")
        return str(actor)

    @staticmethod
    def _aware(value):
        return value.replace(tzinfo=value.tzinfo or timezone.utc)

    async def create_authorization(
        self,
        *,
        organization_id: Union[str, uuid.UUID],
        actor_id: str,
        action_type: str,
        resource_type: str,
        resource_id: str,
        parameters: Optional[Dict[str, Any]] = None,
        safety_level: str = CONFIRM,
        confirmation_method: str = "human",
        ttl_seconds: int = 900,
        idempotency_key: Optional[str] = None,
    ) -> AIActionAuthorization:
        if type(safety_level) is not str or safety_level not in {READ, SUGGEST, CONFIRM, EXECUTE}:
            raise ValueError("Invalid safety_level")
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 900:
            raise ValueError("Approval lifetime must be an integer from 1 to 900 seconds.")
        if confirmation_method != "human":
            raise ValueError("An explicit human confirmation is required.")
        action_type = self._text(action_type, 80)
        resource_type = self._text(resource_type, 80)
        resource_id = self._text(resource_id, 64)
        parameters_hash = self.hash_parameters(parameters)
        org = require_organization_id(organization_id)
        actor = await self._member(org, actor_id)
        external_key = uuid.uuid4().hex if idempotency_key is None else self._text(idempotency_key, 120)
        digest = hashlib.sha256(json.dumps([str(org), actor, external_key],
            separators=(",", ":")).encode()).digest()
        key = "ai-auth-v2:" + digest.hex()
        if self.db.get_bind().dialect.name == "postgresql":
            await self.db.execute(text("SELECT pg_advisory_xact_lock(:key)"),
                {"key": int.from_bytes(digest[:8], "big", signed=True)})
        existing = await self.db.execute(
            select(AIActionAuthorization).where(
                AIActionAuthorization.organization_id == org,
                AIActionAuthorization.actor_id == actor,
                AIActionAuthorization.idempotency_key.in_([key, external_key])
            ).with_for_update().execution_options(populate_existing=True)
        )
        found = existing.scalars().one_or_none()
        if found:
            # Legacy records without exact binding are never silently renewed.
            if (found.action_type != action_type or found.resource_type != resource_type
                or found.resource_id != resource_id or found.parameters_hash != parameters_hash
                or found.safety_level != safety_level or found.confirmation_method != confirmation_method
                or (self._aware(found.expires_at) - self._aware(found.created_at)).total_seconds() != ttl_seconds
                or found.status != "authorized" or self._aware(found.expires_at) <= datetime.now(timezone.utc)):
                raise PermissionError("Approval key is unavailable or bound to a different request.")
            return found
        issued_at = datetime.now(timezone.utc)
        record = AIActionAuthorization(
            organization_id=org,
            actor_id=actor,
            action_type=action_type,
            resource_type=resource_type,
            resource_id=str(resource_id),
            parameters_hash=parameters_hash,
            status="authorized",
            confirmation_method=confirmation_method,
            idempotency_key=key,
            safety_level=safety_level,
            created_at=issued_at,
            expires_at=issued_at + timedelta(seconds=ttl_seconds),
        )
        self.db.add(record)
        await self.db.flush()
        return record

    async def issue_authorization(
        self,
        *,
        organization_id: Union[str, uuid.UUID],
        actor_id: str,
        action_type: str,
        resource_type: str,
        resource_id: str,
        parameters: Optional[Dict[str, Any]] = None,
        safety_level: str = CONFIRM,
        confirmation_method: str = "human",
        ttl_seconds: int = 900,
        idempotency_key: Optional[str] = None,
    ) -> str:
        rec = await self.create_authorization(
            organization_id=organization_id,
            actor_id=actor_id,
            action_type=action_type,
            resource_type=resource_type,
            resource_id=resource_id,
            parameters=parameters,
            safety_level=safety_level,
            confirmation_method=confirmation_method,
            ttl_seconds=ttl_seconds,
            idempotency_key=idempotency_key,
        )
        return str(rec.id)

    async def verify(
        self,
        *,
        authorization_id: Union[str, uuid.UUID],
        organization_id: Union[str, uuid.UUID],
        actor_id: Optional[str] = None,
        action_type: str,
        resource_type: str,
        resource_id: str,
        parameters: Optional[Dict[str, Any]] = None,
        consume: bool = True,
    ) -> AIActionAuthorization:
        org = require_organization_id(organization_id)
        actor = await self._member(org, actor_id)
        try:
            auth_uuid = uuid.UUID(str(authorization_id))
        except (ValueError, TypeError, AttributeError):
            raise PermissionError("AI action authorization is unavailable.") from None
        action_type = self._text(action_type, 80)
        resource_type = self._text(resource_type, 80)
        resource_id = self._text(resource_id, 64)
        parameters_hash = self.hash_parameters(parameters)
        if type(consume) is not bool:
            raise ValueError("Approval consumption must be explicit.")
        result = await self.db.execute(
            select(AIActionAuthorization).where(
                AIActionAuthorization.id == auth_uuid,
                AIActionAuthorization.organization_id == org,
                AIActionAuthorization.actor_id == actor,
            ).with_for_update().execution_options(populate_existing=True)
        )
        record = result.scalars().first()
        if record is None:
            raise PermissionError("AI action authorization is unavailable.")
        if record.status == "consumed":
            raise PermissionError("AI action authorization has already been consumed.")
        if record.status != "authorized":
            raise PermissionError("AI action authorization is not usable.")
        if self._aware(record.expires_at) <= datetime.now(timezone.utc):
            record.status = "expired"
            raise PermissionError("AI action authorization has expired.")
        if record.action_type != action_type or record.resource_type != resource_type or str(record.resource_id) != str(resource_id):
            raise PermissionError("AI action authorization does not match the requested action.")
        lifetime = (self._aware(record.expires_at) - self._aware(record.created_at)).total_seconds()
        if (record.confirmation_method != "human" or record.safety_level not in {CONFIRM, EXECUTE}
            or not 1 <= lifetime <= 900):
            raise PermissionError("AI action authorization is not usable.")
        if record.parameters_hash != parameters_hash:
            raise PermissionError("Parameter hash mismatch: AI action parameters do not match the authorized hash.")
        if consume and record.status == "authorized":
            record.status = "consumed"
            record.consumed_at = datetime.now(timezone.utc)
        await self.db.flush()
        return record
