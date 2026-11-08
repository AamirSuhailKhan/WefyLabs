"""
Part 21.5 — Communication Consent Guard
=======================================
Enforces granular per-channel, per-purpose customer consent.
Never assumes consent. Fail-closed on revoked/denied/unknown consent.

Part 12 note: *first-party* surfaces (the in-product web / in-app chat the
customer is actively using) are not marketing channels, so they do not require a
separate marketing opt-in. This exemption is deliberately narrow: an explicit
opt-out / denial / revocation on any channel still blocks first-party contact too
(the global opt-out check runs first and is unaffected).
"""
import logging
from typing import Tuple, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.sales_action.taxonomies import CommunicationChannel, ConsentStatus

logger = logging.getLogger(__name__)

# CommunicationChannel values that represent a first-party surface the customer is
# already interacting with in-product. These are not marketing channels.
FIRST_PARTY_CHANNELS = {"IN_APP", "WEB", "WEBCHAT"}


class ConsentGuard:
    """
    Evaluates customer communication consent records.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def evaluate_consent(
        self,
        lead_id: str,
        organization_id: str,
        channel: CommunicationChannel,
        purpose: str = "MARKETING_AND_FOLLOWUP",
        is_direct_customer_inquiry: bool = False,
    ) -> Tuple[bool, ConsentStatus, Optional[str]]:
        """
        Evaluates consent for outbound communication.
        Returns (is_permitted, consent_status, reason_if_blocked).
        """
        from app.modules.global_.consent.effective import effective_consent
        allowed, status, reason = await effective_consent(
            self.db, lead_id, organization_id, channel, purpose,
            allow_first_party=True, direct_inquiry=is_direct_customer_inquiry,
        )
        return allowed, ConsentStatus(status), reason
