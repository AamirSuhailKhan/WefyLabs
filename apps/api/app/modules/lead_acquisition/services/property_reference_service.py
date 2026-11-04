"""Resolve portal references without treating external codes as internal IDs."""
from dataclasses import dataclass
from typing import Optional
import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.tenancy.scope import require_organization_id
from app.models.organization import Organization
from app.models.property_models import PropertyListing


@dataclass(frozen=True)
class PropertyReferenceResolution:
    property_id: Optional[str]
    submitted_reference: Optional[str]
    status: str


async def resolve_property_reference(db: AsyncSession, organization_id, reference) -> PropertyReferenceResolution:
    org_uuid = require_organization_id(organization_id)
    if reference is None or reference == '':
        return PropertyReferenceResolution(None, None, 'missing')
    if isinstance(reference, bool) or not isinstance(reference, (str, int)):
        return PropertyReferenceResolution(None, None, 'invalid')
    text = str(reference).strip()
    if not text:
        return PropertyReferenceResolution(None, None, 'missing')
    submitted = text[:255]
    if len(text) > 50:
        return PropertyReferenceResolution(None, submitted, 'unresolved')
    candidates = [PropertyListing.property_code == text]
    try:
        candidates.append(PropertyListing.id == uuid.UUID(text))
    except ValueError:
        pass
    matches = list((await db.scalars(select(PropertyListing.id).join(
        Organization, Organization.id == PropertyListing.organization_id,
    ).where(
        PropertyListing.organization_id == org_uuid, PropertyListing.deleted_at.is_(None),
        Organization.deleted_at.is_(None), or_(*candidates),
    ).limit(2))).all())
    if len(matches) == 1:
        return PropertyReferenceResolution(str(matches[0]), submitted, 'matched')
    return PropertyReferenceResolution(None, submitted, 'ambiguous' if matches else 'unresolved')
