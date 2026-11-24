"""
Part 19 — Supply Side Inventory Service
========================================
Core business logic for the supply-side OS:
  - Developer CRUD
  - Project CRUD + status lifecycle
  - Phase / Building / Floor / Unit hierarchy management
  - Atomic unit reservation (with idempotency and database locking)
  - Unit status state machine enforcement
  - Price book versioning and publication
  - Channel partner registration, KYC, and project agreements
  - CP commission ledger
  - Inventory availability snapshot materialization

Design rules (from Part 17/18 precedent):
  - No autonomous financial mutations.
  - All state changes write an OutboxEvent atomically.
  - All state changes write an append-only status log.
  - Decimal arithmetic only (never float).
  - Tenant isolation enforced on every query via organization_id.
  - Project and unit database locks last through the caller transaction.
"""
from __future__ import annotations

import logging
import hashlib
import json
import secrets
import uuid
from datetime import datetime, timezone, date, timedelta
from decimal import Decimal
from typing import Optional, List, Dict, Any, Tuple

from fastapi import HTTPException
from sqlalchemy import select, and_, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import OperationalError, IntegrityError

from app.models.inventory_models import (
    RealEstateDeveloper, RealEstateProject, ProjectUnit, ProjectUnitStatusLog, ProjectPriceBook,
    PriceBookEntry, ChannelPartner, ChannelPartnerProjectAgreement,
    ChannelPartnerCommission, InventoryAvailabilitySnapshot,
    UnitInventoryStatus, DeveloperStatus, ProjectStatus, PriceBookStatus,
    ChannelPartnerStatus, ChannelPartnerTier,
)
from app.infrastructure.outbox.outbox_service import OutboxService

logger = logging.getLogger("wefylabs.inventory.service")

# ---------------------------------------------------------------------------
# Helper: generate human-readable codes
# ---------------------------------------------------------------------------

def _generate_code(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(3).upper()}"


# ---------------------------------------------------------------------------
# 1. DeveloperService
# ---------------------------------------------------------------------------

class DeveloperService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_developer(self, organization_id: uuid.UUID, broker_id: uuid.UUID, data: Dict[str, Any]) -> RealEstateDeveloper:
        code = data.get("developer_code") or _generate_code("DEV")
        dev = RealEstateDeveloper(
            organization_id=organization_id,
            broker_id=broker_id,
            developer_code=code,
            legal_name=data["legal_name"],
            trade_name=data.get("trade_name"),
            logo_url=data.get("logo_url"),
            rera_number=data.get("rera_number"),
            gst_number=data.get("gst_number"),
            pan_number=data.get("pan_number"),
            cin_number=data.get("cin_number"),
            primary_email=data.get("primary_email"),
            primary_phone=data.get("primary_phone"),
            website_url=data.get("website_url"),
            address=data.get("address"),
            city=data.get("city"),
            state=data.get("state"),
            country_code=data.get("country_code", "IN"),
            years_in_business=data.get("years_in_business"),
            status=DeveloperStatus.ACTIVE,
            notes=data.get("notes"),
            extended_fields=data.get("extended_fields"),
        )
        self.db.add(dev)
        await self.db.flush()
        logger.info(f"[Developer] Created {dev.developer_code} org={organization_id}")
        return dev

    async def get_developer(self, org_id: uuid.UUID, developer_id: uuid.UUID) -> RealEstateDeveloper:
        result = await self.db.execute(
            select(RealEstateDeveloper).where(
                and_(RealEstateDeveloper.id == developer_id,
                     RealEstateDeveloper.organization_id == org_id,
                     RealEstateDeveloper.deleted_at.is_(None))
            )
        )
        dev = result.scalar_one_or_none()
        if not dev:
            raise HTTPException(status_code=404, detail="Developer not found")
        return dev

    async def list_developers(self, org_id: uuid.UUID, status: Optional[str] = None, limit: int = 50, offset: int = 0) -> Tuple[List[RealEstateDeveloper], int]:
        q = select(RealEstateDeveloper).where(
            and_(RealEstateDeveloper.organization_id == org_id,
                 RealEstateDeveloper.deleted_at.is_(None))
        )
        if status:
            q = q.where(RealEstateDeveloper.status == status)
        count_q = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_q)).scalar() or 0
        items = (await self.db.execute(q.order_by(RealEstateDeveloper.legal_name).offset(offset).limit(limit))).scalars().all()
        return list(items), total

    async def update_developer(self, org_id: uuid.UUID, developer_id: uuid.UUID, data: Dict[str, Any]) -> RealEstateDeveloper:
        dev = await self.get_developer(org_id, developer_id)
        allowed = ["legal_name", "trade_name", "logo_url", "rera_number", "gst_number",
                   "pan_number", "cin_number", "primary_email", "primary_phone", "website_url",
                   "address", "city", "state", "country_code", "years_in_business", "status",
                   "notes", "extended_fields", "rating"]
        for k, v in data.items():
            if k in allowed and v is not None:
                setattr(dev, k, v)
        dev.updated_at = datetime.now(timezone.utc)
        await self.db.flush()
        return dev


# ---------------------------------------------------------------------------
# 2. ProjectService
# ---------------------------------------------------------------------------

