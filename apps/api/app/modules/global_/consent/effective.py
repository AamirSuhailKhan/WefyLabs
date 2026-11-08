"""One conservative decision across both persisted consent stores.

An explicit denial in either store suppresses every channel. Grants apply only
to their channel and purpose; a grant never erases an existing withdrawal.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app.models.follow_up_models import CommunicationConsent
from app.models.global_models import ConsentRecord

DENIED = {"OPTED_OUT", "DENIED", "REVOKED", "WITHDRAWN"}
GRANTED = {"OPTED_IN", "GRANTED"}
FIRST_PARTY = {"IN_APP", "WEB", "WEBCHAT"}


def aware(value):
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


async def effective_consent(db, lead_id, organization_id, channel, purpose="marketing",
                            *, allow_first_party=False, direct_inquiry=False):
    try:
        lead_pk, org_pk = uuid.UUID(str(lead_id)), uuid.UUID(str(organization_id))
    except (TypeError, ValueError):
        return False, "UNKNOWN", "Consent parent identifiers are invalid."
    channel = str(getattr(channel, "value", channel)).upper()
    purpose = str(purpose).upper()
    purposes = {purpose, "ALL"}
    if purpose in {"MARKETING", "MARKETING_AND_FOLLOWUP"}:
        purposes.update({"MARKETING", "MARKETING_AND_FOLLOWUP"})
    legacy = (await db.execute(select(CommunicationConsent).where(
        CommunicationConsent.lead_id == str(lead_pk),
        CommunicationConsent.organization_id == str(org_pk),
    ).execution_options(populate_existing=True))).scalars().all()
    current = (await db.execute(select(ConsentRecord).where(
        ConsentRecord.lead_id == lead_pk, ConsentRecord.organization_id == org_pk,
    ).execution_options(populate_existing=True))).scalars().all()
    rows = list(legacy) + list(current)
    if any((row.status or "").upper() in DENIED or
           getattr(row, "withdrawn_at", None) or getattr(row, "withdrawn_timestamp", None) for row in rows):
        status = "DENIED" if any((row.status or "").upper() in {"OPTED_OUT", "DENIED"} for row in rows) else "REVOKED"
        return False, status, "Customer withdrawal or denial is recorded."
    relevant = [row for row in rows if (row.channel or "").upper() in {channel, "ALL"}
                and (row.purpose or "").upper() in purposes]
    now = datetime.now(timezone.utc)
    for row in relevant:
        expiry = aware(getattr(row, "expires_at", None))
        if (row.status or "").upper() == "EXPIRED" or (expiry and expiry <= now):
            return False, "EXPIRED", "Customer consent has expired."
        if (row.status or "").upper() not in GRANTED or (row.source or "").upper() == "INFERRED":
            return False, "UNKNOWN", "Explicit consent has not been verified."
    if relevant or (allow_first_party and channel in FIRST_PARTY) or direct_inquiry:
        return True, "GRANTED", None
    return False, "UNKNOWN", "No explicit opt-in is recorded for this channel and purpose."
