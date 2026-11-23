"""Bounded scoped expiry release; commercial links always require review."""
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select, or_

from app.models.broker import Broker
from app.models.organization import Organization, OrganizationMember
from app.models.inventory_models import ProjectUnit, RealEstateProject
from app.models.property_models import PropertyListing
from app.infrastructure.security.tenant_scope import tenant_owned


class ReservationExpiryService:
    def __init__(self, db):
        self.db = db

    async def release_expired(self, organization_id, actor_id, *, limit=50):
        """Flush one atomic bounded batch; the caller owns commit and rollback."""
        if type(limit) is not int or not 1 <= limit <= 100:
            raise HTTPException(422, "Expiry batch limit must be 1 through 100 whole units")
        if self.db.get_bind().dialect.name != 'postgresql':
            raise HTTPException(503, "Expiry release requires PostgreSQL transaction locks")
        async with self.db.begin_nested():
            role = await self.db.scalar(select(OrganizationMember.role).join(Organization,
                Organization.id == OrganizationMember.organization_id).join(Broker,
                Broker.id == OrganizationMember.broker_id).where(
                    OrganizationMember.organization_id == organization_id,
                    OrganizationMember.broker_id == actor_id,
                    Organization.deleted_at.is_(None), Broker.onboarding_status != 'SUSPENDED'))
            if (role or '').lower() not in {'owner', 'admin', 'manager'}:
                raise HTTPException(403, "Current inventory manager permission required")
            now = datetime.now(timezone.utc)
            due = select(ProjectUnit.id, ProjectUnit.project_id).join(RealEstateProject,
                RealEstateProject.id == ProjectUnit.project_id).where(
                    ProjectUnit.organization_id == organization_id,
                    RealEstateProject.organization_id == organization_id,
                    ProjectUnit.deleted_at.is_(None), RealEstateProject.deleted_at.is_(None),
                    ProjectUnit.inventory_status == 'reserved',
                    ProjectUnit.reservation_expires_at <= now)
            commercial = or_(ProjectUnit.reserved_by_deal_id.is_not(None),
                ProjectUnit.booked_by_deal_id.is_not(None), ProjectUnit.channel_partner_id.is_not(None))
            # Commercial holds cannot starve the separate eligible release batch.
            review = (await self.db.execute(due.where(commercial).order_by(
                ProjectUnit.project_id, ProjectUnit.id).limit(limit + 1))).all()
            candidates = (await self.db.execute(due.where(
                ProjectUnit.reserved_by_deal_id.is_(None), ProjectUnit.booked_by_deal_id.is_(None),
                ProjectUnit.channel_partner_id.is_(None)).order_by(
                    ProjectUnit.project_id, ProjectUnit.id).limit(limit + 1))).all()
            result = {'released_count': 0, 'released_unit_ids': [],
                'review_required': [{'unit_id': str(row.id), 'reason': 'COMMERCIAL_REVIEW_REQUIRED'}
                    for row in review[:limit]],
                'has_more_releases': len(candidates) > limit,
                'has_more_reviews': len(review) > limit, 'skipped_count': 0,
                'financial_actions_performed': False}
            for row in candidates[:limit]:
                # Match the canonical parent-before-unit lock order. Re-read under
                # lock: another cleanup or a new reservation may have won the race.
                project = await self.db.scalar(select(RealEstateProject).where(
                    RealEstateProject.id == row.project_id,
                    RealEstateProject.organization_id == organization_id,
                    RealEstateProject.deleted_at.is_(None)).with_for_update(key_share=True)
                    .execution_options(populate_existing=True))
                unit = await self.db.scalar(select(ProjectUnit).where(ProjectUnit.id == row.id,
                    ProjectUnit.organization_id == organization_id, ProjectUnit.deleted_at.is_(None))
                    .with_for_update().execution_options(populate_existing=True))
                if project is None or unit is None or unit.project_id != row.project_id:
                    result['skipped_count'] += 1
                    continue
                if unit.inventory_status != 'reserved' or unit.reservation_expires_at is None or unit.reservation_expires_at > now:
                    result['skipped_count'] += 1
                    continue
                reason = None
                if unit.reserved_by_deal_id or unit.booked_by_deal_id or unit.channel_partner_id:
                    reason = 'COMMERCIAL_REVIEW_REQUIRED'
                elif unit.property_listing_id:
                    listing = await self.db.scalar(select(PropertyListing).where(
                        PropertyListing.id == unit.property_listing_id,
                        PropertyListing.deleted_at.is_(None),
                        tenant_owned(PropertyListing, organization_id, actor_id)).with_for_update()
                        .execution_options(populate_existing=True))
                    if listing is None or listing.status != 'reserved':
                        reason = 'LINKED_INVENTORY_REVIEW_REQUIRED'
                if reason:
                    result['review_required'].append({'unit_id': str(unit.id), 'reason': reason})
                    continue
                from app.modules.inventory.service import UnitService
                await UnitService(self.db).transition_status(organization_id, unit.id, 'available',
                    actor_id=actor_id, actor_type='system', reason='reservation_ttl_expired')
                result['released_unit_ids'].append(str(unit.id))
            # Refresh each affected stock count once. Expiry does not establish a
            # price/currency contract or authorize the legacy monetary roll-up.
            from app.modules.inventory.service import InventorySnapshotService
            affected = {row.project_id for row in candidates[:limit]
                if str(row.id) in result['released_unit_ids']}
            for project_id in sorted(affected, key=str):
                await InventorySnapshotService(self.db).materialize_snapshot(
                    organization_id, project_id, include_price_range=False)
            result['released_count'] = len(result['released_unit_ids'])
            return result
