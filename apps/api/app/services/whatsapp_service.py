"""Legacy helpers; outbound contact requires the canonical tenant/consent queue."""
import logging
import re

logger = logging.getLogger(__name__)

def normalize_to_digits_only(phone: str) -> str:
    """Strips all non-digit characters and ensures country code."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 10 and digits[0] in "6789":
        digits = f"91{digits}"
    return digits

async def send_message(to_phone: str, message: str, message_type: str = "text") -> bool:
    """Unscoped legacy calls cannot authorize contact or claim provider success."""
    logger.warning("Legacy unscoped WhatsApp send blocked; use CommunicationHub with current consent")
    return False
