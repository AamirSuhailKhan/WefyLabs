"""
ConsentService — Per-Lead, Per-Channel Consent Management
==========================================================
Consent must NEVER be assumed from lead existence.
Communication services MUST check ConsentService before dispatch.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.models.global_models import ConsentRecord

logger = logging.getLogger(__name__)


class ConsentService:
    """
    Manages per-lead, per-channel consent records.
    Consent is checked by:
      - CommunicationService (before WhatsApp/SMS/Email dispatch)
      - WorkflowEngine (before automated outreach steps)
      - PolicyService (as part of CONSENT policy evaluation)
    """

    def __init__(self, db: AsyncSession):
        self._db = db

    async def _parent(self, lead_id, organization_id):
        from app.models.lead import Lead
        lead = await self._db.scalar(select(Lead).where(
            Lead.id == uuid.UUID(str(lead_id)),
            Lead.organization_id == uuid.UUID(str(organization_id)),
            Lead.deleted_at.is_(None),
        ).with_for_update().execution_options(populate_existing=True))
        if lead is None:
            raise ValueError("Consent parent is unavailable.")
        return lead

    async def has_consent(
        self,
        lead_id: str,
        organization_id: str,
        channel: str,          # WHATSAPP | SMS | EMAIL | VOICE | PUSH
        purpose: str = "marketing",
    ) -> bool:
        """
        Returns True if an active, non-expired consent record exists.
        Returns False if no consent, withdrawn, or expired.
        """
        from app.modules.global_.consent.effective import effective_consent
        allowed, _, _ = await effective_consent(self._db, lead_id, organization_id, channel, purpose)
        return allowed

    async def get_consent_status(
        self,
        lead_id: str,
        organization_id: str,
        channel: str,
        purpose: str = "marketing",
    ) -> str:
        """
        Returns consent status: GRANTED | DENIED | WITHDRAWN | EXPIRED | UNKNOWN
        """
        from app.modules.global_.consent.effective import effective_consent
        _, status, _ = await effective_consent(self._db, lead_id, organization_id, channel, purpose)
        return status

    async def grant_consent(
        self,
        lead_id: str,
        organization_id: str,
        channel: str,
        purpose: str,
        source: str,           # FORM | IMPORT | EXPLICIT | API | INFERRED
        expires_at: Optional[datetime] = None,
    ) -> ConsentRecord:
        """Grant or update consent for a lead+channel+purpose."""
        lead = await self._parent(lead_id, organization_id)
        if (lead.pipeline_stage or "").upper() == "DO_NOT_CONTACT":
            raise ValueError("Explicit re-consent review is required for a suppressed contact.")
        if source.upper() == "INFERRED":
            raise ValueError("Inferred consent cannot authorize outreach.")
        now = datetime.now(timezone.utc)

        # Check for existing record to update
        existing = await self._get_latest_consent(lead_id, organization_id, channel, purpose)
        if existing:
            existing.status = "GRANTED"
            existing.source = source
            existing.granted_at = now
            existing.withdrawn_at = None
            existing.expires_at = expires_at
            await self._db.flush()
            logger.info(f"[Consent] Updated GRANTED: lead={lead_id} channel={channel} purpose={purpose}")
            return existing

        record = ConsentRecord(
            lead_id=uuid.UUID(str(lead_id)),
            organization_id=uuid.UUID(str(organization_id)),
            channel=channel,
            status="GRANTED",
            purpose=purpose,
            source=source,
            granted_at=now,
            expires_at=expires_at,
        )
        self._db.add(record)
        await self._db.flush()
        logger.info(f"[Consent] GRANTED: lead={lead_id} channel={channel} purpose={purpose}")
        return record

    async def withdraw_consent(
        self,
        lead_id: str,
        organization_id: str,
        channel: str,
        purpose: str = "marketing",
    ) -> bool:
        """Mark consent as withdrawn. Communication must stop immediately."""
        from app.modules.global_.consent.withdrawal import suppress_contact
        await suppress_contact(self._db, lead_id, organization_id)
        return True

    async def deny_consent(
        self,
        lead_id: str,
        organization_id: str,
        channel: str,
        purpose: str = "marketing",
    ) -> ConsentRecord:
        """Mark consent as explicitly denied."""
        await self._parent(lead_id, organization_id)
        now = datetime.now(timezone.utc)
        record = ConsentRecord(
            lead_id=uuid.UUID(str(lead_id)),
            organization_id=uuid.UUID(str(organization_id)),
            channel=channel,
            status="DENIED",
            purpose=purpose,
            source="EXPLICIT",
        )
        self._db.add(record)
        await self._db.flush()
        logger.info(f"[Consent] DENIED: lead={lead_id} channel={channel} purpose={purpose}")
        return record

    async def _get_active_consent(
        self,
        lead_id: str,
        organization_id: str,
        channel: str,
        purpose: str,
    ) -> Optional[ConsentRecord]:
        now = datetime.now(timezone.utc)
        stmt = (
            select(ConsentRecord)
            .where(and_(
                ConsentRecord.lead_id == uuid.UUID(str(lead_id)),
                ConsentRecord.organization_id == uuid.UUID(str(organization_id)),
                ConsentRecord.channel == channel,
                ConsentRecord.purpose == purpose,
                ConsentRecord.status == "GRANTED",
                ConsentRecord.withdrawn_at.is_(None),
            ))
            .order_by(ConsentRecord.created_at.desc())
            .limit(1)
        )
        result = await self._db.execute(stmt)
        record = result.scalar_one_or_none()

        if record and record.expires_at and (record.expires_at.replace(tzinfo=timezone.utc) if record.expires_at.tzinfo is None else record.expires_at) < now:
            return None
        return record

    async def _get_latest_consent(
        self,
        lead_id: str,
        organization_id: str,
        channel: str,
        purpose: str,
    ) -> Optional[ConsentRecord]:
        stmt = (
            select(ConsentRecord)
            .where(and_(
                ConsentRecord.lead_id == uuid.UUID(str(lead_id)),
                ConsentRecord.organization_id == uuid.UUID(str(organization_id)),
                ConsentRecord.channel == channel,
                ConsentRecord.purpose == purpose,
            ))
            .order_by(ConsentRecord.created_at.desc())
            .limit(1)
        )
        result = await self._db.execute(stmt)
        return result.scalar_one_or_none()
