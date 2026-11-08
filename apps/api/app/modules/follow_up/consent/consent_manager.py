"""
Consent Management & Compliance Engine
======================================
Tracks granular per-channel, per-purpose customer consent.
Enforces fail-closed rules: if consent cannot be verified, outbound marketing is blocked.
"""

import logging
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession


logger = logging.getLogger(__name__)

class ConsentManager:
    """
    Manages customer communication consent records and verifies outbound permissions.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def verify_consent(
        self, lead_id: str, channel: str, purpose: str = "MARKETING_AND_FOLLOWUP",
        *, organization_id: str,
    ) -> bool:
        from app.modules.global_.consent.effective import effective_consent
        allowed, _, _ = await effective_consent(self.db, lead_id, organization_id, channel, purpose)
        return allowed

    async def record_opt_out(self, lead_id: str, organization_id: str, channel: Optional[str] = None) -> None:
        # Conservative global suppression applies even to a channel-specific STOP.
        from app.modules.global_.consent.withdrawal import suppress_contact
        await suppress_contact(self.db, lead_id, organization_id)
        await self.db.commit()