class ProjectService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_project(self, organization_id: uuid.UUID, broker_id: uuid.UUID, data: Dict[str, Any]) -> RealEstateProject:
        code = data.get("project_code") or _generate_code("PRJ")
        project = RealEstateProject(
            organization_id=organization_id,
            broker_id=broker_id,
            developer_id=data.get("developer_id"),
            project_code=code,
            project_name=data["project_name"],
            slug=data.get("slug"),
            tagline=data.get("tagline"),
            description=data.get("description"),
            hero_image_url=data.get("hero_image_url"),
            brochure_url=data.get("brochure_url"),
            project_type=data.get("project_type", "residential"),
            transaction_type=data.get("transaction_type", "primary_sale"),
            status=data.get("status", ProjectStatus.ANNOUNCED),
            rera_number=data.get("rera_number"),
            address=data.get("address"),
            micro_market=data.get("micro_market"),
            locality=data.get("locality"),
            city=data.get("city"),
            state=data.get("state"),
            country_code=data.get("country_code", "IN"),
            postal_code=data.get("postal_code"),
            latitude=Decimal(str(data["latitude"])) if data.get("latitude") else None,
            longitude=Decimal(str(data["longitude"])) if data.get("longitude") else None,
            price_min=Decimal(str(data["price_min"])) if data.get("price_min") else None,
            price_max=Decimal(str(data["price_max"])) if data.get("price_max") else None,
            currency=data.get("currency", "INR"),
            cp_commission_pct=Decimal(str(data["cp_commission_pct"])) if data.get("cp_commission_pct") else None,
            amenities=data.get("amenities", []),
            highlights=data.get("highlights", []),
            unit_configs=data.get("unit_configs", []),
            area_range=data.get("area_range"),
            notes=data.get("notes"),
            extended_fields=data.get("extended_fields"),
        )
        self.db.add(project)
        await self.db.flush()
        logger.info(f"[Project] Created {project.project_code} org={organization_id}")
        return project

    async def get_project(self, org_id: uuid.UUID, project_id: uuid.UUID) -> RealEstateProject:
        result = await self.db.execute(
            select(RealEstateProject).where(
                and_(RealEstateProject.id == project_id,
                     RealEstateProject.organization_id == org_id,
                     RealEstateProject.deleted_at.is_(None))
            )
        )
        proj = result.scalar_one_or_none()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        return proj

    async def list_projects(
        self, org_id: uuid.UUID, status: Optional[str] = None,
        city: Optional[str] = None, project_type: Optional[str] = None,
        limit: int = 50, offset: int = 0
    ) -> Tuple[List[RealEstateProject], int]:
        q = select(RealEstateProject).where(
            and_(RealEstateProject.organization_id == org_id,
                 RealEstateProject.deleted_at.is_(None))
        )
        if status:
            q = q.where(RealEstateProject.status == status)
        if city:
            q = q.where(RealEstateProject.city.ilike(f"%{city}%"))
        if project_type:
            q = q.where(RealEstateProject.project_type == project_type)
        count_q = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_q)).scalar() or 0
        items = (await self.db.execute(q.order_by(RealEstateProject.project_name).offset(offset).limit(limit))).scalars().all()
        return list(items), total

    async def update_project_inventory_counters(self, project_id: uuid.UUID) -> None:
        """Recompute and update denormalized unit counters on the project."""
        counts = (await self.db.execute(
            select(
                ProjectUnit.inventory_status,
                func.count(ProjectUnit.id).label("cnt")
            ).where(
                and_(ProjectUnit.project_id == project_id,
                     ProjectUnit.organization_id == select(RealEstateProject.organization_id).where(
                         RealEstateProject.id == project_id).scalar_subquery(),
                     ProjectUnit.deleted_at.is_(None))
            ).group_by(ProjectUnit.inventory_status)
        )).all()
        totals: Dict[str, int] = {row.inventory_status: row.cnt for row in counts}
        total = sum(totals.values())
        await self.db.execute(
            update(RealEstateProject)
            .where(RealEstateProject.id == project_id)
            .values(
                total_units=total,
                available_units=totals.get(UnitInventoryStatus.AVAILABLE, 0),
                sold_units=totals.get(UnitInventoryStatus.SOLD, 0),
                reserved_units=totals.get(UnitInventoryStatus.RESERVED, 0),
                updated_at=datetime.now(timezone.utc),
            )
        )


# ---------------------------------------------------------------------------
# 3. UnitService (core inventory state machine)
# ---------------------------------------------------------------------------

