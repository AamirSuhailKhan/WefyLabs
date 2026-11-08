"""Revalidate the reviewed listing snapshot immediately before contact.

This checks current CRM availability and price, not legal title, listing rights
or independent developer verification. Those remain separate evidence gates.
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import select

from app.infrastructure.security.tenant_scope import tenant_owned
from app.models.property_models import PropertyListing
from app.modules.global_.currencies.fx_snapshot import SUPPORTED_CODES

PROPERTY_ACTIONS = {"SEND_PROPERTY_DETAILS", "SEND_PROPERTY_RECOMMENDATIONS", "OFFER_VIEWING",
                    "BOOK_VIEWING", "CONFIRM_VIEWING", "VIEWING_REMINDER"}


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


async def validate_inventory(db, organization_id, broker_id, summaries, *, required=False):
    if not summaries:
        if required:
            raise ValueError("Property contact requires a reviewed listing reference.")
        return
    if len(summaries) > 20:
        raise ValueError("Too many listing references.")
    now = datetime.now(timezone.utc)
    # Stable lock order prevents mixed-property approvals deadlocking one another.
    try:
        snapshots = sorted([(uuid.UUID(str(row['property_id'])), row) for row in summaries], key=lambda pair:pair[0])
    except (KeyError, TypeError, ValueError):
        raise ValueError("A listing reference is invalid.") from None
    for property_id, snapshot in snapshots:
        prop = await db.scalar(select(PropertyListing).where(
            PropertyListing.id == property_id, PropertyListing.deleted_at.is_(None),
            tenant_owned(PropertyListing, organization_id, broker_id),
        ).with_for_update().execution_options(populate_existing=True))
        if prop is None or prop.status != 'available':
            raise ValueError("A reviewed listing is no longer available.")
        if (prop.listing_end and utc(prop.listing_end) <= now) or (prop.listing_start and utc(prop.listing_start) > now):
            raise ValueError("The listing publication period is not current.")
        try:
            actual, reviewed = Decimal(str(prop.price)), Decimal(str(snapshot['price']))
        except (KeyError, InvalidOperation, TypeError, ValueError):
            raise ValueError("The reviewed listing price is unavailable.") from None
        if not actual.is_finite() or not reviewed.is_finite() or actual <= 0 or actual != reviewed:
            raise ValueError("The listing price changed; a new review is required.")
        currency = (snapshot.get('currency') or '').upper()
        if currency not in SUPPORTED_CODES or currency != (prop.currency_code or '').upper():
            raise ValueError("The listing currency changed or is unavailable.")
