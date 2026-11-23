"""Scoped expired inventory holds preserve commercial review and transactional effects."""
import asyncio
import unittest
from datetime import UTC,datetime,timedelta
from unittest.mock import AsyncMock,patch
from fastapi import HTTPException
from sqlalchemy import func,select
from sqlalchemy.ext.asyncio import async_sessionmaker
import test_v6_unit_reservations as fixtures
from app.models.inventory_models import ProjectUnit,ProjectUnitStatusLog,RealEstateProject,ChannelPartner,InventoryAvailabilitySnapshot
from app.models.organization import OrganizationMember
from app.models.property_models import PropertyListing
from app.models.outbox_models import OutboxEvent
from app.modules.inventory.service import UnitService


class ReservationExpiryTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.UnitReservationTests.asyncSetUp
    reserve=fixtures.UnitReservationTests.reserve

    async def expired(self):
        await self.reserve();await self.f.db.commit()
        self.unit.reserved_at=datetime.now(UTC)-timedelta(hours=50)
        self.unit.reservation_expires_at=self.unit.reserved_at+timedelta(hours=48)
        await self.f.db.commit()

    async def cleanup(self,db=None,**changes):
        from app.modules.inventory.reservation_expiry import ReservationExpiryService
        return await ReservationExpiryService(db or self.f.db).release_expired(
            self.f.org_a,self.f.a,**changes)

    async def test_expired_exact_key_cannot_report_a_current_reservation(self):
        await self.expired();original=self.unit.reservation_expires_at
        with self.assertRaises(HTTPException) as error:await self.reserve()
        self.assertEqual(error.exception.status_code,409)
        self.assertEqual(self.unit.reservation_expires_at,original)

    async def test_expired_or_unknown_hold_cannot_be_promoted_to_booking(self):
        await self.expired()
        for expiry in [self.unit.reservation_expires_at,None]:
            self.unit.reservation_expires_at=expiry;await self.f.db.commit()
            with self.subTest(known_expiry=expiry is not None),self.assertRaises(HTTPException) as error:
                await UnitService(self.f.db).transition_status(self.f.org_a,self.unit_id,'booked',actor_id=self.f.a)
            self.assertEqual(error.exception.status_code,409)
            await self.f.db.refresh(self.unit);self.assertEqual(self.unit.inventory_status,'reserved')

    async def test_owned_http_cleanup_releases_once_and_updates_listing_counters_history_outbox(self):
        await self.expired()
        for expected in [1,0]:
            response=await self.f.client.post('/api/v1/inventory/reservations/release-expired',
                headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)},json={'limit':10})
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['released_count'],expected)
        await self.f.db.refresh(self.unit)
        self.assertEqual(self.unit.inventory_status,'available')
        self.assertIsNone(self.unit.reservation_expires_at)
        self.assertEqual((await self.f.db.get(PropertyListing,self.listing_id)).status,'available')
        project=await self.f.db.get(RealEstateProject,self.project_id);await self.f.db.refresh(project)
        self.assertEqual(project.available_units,1);self.assertEqual(project.reserved_units,0)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(ProjectUnitStatusLog).where(
            ProjectUnitStatusLog.unit_id==self.unit_id)),2)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(OutboxEvent).where(
            OutboxEvent.aggregate_id==str(self.unit_id))),2)

    async def test_foreign_and_unexpired_holds_are_unchanged(self):
        await self.reserve();await self.f.db.commit()
        foreign=ProjectUnit(organization_id=self.f.org_b,broker_id=self.f.b,project_id=self.f.project_b,
            unit_code='SYNTHETIC-EXPIRY',unit_number='E1',unit_type='apartment',inventory_status='reserved',
            reserved_at=datetime.now(UTC)-timedelta(hours=50),reservation_expires_at=datetime.now(UTC)-timedelta(hours=2))
        self.f.db.add(foreign);await self.f.db.commit()
        result=await self.cleanup();await self.f.db.commit()
        self.assertEqual(result['released_count'],0)
        self.assertNotIn(str(foreign.id),str(result))
        await self.f.db.refresh(self.unit);await self.f.db.refresh(foreign)
        self.assertEqual(self.unit.inventory_status,'reserved');self.assertEqual(foreign.inventory_status,'reserved')

    async def test_outbox_failure_rolls_back_even_if_caller_catches_and_commits(self):
        await self.expired()
        with patch('app.infrastructure.outbox.outbox_service.OutboxService.record_event',
            AsyncMock(side_effect=RuntimeError('Synthetic expiry outbox failure'))):
            with self.assertRaisesRegex(RuntimeError,'Synthetic expiry outbox failure'):await self.cleanup()
        await self.f.db.commit();await self.f.db.refresh(self.unit)
        self.assertEqual(self.unit.inventory_status,'reserved')
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(ProjectUnitStatusLog).where(
            ProjectUnitStatusLog.unit_id==self.unit_id)),1)

    async def test_revoked_actor_cannot_release_a_hold(self):
        await self.expired()
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='viewer';await self.f.db.commit()
        response=await self.f.client.post('/api/v1/inventory/reservations/release-expired',
            headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)},json={'limit':10})
        self.assertEqual(response.status_code,403,response.text)
        await self.f.db.refresh(self.unit);self.assertEqual(self.unit.inventory_status,'reserved')

    async def test_invalid_batch_limits_and_extra_actor_do_not_mutate(self):
        await self.expired()
        for body in [{'limit':0},{'limit':101},{'limit':True},{'limit':'10'},
            {'limit':10,'actor_id':str(self.f.b)}]:
            with self.subTest(body=body):
                response=await self.f.client.post('/api/v1/inventory/reservations/release-expired',
                    headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)},json=body)
                self.assertEqual(response.status_code,422,response.text)

    async def test_two_postgres_cleanup_transactions_release_a_hold_once(self):
        await self.expired()
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async def run():
            async with factory() as db:
                result=await self.cleanup(db);await db.commit();return result['released_count']
        self.assertEqual(sum(await asyncio.gather(run(),run())),1)

    async def test_linked_commercial_hold_requires_review_and_is_not_released(self):
        await self.expired()
        partner=ChannelPartner(organization_id=self.f.org_a,broker_id=self.f.a,cp_code='SYNTHETIC-EXPIRY',
            contact_name='Synthetic commercial review',status='ACTIVE')
        self.f.db.add(partner);await self.f.db.flush()
        self.unit.channel_partner_id=partner.id;await self.f.db.commit()
        result=await self.cleanup();await self.f.db.commit();await self.f.db.refresh(self.unit)
        self.assertEqual(result['released_count'],0);self.assertFalse(result['financial_actions_performed'])
        self.assertEqual(result['review_required'],[{'unit_id':str(self.unit_id),'reason':'COMMERCIAL_REVIEW_REQUIRED'}])
        self.assertEqual(self.unit.inventory_status,'reserved');self.assertEqual(self.unit.channel_partner_id,partner.id)

    async def test_release_refreshes_scoped_counts_without_guessing_a_financial_summary(self):
        await self.expired()
        malformed=ProjectUnit(organization_id=self.f.org_b,broker_id=self.f.b,project_id=self.project_id,
            unit_code='SYNTHETIC-FOREIGN',unit_number='X',unit_type='apartment',inventory_status='available')
        self.f.db.add(malformed);await self.f.db.commit()
        await self.cleanup();await self.f.db.commit()
        snapshot=await self.f.db.scalar(select(InventoryAvailabilitySnapshot).where(
            InventoryAvailabilitySnapshot.project_id==self.project_id).order_by(InventoryAvailabilitySnapshot.snapshot_at.desc()))
        self.assertIsNotNone(snapshot);self.assertEqual(snapshot.total_units,1)
        self.assertEqual(snapshot.available_units,1);self.assertIsNone(snapshot.price_range_available)

    async def test_selected_old_lifecycle_cannot_release_a_new_unexpired_reservation(self):
        await self.expired()
        selected=asyncio.Event();replaced=asyncio.Event();original=self.f.db.scalar
        paused=False
        async def scalar(statement,*args,**kwargs):
            nonlocal paused
            descriptions=getattr(statement,'column_descriptions',[])
            if not paused and descriptions and descriptions[0].get('entity') is RealEstateProject:
                paused=True;selected.set();await asyncio.wait_for(replaced.wait(),10)
            return await original(statement,*args,**kwargs)
        self.f.db.scalar=scalar
        async def replace():
            await asyncio.wait_for(selected.wait(),10)
            factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
            async with factory() as db:
                service=UnitService(db)
                await service.transition_status(self.f.org_a,self.unit_id,'available',actor_id=self.f.a)
                await service.transition_status(self.f.org_a,self.unit_id,'reserved',actor_id=self.f.a,
                    idempotency_key='synthetic-new-lifecycle')
                await db.commit()
            replaced.set()
        try:
            result,_=await asyncio.gather(self.cleanup(),replace())
            await self.f.db.commit()
        finally:self.f.db.scalar=original
        self.assertEqual(result['released_count'],0)
        await self.f.db.refresh(self.unit)
        self.assertEqual(self.unit.inventory_status,'reserved')
        self.assertEqual(self.unit.last_reservation_idempotency_key,'synthetic-new-lifecycle')

    async def test_conflicting_sold_listing_is_preserved_for_review(self):
        await self.expired()
        listing=await self.f.db.get(PropertyListing,self.listing_id);listing.status='sold';await self.f.db.commit()
        result=await self.cleanup();await self.f.db.commit();await self.f.db.refresh(listing)
        self.assertEqual(result['released_count'],0);self.assertEqual(listing.status,'sold')
        self.assertEqual(result['review_required'],[{'unit_id':str(self.unit_id),'reason':'LINKED_INVENTORY_REVIEW_REQUIRED'}])

    async def test_snapshot_failure_does_not_commit_an_already_released_unit(self):
        await self.expired()
        with patch('app.modules.inventory.service.InventorySnapshotService.materialize_snapshot',
            AsyncMock(side_effect=RuntimeError('Synthetic expiry snapshot failure'))):
            with self.assertRaisesRegex(RuntimeError,'Synthetic expiry snapshot failure'):await self.cleanup()
        await self.f.db.commit();await self.f.db.refresh(self.unit)
        self.assertEqual(self.unit.inventory_status,'reserved')
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(OutboxEvent).where(
            OutboxEvent.aggregate_id==str(self.unit_id))),1)

    async def test_successful_service_result_still_requires_caller_commit(self):
        await self.expired();unit_id=self.unit_id
        result=await self.cleanup();self.assertEqual(result['released_count'],1)
        await self.f.db.rollback()
        unit=await self.f.db.get(ProjectUnit,unit_id)
        self.assertEqual(unit.inventory_status,'reserved')
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(InventoryAvailabilitySnapshot).where(
            InventoryAvailabilitySnapshot.project_id==unit.project_id)),0)
