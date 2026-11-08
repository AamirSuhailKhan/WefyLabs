"""Allow only persisted, current account-security email requests on this queue.

Lead outreach must use the tenant-scoped conversation queue instead.
"""
import uuid
from datetime import datetime, timezone

from app.models.broker import Broker
from app.models.invitation_models import OrganizationInvitation, PasswordResetToken


async def validate_system_email(db, data):
    try:
        reference = uuid.UUID(str(data.get("reference_id")))
    except (TypeError, ValueError):
        return False
    purpose, recipient = data.get("purpose"), (data.get("recipient") or "").strip().lower()
    if purpose == "PASSWORD_RESET":
        row = await db.get(PasswordResetToken, reference)
        if row is None or row.used_at is not None:
            return False
        broker = await db.get(Broker, row.broker_id)
        if broker is None or (broker.email or "").lower() != recipient:
            return False
    elif purpose == "TEAM_INVITATION":
        row = await db.get(OrganizationInvitation, reference)
        if row is None or row.status != "pending" or row.email.lower() != recipient:
            return False
    else:
        return False
    expiry = row.expires_at
    expiry = expiry.replace(tzinfo=timezone.utc) if expiry.tzinfo is None else expiry
    return expiry > datetime.now(timezone.utc)