class UnitService:
    def __init__(self, db: AsyncSession, outbox: Optional[OutboxService] = None):
        self.db = db
        self.outbox = outbox

    async def create_unit(self, organization_id: uuid.UUID, broker_id: uuid.UUID, data: Dict[str, Any]) -> ProjectUnit:
        """Create only within current actor/parent scope; caller owns commit."""
        if self.db.get_bind().dialect.name == 'sqlite':
            connection = await self.db.connection()
            raw = await connection.get_raw_connection()
            if not raw.driver_connection.in_transaction:
                await connection.exec_driver_sql('BEGIN IMMEDIATE')
        try:
            async with self.db.begin_nested():
                from app.modules.inventory.unit_creation_scope import creation_scope
                values = await creation_scope(self.db, organization_id, broker_id, data)
                return await self._create_unit_scoped(organization_id, broker_id, values)
        except IntegrityError as exc:
            message = str(exc.orig)
            if ('uq_unit_code_per_project' in message
                or 'UNIQUE constraint failed: project_units.project_id, project_units.unit_code' in message):
                raise HTTPException(409, 'Unit code already exists in this project') from None
            raise

    async def _create_unit_scoped(self, organization_id, broker_id, data):
        code = data.get("unit_code") or _generate_code("UNIT")
        unit = ProjectUnit(
            organization_id=organization_id,
            broker_id=broker_id,
            project_id=data["project_id"],
            phase_id=data.get("phase_id"),
            building_id=data.get("building_id"),
            floor_id=data.get("floor_id"),
            property_listing_id=data.get("property_listing_id"),
            unit_code=code,
            unit_number=data["unit_number"],
            unit_type=data["unit_type"],
            floor_number=data.get("floor_number"),
            facing=data.get("facing"),
            carpet_area=Decimal(str(data["carpet_area"])) if data.get("carpet_area") else None,
            built_up_area=Decimal(str(data["built_up_area"])) if data.get("built_up_area") else None,
            super_built_up_area=Decimal(str(data["super_built_up_area"])) if data.get("super_built_up_area") else None,
            area_unit=data.get("area_unit", "sqft"),
            bedrooms=data.get("bedrooms", 0),
            bathrooms=data.get("bathrooms", 0),
            balconies=data.get("balconies", 0),
            parking_slots=data.get("parking_slots", 0),
            base_price=Decimal(str(data["base_price"])) if data.get("base_price") else None,
            price_per_sqft=Decimal(str(data["price_per_sqft"])) if data.get("price_per_sqft") else None,
            floor_rise_amount=Decimal(str(data["floor_rise_amount"])) if data.get("floor_rise_amount") else None,
            amenity_charges=Decimal(str(data["amenity_charges"])) if data.get("amenity_charges") else None,
            parking_charges=Decimal(str(data["parking_charges"])) if data.get("parking_charges") else None,
            total_price=Decimal(str(data["total_price"])) if data.get("total_price") else None,
            currency=data.get("currency", "INR"),
            inventory_status=UnitInventoryStatus.AVAILABLE,
            notes=data.get("notes"),
            extended_fields=data.get("extended_fields"),
        )
        self.db.add(unit)
        await self.db.flush()
        # Write initial status log
        log = await self._write_status_log(unit, previous=None, new=UnitInventoryStatus.AVAILABLE,
            reason="unit_created", actor_id=broker_id, actor_type="user")
        await self.db.flush()
        await ProjectService(self.db).update_project_inventory_counters(unit.project_id)
        await InventorySnapshotService(self.db).materialize_snapshot(organization_id,unit.project_id,
            include_price_range=False)
        event = await OutboxService.record_event(self.db, tenant_id=str(organization_id),
            event_type='inventory.unit.created', aggregate_type='unit', aggregate_id=str(unit.id),
            payload={'unit_id':str(unit.id),'project_id':str(unit.project_id),
                'organization_id':str(organization_id),'actor_id':str(broker_id),
                'inventory_status':unit.inventory_status},
            idempotency_key=f'inventory-create:{unit.id}')
        log.outbox_event_id = event.id
        await self.db.flush()
        logger.info(f"[Unit] Created {unit.unit_code} project={data['project_id']}")
        return unit

    async def get_unit(self, org_id: uuid.UUID, unit_id: uuid.UUID, *, for_update=False) -> ProjectUnit:
        query = select(ProjectUnit).where(
            ProjectUnit.id == unit_id, ProjectUnit.organization_id == org_id,
            ProjectUnit.deleted_at.is_(None),
        ).execution_options(populate_existing=True)
        if for_update:
            query = query.with_for_update()
        unit = (await self.db.execute(query)).scalar_one_or_none()
        if unit is None:
            raise HTTPException(status_code=404, detail="Unit not found")
        return unit

    async def list_units(
        self, org_id: uuid.UUID, project_id: uuid.UUID,
        inventory_status: Optional[str] = None,
        unit_type: Optional[str] = None,
        limit: int = 100, offset: int = 0
    ) -> Tuple[List[ProjectUnit], int]:
        q = select(ProjectUnit).where(
            and_(ProjectUnit.organization_id == org_id,
                 ProjectUnit.project_id == project_id,
                 ProjectUnit.deleted_at.is_(None))
        )
        if inventory_status:
            q = q.where(ProjectUnit.inventory_status == inventory_status)
        if unit_type:
            q = q.where(ProjectUnit.unit_type == unit_type)
        count_q = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_q)).scalar() or 0
        items = (await self.db.execute(q.order_by(ProjectUnit.floor_number, ProjectUnit.unit_number).offset(offset).limit(limit))).scalars().all()
        return list(items), total

    async def transition_status(
        self,
        org_id: uuid.UUID,
        unit_id: uuid.UUID,
        to_status: str,
        reason: Optional[str] = None,
        actor_id: Optional[uuid.UUID] = None,
        actor_type: str = "user",
        deal_id: Optional[uuid.UUID] = None,
        idempotency_key: Optional[str] = None,
        reservation_ttl_hours: int = 48,
        channel_partner_id: Optional[uuid.UUID] = None,
    ) -> ProjectUnit:
        """Serialize transitions until commit; roll back all effects on failure.

        The caller owns commit. The savepoint prevents a caught outbox/counter
        exception from leaving a partially successful transition to commit.
        """
        try:
            if self.db.get_bind().dialect.name == 'sqlite':
                connection = await self.db.connection()
                raw = await connection.get_raw_connection()
                if not raw.driver_connection.in_transaction:
                    # Legacy sqlite3 mode does not BEGIN before a SELECT or
                    # SAVEPOINT. An outermost savepoint would commit on release,
                    # escaping the caller rollback. Own a real write transaction.
                    await connection.exec_driver_sql('BEGIN IMMEDIATE')
            async with self.db.begin_nested():
                return await self._transition_locked(
                    org_id, unit_id, to_status, reason, actor_id, actor_type, deal_id,
                    idempotency_key, reservation_ttl_hours, channel_partner_id,
                )
        except OperationalError as exc:
            # SQLite has no row locks. A competing writer/snapshot conflict is
            # a failed transition, never a successful second reservation.
            if (self.db.get_bind().dialect.name == 'sqlite'
                and getattr(exc.orig, 'sqlite_errorcode', 0) & 255 in {5, 6}):
                raise HTTPException(409, "Concurrent inventory write; reload current state") from None
            raise

    async def _transition_locked(self, org_id, unit_id, to_status, reason, actor_id,
                                 actor_type, deal_id, idempotency_key,
                                 reservation_ttl_hours, channel_partner_id):
        from app.models.organization import Organization, OrganizationMember
        from app.models.broker import Broker
        from app.models.deal_models import Deal
        from app.models.property_models import PropertyListing
        from app.infrastructure.security.tenant_scope import tenant_owned

        if not isinstance(to_status, str) or to_status.strip().lower() not in UnitInventoryStatus.VALID_TRANSITIONS:
            raise HTTPException(422, "Invalid inventory status")
        to_status = to_status.strip().lower()
        if reason is not None and (not isinstance(reason, str) or len(reason) > 255):
            raise HTTPException(422, "Reason must contain at most 255 characters")
        if type(reservation_ttl_hours) is not int or not 1 <= reservation_ttl_hours <= 168:
            raise HTTPException(422, "Reservation lifetime must be 1 to 168 whole hours")
        if to_status == UnitInventoryStatus.RESERVED and (
            not isinstance(idempotency_key, str) or not idempotency_key.strip()
            or len(idempotency_key) > 128
        ):
            raise HTTPException(422, "A reservation idempotency key is required (1 to 128 characters)")

        # Lock the parent before the unit: different units share counter writes.
        # NO KEY UPDATE also allows ordinary FK references to the project.
        project_id = await self.db.scalar(select(ProjectUnit.project_id).where(
            ProjectUnit.id == unit_id, ProjectUnit.organization_id == org_id,
            ProjectUnit.deleted_at.is_(None),
        ))
        if project_id is None:
            raise HTTPException(404, "Unit not found")
        project = await self.db.scalar(select(RealEstateProject).where(
            RealEstateProject.id == project_id, RealEstateProject.organization_id == org_id,
            RealEstateProject.deleted_at.is_(None),
        ).with_for_update(key_share=True).execution_options(populate_existing=True))
        if project is None:
            raise HTTPException(404, "Unit project unavailable")
        unit = await self.get_unit(org_id, unit_id, for_update=True)
        if unit.project_id != project_id:
            raise HTTPException(409, "Unit project changed; reload inventory")
        actor_id = actor_id or unit.broker_id
        role = await self.db.scalar(select(OrganizationMember.role).join(Organization,
            Organization.id == OrganizationMember.organization_id).join(Broker,
            Broker.id == OrganizationMember.broker_id).where(
            OrganizationMember.organization_id == org_id, OrganizationMember.broker_id == actor_id,
            Organization.deleted_at.is_(None), Broker.onboarding_status != "SUSPENDED",
        ).with_for_update(read=True, of=OrganizationMember))
        if not role or role.lower() not in {'owner', 'admin', 'manager', 'agent'}:
            raise HTTPException(403, "Current inventory write permission required")
        if role.lower() == 'agent' and actor_id != unit.broker_id:
            raise HTTPException(403, "Unit is assigned to another agent")
        if (to_status in {UnitInventoryStatus.RESERVED, UnitInventoryStatus.BOOKED,
                         UnitInventoryStatus.ALLOCATED, UnitInventoryStatus.SOLD}
            and actor_type not in {'user', 'human'}):
            raise HTTPException(403, "Human inventory action required; AI may only recommend")

        listing = None
        if unit.property_listing_id:
            listing = await self.db.scalar(select(PropertyListing).where(
                PropertyListing.id == unit.property_listing_id,
                tenant_owned(PropertyListing, org_id, actor_id), PropertyListing.deleted_at.is_(None),
            ).with_for_update().execution_options(populate_existing=True))
            if listing is None:
                raise HTTPException(404, "Linked listing unavailable")
        if deal_id:
            deal = await self.db.scalar(select(Deal).where(
                Deal.id == deal_id, Deal.organization_id == org_id, Deal.deleted_at.is_(None),
            ).with_for_update(key_share=True).execution_options(populate_existing=True))
            if deal is None:
                raise HTTPException(404, "Deal unavailable")
            if deal.property_id and deal.property_id != unit.property_listing_id:
                raise HTTPException(409, "Deal belongs to another listing")
        if channel_partner_id:
            partner = await self.db.scalar(select(ChannelPartner).where(
                ChannelPartner.id == channel_partner_id, ChannelPartner.organization_id == org_id,
                ChannelPartner.deleted_at.is_(None),
                ChannelPartner.status.in_([ChannelPartnerStatus.ACTIVE, ChannelPartnerStatus.KYC_VERIFIED]),
            ).with_for_update(key_share=True))
            if partner is None:
                raise HTTPException(404, "Channel partner unavailable")

        if (to_status in {UnitInventoryStatus.BOOKED, UnitInventoryStatus.ALLOCATED}
            and unit.reserved_by_deal_id and unit.reserved_by_deal_id != deal_id):
            raise HTTPException(409, "Reservation belongs to another deal")
        if (to_status == UnitInventoryStatus.SOLD and unit.booked_by_deal_id
            and unit.booked_by_deal_id != deal_id):
            raise HTTPException(409, "Booking belongs to another deal")

        if unit.inventory_status == UnitInventoryStatus.RESERVED and to_status in {
            UnitInventoryStatus.RESERVED, UnitInventoryStatus.BOOKED,
            UnitInventoryStatus.ALLOCATED, UnitInventoryStatus.SOLD,
        }:
            expiry = unit.reservation_expires_at
            if expiry is not None and expiry.tzinfo is None and self.db.get_bind().dialect.name == 'sqlite':
                # sqlite drops offsets from this UTC-only application timestamp.
                expiry = expiry.replace(tzinfo=timezone.utc)
            if expiry is None or expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
                raise HTTPException(409, "Reservation expired or expiry is unknown; release or review it before a new action")

        metadata = None
        if to_status == UnitInventoryStatus.RESERVED:
            request = dict(organization_id=str(org_id), unit_id=str(unit_id), project_id=str(project_id),
                listing_id=str(unit.property_listing_id), actor_id=str(actor_id), actor_type=actor_type,
                deal_id=str(deal_id), partner_id=str(channel_partner_id), ttl=reservation_ttl_hours, reason=reason)
            fingerprint = hashlib.sha256(json.dumps(request, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            prior = await self.db.scalar(select(ProjectUnitStatusLog).where(
                ProjectUnitStatusLog.organization_id == org_id, ProjectUnitStatusLog.unit_id == unit_id,
                ProjectUnitStatusLog.new_status == UnitInventoryStatus.RESERVED,
                ProjectUnitStatusLog.metadata_json['reservation_key'].as_string() == idempotency_key,
            ).limit(1))
            if prior or unit.last_reservation_idempotency_key == idempotency_key:
                if (prior is None or (prior.metadata_json or {}).get('request_sha256') != fingerprint
                    or unit.last_reservation_idempotency_key != idempotency_key
                    or unit.inventory_status != UnitInventoryStatus.RESERVED):
                    raise HTTPException(409, "Reservation key conflicts with prior request or lifecycle")
                return unit
            metadata = {'reservation_key': idempotency_key, 'request_sha256': fingerprint}

        from_status = unit.inventory_status
        if not UnitInventoryStatus.can_transition(from_status, to_status):
            raise HTTPException(409, f"Cannot transition unit from '{from_status}' to '{to_status}'")
        now = datetime.now(timezone.utc)
        unit.inventory_status = to_status
        unit.updated_at = now
        if to_status == UnitInventoryStatus.RESERVED:
            unit.reserved_by_deal_id = deal_id
            unit.reserved_at = now
            unit.reservation_expires_at = now + timedelta(hours=reservation_ttl_hours)
            unit.last_reservation_idempotency_key = idempotency_key
            unit.channel_partner_id = channel_partner_id
        elif to_status == UnitInventoryStatus.BOOKED:
            unit.booked_by_deal_id = deal_id
            unit.booked_at = now
        elif to_status == UnitInventoryStatus.SOLD:
            unit.sold_at = now
        elif to_status == UnitInventoryStatus.AVAILABLE:
            unit.reserved_by_deal_id = None
            unit.reserved_at = None
            unit.reservation_expires_at = None
        if listing is not None:
            listing.status = to_status
            listing.updated_at = now
            from app.infrastructure.cache.query_cache import AsyncQueryCacheService
            AsyncQueryCacheService.invalidate_tag(f"tenant:{org_id}:property:{unit.property_listing_id}")
            AsyncQueryCacheService.invalidate_tag(f"tenant:{org_id}:search")
        await self.db.flush()
        await ProjectService(self.db).update_project_inventory_counters(project_id)
        log = await self._write_status_log(unit, previous=from_status, new=to_status,
            reason=reason, actor_id=actor_id, actor_type=actor_type, deal_id=deal_id, metadata=metadata)
        await self.db.flush()
        await OutboxService.record_event(self.db, tenant_id=str(org_id),
            event_type=f"inventory.unit.{to_status}", aggregate_type="unit", aggregate_id=str(unit.id),
            payload={'unit_id': str(unit.id), 'unit_code': unit.unit_code, 'project_id': str(project_id),
                'property_listing_id': str(unit.property_listing_id) if unit.property_listing_id else None,
                'from_status': from_status, 'to_status': to_status, 'deal_id': str(deal_id) if deal_id else None,
                'reason': reason, 'actor_id': str(actor_id), 'organization_id': str(org_id)},
            idempotency_key=f"inventory-transition:{log.id}")
        await self.db.flush()
        return unit

    async def _write_status_log(
        self, unit: ProjectUnit, previous: Optional[str], new: str,
        reason: Optional[str] = None, actor_id: Optional[uuid.UUID] = None,
        actor_type: str = "system", deal_id: Optional[uuid.UUID] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ProjectUnitStatusLog:
        log = ProjectUnitStatusLog(
            unit_id=unit.id,
            organization_id=unit.organization_id,
            previous_status=previous,
            new_status=new,
            reason=reason,
            changed_by_id=actor_id,
            changed_by_type=actor_type,
            deal_id=deal_id,
            metadata_json=metadata,
        )
        self.db.add(log)
        return log


# ---------------------------------------------------------------------------
# 4. PriceBookService
# ---------------------------------------------------------------------------

class PriceBookService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_price_book(self, org_id: uuid.UUID, data: Dict[str, Any]) -> ProjectPriceBook:
        """Creates a new DRAFT price book for a project."""
        await ProjectService(self.db).get_project(org_id, data["project_id"])
        try:
            effective_from = data["effective_from"]
            if not isinstance(effective_from, date):
                effective_from = date.fromisoformat(effective_from)
            effective_until = data.get("effective_until")
            if effective_until is not None and not isinstance(effective_until, date):
                effective_until = date.fromisoformat(effective_until)
            if effective_until is not None and effective_until < effective_from:
                raise ValueError("Invalid date interval")
        except (KeyError, TypeError, ValueError):
            raise HTTPException(status_code=422, detail="Invalid price-book effective dates") from None
        # Find the next version number
        max_version = (await self.db.execute(
            select(func.max(ProjectPriceBook.version)).where(
                ProjectPriceBook.project_id == data["project_id"],
                ProjectPriceBook.organization_id == org_id,
            )
        )).scalar() or 0
        version = max_version + 1

        pb = ProjectPriceBook(
            organization_id=org_id,
            project_id=data["project_id"],
            version=version,
            title=data.get("title", f"Price Book v{version}"),
            effective_from=effective_from,
            effective_until=effective_until,
            status=PriceBookStatus.DRAFT,
            base_price_floor=Decimal(str(data["base_price_floor"])) if data.get("base_price_floor") else None,
            floor_rise_per_floor=Decimal(str(data["floor_rise_per_floor"])) if data.get("floor_rise_per_floor") else None,
            currency=data.get("currency", "INR"),
            notes=data.get("notes"),
        )
        self.db.add(pb)
        await self.db.flush()
        return pb

    async def publish_price_book(self, org_id: uuid.UUID, price_book_id: uuid.UUID, publisher_id: Optional[uuid.UUID] = None) -> ProjectPriceBook:
        """
        Publish a DRAFT price book. Supersedes any previously ACTIVE price book
        for the same project.
        """
        result = await self.db.execute(
            select(ProjectPriceBook).where(
                and_(ProjectPriceBook.id == price_book_id,
                     ProjectPriceBook.organization_id == org_id,
                     ProjectPriceBook.deleted_at.is_(None))
            )
        )
        pb = result.scalar_one_or_none()
        if not pb:
            raise HTTPException(status_code=404, detail="Price book not found")
        await ProjectService(self.db).get_project(org_id, pb.project_id)
        if pb.status != PriceBookStatus.DRAFT:
            raise HTTPException(status_code=409, detail=f"Cannot publish a price book with status '{pb.status}'")

        now = datetime.now(timezone.utc)

        # Supersede any currently ACTIVE price books for this project
        await self.db.execute(
            update(ProjectPriceBook)
            .where(and_(ProjectPriceBook.project_id == pb.project_id,
                        ProjectPriceBook.organization_id == org_id,
                        ProjectPriceBook.status == PriceBookStatus.ACTIVE,
                        ProjectPriceBook.deleted_at.is_(None)))
            .values(status=PriceBookStatus.SUPERSEDED, updated_at=now)
        )

        pb.status = PriceBookStatus.ACTIVE
        pb.published_by_id = publisher_id
        pb.published_at = now
        pb.updated_at = now
        await self.db.flush()
        logger.info(f"[PriceBook] Published v{pb.version} project={pb.project_id}")
        return pb

    async def add_entry(self, price_book_id: uuid.UUID, data: Dict[str, Any], *, org_id: uuid.UUID) -> PriceBookEntry:
        pb = (await self.db.execute(select(ProjectPriceBook).where(
            ProjectPriceBook.id == price_book_id,
            ProjectPriceBook.organization_id == org_id,
            ProjectPriceBook.deleted_at.is_(None),
        ).with_for_update())).scalar_one_or_none()
        if pb is None:
            raise HTTPException(status_code=404, detail="Price book not found")
        await ProjectService(self.db).get_project(org_id, pb.project_id)
        if pb.status != PriceBookStatus.DRAFT:
            raise HTTPException(status_code=409, detail="Only draft price books can be edited")
        unit_id = data.get("unit_id")
        if unit_id is not None:
            try:
                unit_id = uuid.UUID(str(unit_id))
            except (ValueError, TypeError):
                raise HTTPException(status_code=422, detail="Invalid unit ID")
            unit = (await self.db.execute(select(ProjectUnit).where(
                ProjectUnit.id == unit_id, ProjectUnit.organization_id == org_id,
                ProjectUnit.project_id == pb.project_id, ProjectUnit.deleted_at.is_(None),
            ))).scalar_one_or_none()
            if unit is None:
                raise HTTPException(status_code=404, detail="Unit not found")
        entry = PriceBookEntry(
            price_book_id=price_book_id,
            unit_id=unit_id,
            unit_type=data.get("unit_type"),
            floor_number=data.get("floor_number"),
            base_price=Decimal(str(data["base_price"])),
            price_per_sqft=Decimal(str(data["price_per_sqft"])) if data.get("price_per_sqft") else None,
            floor_rise_amount=Decimal(str(data["floor_rise_amount"])) if data.get("floor_rise_amount") else None,
            parking_charges=Decimal(str(data["parking_charges"])) if data.get("parking_charges") else None,
            other_charges=Decimal(str(data["other_charges"])) if data.get("other_charges") else None,
            total_price=Decimal(str(data["total_price"])) if data.get("total_price") else None,
            notes=data.get("notes"),
        )
        self.db.add(entry)
        await self.db.flush()
        return entry


# ---------------------------------------------------------------------------
# 5. ChannelPartnerService
# ---------------------------------------------------------------------------

class ChannelPartnerService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def register_channel_partner(self, org_id: uuid.UUID, broker_id: uuid.UUID, data: Dict[str, Any]) -> ChannelPartner:
        code = data.get("cp_code") or _generate_code("CP")
        cp = ChannelPartner(
            organization_id=org_id,
            broker_id=broker_id,
            cp_code=code,
            firm_name=data.get("firm_name"),
            contact_name=data["contact_name"],
            email=data.get("email"),
            phone=data.get("phone"),
            whatsapp_number=data.get("whatsapp_number"),
            rera_number=data.get("rera_number"),
            pan_number=data.get("pan_number"),
            gst_number=data.get("gst_number"),
            city=data.get("city"),
            state=data.get("state"),
            country_code=data.get("country_code", "IN"),
            tier=data.get("tier", ChannelPartnerTier.STANDARD),
            status=ChannelPartnerStatus.PENDING_KYC,
            default_commission_pct=Decimal(str(data["default_commission_pct"])) if data.get("default_commission_pct") else None,
            notes=data.get("notes"),
            extended_fields=data.get("extended_fields"),
        )
        self.db.add(cp)
        await self.db.flush()
        logger.info(f"[ChannelPartner] Registered {cp.cp_code} org={org_id}")
        return cp

    async def get_channel_partner(self, org_id: uuid.UUID, cp_id: uuid.UUID) -> ChannelPartner:
        result = await self.db.execute(
            select(ChannelPartner).where(
                and_(ChannelPartner.id == cp_id,
                     ChannelPartner.organization_id == org_id,
                     ChannelPartner.deleted_at.is_(None))
            )
        )
        cp = result.scalar_one_or_none()
        if not cp:
            raise HTTPException(status_code=404, detail="Channel partner not found")
        return cp

    async def list_channel_partners(
        self, org_id: uuid.UUID, status: Optional[str] = None,
        tier: Optional[str] = None, limit: int = 50, offset: int = 0
    ) -> Tuple[List[ChannelPartner], int]:
        q = select(ChannelPartner).where(
            and_(ChannelPartner.organization_id == org_id,
                 ChannelPartner.deleted_at.is_(None))
        )
        if status:
            q = q.where(ChannelPartner.status == status)
        if tier:
            q = q.where(ChannelPartner.tier == tier)
        count_q = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_q)).scalar() or 0
        items = (await self.db.execute(q.order_by(ChannelPartner.contact_name).offset(offset).limit(limit))).scalars().all()
        return list(items), total

    async def verify_kyc(self, org_id: uuid.UUID, cp_id: uuid.UUID) -> ChannelPartner:
        cp = await self.get_channel_partner(org_id, cp_id)
        now = datetime.now(timezone.utc)
        cp.status = ChannelPartnerStatus.KYC_VERIFIED
        cp.kyc_verified = True
        cp.kyc_verified_at = now
        cp.updated_at = now
        await self.db.flush()
        return cp

    async def create_project_agreement(
        self, org_id: uuid.UUID, cp_id: uuid.UUID,
        project_id: uuid.UUID, data: Dict[str, Any]
    ) -> ChannelPartnerProjectAgreement:
        # Check for existing active agreement
        existing = (await self.db.execute(
            select(ChannelPartnerProjectAgreement).where(
                and_(ChannelPartnerProjectAgreement.channel_partner_id == cp_id,
                     ChannelPartnerProjectAgreement.project_id == project_id,
                     ChannelPartnerProjectAgreement.deleted_at.is_(None))
            )
        )).scalar_one_or_none()
        if existing:
            raise HTTPException(status_code=409, detail="Agreement already exists for this CP-Project pair")

        agreement = ChannelPartnerProjectAgreement(
            organization_id=org_id,
            channel_partner_id=cp_id,
            project_id=project_id,
            is_active=True,
            valid_from=data["valid_from"],
            valid_until=data.get("valid_until"),
            commission_pct=Decimal(str(data["commission_pct"])) if data.get("commission_pct") else None,
            brokerage_fee=Decimal(str(data["brokerage_fee"])) if data.get("brokerage_fee") else None,
            commission_slabs=data.get("commission_slabs", []),
            is_exclusive=data.get("is_exclusive", False),
            document_url=data.get("document_url"),
            notes=data.get("notes"),
        )
        self.db.add(agreement)
        await self.db.flush()
        return agreement

    async def record_commission(
        self, org_id: uuid.UUID, cp_id: uuid.UUID, data: Dict[str, Any]
    ) -> ChannelPartnerCommission:
        comm = ChannelPartnerCommission(
            organization_id=org_id,
            channel_partner_id=cp_id,
            deal_id=data.get("deal_id"),
            unit_id=data.get("unit_id"),
            project_id=data.get("project_id"),
            transaction_value=Decimal(str(data["transaction_value"])),
            commission_pct=Decimal(str(data["commission_pct"])),
            commission_amount=Decimal(str(data["commission_amount"])),
            gst_amount=Decimal(str(data["gst_amount"])) if data.get("gst_amount") else None,
            tds_amount=Decimal(str(data["tds_amount"])) if data.get("tds_amount") else None,
            net_payable=Decimal(str(data["net_payable"])) if data.get("net_payable") else None,
            currency=data.get("currency", "INR"),
            payment_status="pending",
            due_date=data.get("due_date"),
            notes=data.get("notes"),
        )
        self.db.add(comm)
        await self.db.flush()
        return comm


# ---------------------------------------------------------------------------
# 6. InventorySnapshotService
# ---------------------------------------------------------------------------

class InventorySnapshotService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def materialize_snapshot(self, org_id: uuid.UUID, project_id: uuid.UUID,
        *, include_price_range: bool = True) -> InventoryAvailabilitySnapshot:
        """Record one scoped count observation; expiry release requests counts only.

        Legacy financial roll-up callers remain a separate currency-truth audit.
        """
        project = await self.db.scalar(select(RealEstateProject.id).where(
            RealEstateProject.id == project_id, RealEstateProject.organization_id == org_id,
            RealEstateProject.deleted_at.is_(None)))
        if project is None:
            raise HTTPException(404, "Project unavailable")
        # Counts and prices share one PostgreSQL statement snapshot. Financial
        # values are unavailable on SQLite, whose numeric storage uses floats.
        from app.modules.inventory.snapshot_prices import recorded_price_range, unavailable
        prices_enabled = include_price_range and self.db.get_bind().dialect.name == 'postgresql'
        columns = [ProjectUnit.unit_type, ProjectUnit.inventory_status, func.count(ProjectUnit.id).label("cnt")]
        grouping = [ProjectUnit.unit_type, ProjectUnit.inventory_status]
        if prices_enabled:
            columns.extend([ProjectUnit.currency, func.count(ProjectUnit.total_price).label("priced_count"),
                func.min(ProjectUnit.total_price).label("min_price"), func.max(ProjectUnit.total_price).label("max_price"),
                func.max(func.min_scale(ProjectUnit.total_price)).label("max_scale")])
            grouping.append(ProjectUnit.currency)
        rows = (await self.db.execute(select(*columns).where(ProjectUnit.project_id == project_id,
            ProjectUnit.organization_id == org_id, ProjectUnit.deleted_at.is_(None)).group_by(*grouping))).all()
        by_type: Dict = {}
        status_map: Dict = {}
        for row in rows:
            per_type = by_type.setdefault(row.unit_type, {})
            per_type[row.inventory_status] = per_type.get(row.inventory_status, 0) + row.cnt
            status_map[row.inventory_status] = status_map.get(row.inventory_status, 0) + row.cnt
        total = sum(status_map.values())
        available = status_map.get(UnitInventoryStatus.AVAILABLE, 0)
        price_range = None
        if include_price_range:
            price_range = recorded_price_range(rows, available) if prices_enabled else unavailable(
                'POSTGRESQL_REQUIRED', available)

        snapshot = InventoryAvailabilitySnapshot(
            organization_id=org_id,
            project_id=project_id,
            snapshot_at=datetime.now(timezone.utc),
            total_units=total,
            available_units=status_map.get(UnitInventoryStatus.AVAILABLE, 0),
            reserved_units=status_map.get(UnitInventoryStatus.RESERVED, 0),
            booked_units=status_map.get(UnitInventoryStatus.BOOKED, 0),
            sold_units=status_map.get(UnitInventoryStatus.SOLD, 0),
            blocked_units=status_map.get(UnitInventoryStatus.BLOCKED, 0),
            under_offer_units=status_map.get(UnitInventoryStatus.UNDER_OFFER, 0),
            by_unit_type=by_type,
            price_range_available=price_range,
        )
        self.db.add(snapshot)
        await self.db.flush()
        return snapshot

    async def get_latest_snapshot(self, org_id: uuid.UUID, project_id: uuid.UUID) -> Optional[InventoryAvailabilitySnapshot]:
        project = await self.db.scalar(select(RealEstateProject.id).where(RealEstateProject.id == project_id,
            RealEstateProject.organization_id == org_id, RealEstateProject.deleted_at.is_(None)))
        if project is None:
            return None
        result = await self.db.execute(
            select(InventoryAvailabilitySnapshot).where(
                and_(InventoryAvailabilitySnapshot.project_id == project_id,
                     InventoryAvailabilitySnapshot.organization_id == org_id)
            ).order_by(InventoryAvailabilitySnapshot.snapshot_at.desc()).limit(1)
        )
        return result.scalar_one_or_none()
