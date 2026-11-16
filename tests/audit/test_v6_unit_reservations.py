"""Real PostgreSQL inventory races and malformed tenant-link mutation boundaries."""
import asyncio
import unittest
import uuid
from unittest.mock import AsyncMock,patch

from fastapi import HTTPException
from sqlalchemy import func,select
from sqlalchemy.ext.asyncio import async_sessionmaker
from v6_fixtures import POSTGRES,TenantFixture
from app.models.inventory_models import RealEstateProject,ProjectUnit,ProjectUnitStatusLog
from app.models.property_models import PropertyListing
from app.models.lead import Lead
from app.models.deal_models import Deal
from app.models.organization import OrganizationMember
from app.models.outbox_models import OutboxEvent
from app.modules.inventory.service import UnitService


class UnitReservationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.project=RealEstateProject(organization_id=self.f.org_a,broker_id=self.f.a,
            project_code='SYNTHETIC-'+uuid.uuid4().hex[:8],project_name='Synthetic reservation project')
        self.listing=PropertyListing(organization_id=self.f.org_a,broker_id=self.f.a,title='Synthetic linked unit',
            description='Synthetic recorded inventory',price=100,currency_code='INR',area_value=800,status='available')
        self.f.db.add_all([self.project,self.listing]);await self.f.db.flush()
        self.unit=ProjectUnit(organization_id=self.f.org_a,broker_id=self.f.a,project_id=self.project.id,
            property_listing_id=self.listing.id,unit_code='SYNTHETIC-101',unit_number='101',unit_type='apartment')
        self.f.db.add(self.unit);await self.f.db.commit()
        self.unit_id,self.project_id,self.listing_id=self.unit.id,self.project.id,self.listing.id
        # An expiring/disconnected Redis lease cannot be the correctness boundary.
        lease=patch('app.common.redis.distributed_lock.RedisDistributedLock.acquire',return_value=(True,'synthetic-expired-lease'))
        release=patch('app.common.redis.distributed_lock.RedisDistributedLock.release',return_value=True)
        lease.start();release.start();self.addCleanup(lease.stop);self.addCleanup(release.stop)

    async def reserve(self,**changes):
        values={'actor_id':self.f.a,'idempotency_key':'synthetic-reservation','reservation_ttl_hours':48}
        values.update(changes)
        return await UnitService(self.f.db).transition_status(self.f.org_a,self.unit_id,'reserved',**values)

    async def assert_unmodified(self):
        await self.f.db.rollback()
        unit=await self.f.db.get(ProjectUnit,self.unit_id)
        self.assertEqual(unit.inventory_status,'available')
        count=await self.f.db.scalar(select(func.count()).select_from(ProjectUnitStatusLog).where(ProjectUnitStatusLog.unit_id==self.unit_id))
        self.assertEqual(count,0)

    async def test_owned_reservation_replay_has_one_log_and_one_outbox_event(self):
        first=await self.reserve();expiry=first.reservation_expires_at;await self.f.db.commit()
        second=await self.reserve();await self.f.db.commit()
        self.assertEqual(second.reservation_expires_at,expiry)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(ProjectUnitStatusLog).where(
            ProjectUnitStatusLog.unit_id==self.unit_id)),1)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(OutboxEvent).where(
            OutboxEvent.tenant_id==str(self.f.org_a),OutboxEvent.aggregate_id==str(self.unit_id))),1)

    async def test_changed_ttl_cannot_reuse_an_existing_reservation_key(self):
        await self.reserve();await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:await self.reserve(reservation_ttl_hours=24)
        self.assertEqual(error.exception.status_code,409)

    async def test_foreign_linked_listing_is_not_mutated(self):
        self.unit.property_listing_id=self.f.properties[0];await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:await self.reserve()
        self.assertIn(error.exception.status_code,[403,404,409])
        await self.assert_unmodified()
        listing=await self.f.db.get(PropertyListing,self.f.properties[0])
        self.assertEqual(listing.status,'available')

    async def test_foreign_project_parent_is_not_used_for_status_or_counter_writes(self):
        self.unit.project_id=self.f.project_b;await self.f.db.commit()
        with self.assertRaises(HTTPException):await self.reserve()
        await self.assert_unmodified()

    async def test_foreign_deal_cannot_be_attached_to_owned_unit(self):
        buyer=Lead(organization_id=self.f.org_b,broker_id=self.f.b,phone='+19995550971')
        self.f.db.add(buyer);await self.f.db.flush()
        deal=Deal(organization_id=self.f.org_b,broker_id=self.f.b,lead_id=buyer.id,
            deal_reference='foreign-'+uuid.uuid4().hex[:8],deal_title='FOREIGN_PRIVATE_DEAL')
        self.f.db.add(deal);await self.f.db.commit();deal_id=deal.id
        with self.assertRaises(HTTPException):await self.reserve(deal_id=deal_id)
        await self.assert_unmodified()

    async def test_read_only_member_cannot_reserve_through_real_http(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        member.role='viewer';await self.f.db.commit()
        response=await self.f.client.post(f'/api/v1/inventory/units/{self.unit_id}/transition',
            json={'to_status':'reserved','idempotency_key':str(uuid.uuid4())})
        self.assertEqual(response.status_code,403,response.text)
        await self.assert_unmodified()

    async def test_outbox_failure_cannot_report_a_successful_status_transition(self):
        with patch('app.infrastructure.outbox.outbox_service.OutboxService.record_event',new=AsyncMock(side_effect=RuntimeError('Synthetic outbox failure'))):
            with self.assertRaisesRegex(RuntimeError,'Synthetic outbox failure'):await self.reserve()
        # Even a caller that catches the error and commits cannot persist half a transition.
        await self.f.db.commit()
        await self.assert_unmodified()
        project=await self.f.db.get(RealEstateProject,self.project_id)
        listing=await self.f.db.get(PropertyListing,self.listing_id)
        self.assertEqual(listing.status,'available')
        self.assertEqual(project.reserved_units,0)

    async def test_invalid_http_requests_return_422_without_mutating_inventory(self):
        for body in ({}, {'to_status':'reserved'}, {'to_status':'invented'},
            {'to_status':'reserved','idempotency_key':'x','reservation_ttl_hours':True},
            {'to_status':'reserved','idempotency_key':'x','reservation_ttl_hours':0},
            {'to_status':'reserved','idempotency_key':'x','reservation_ttl_hours':169},
            {'to_status':'reserved','idempotency_key':'x','reservation_ttl_hours':'48'},
            {'to_status':'reserved','idempotency_key':'x','deal_id':'not-a-uuid'},
            {'to_status':'reserved','idempotency_key':'x','actor_id':str(self.f.b)}):
            with self.subTest(body=body):
                response=await self.f.client.post(f'/api/v1/inventory/units/{self.unit_id}/transition',json=body)
                self.assertEqual(response.status_code,422,response.text)
        await self.assert_unmodified()

    async def test_owned_http_reservation_and_normalized_status_succeed(self):
        response=await self.f.client.post(f'/api/v1/inventory/units/{self.unit_id}/transition',
            json={'to_status':' RESERVED ','idempotency_key':'http-own'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['inventory_status'],'reserved')
        project=await self.f.db.get(RealEstateProject,self.project_id)
        self.assertEqual(project.reserved_units,1)

    async def test_released_reservation_key_cannot_resurrect_old_lifecycle(self):
        await self.reserve();await self.f.db.commit()
        await UnitService(self.f.db).transition_status(self.f.org_a,self.unit_id,'available',actor_id=self.f.a)
        await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:await self.reserve()
        self.assertEqual(error.exception.status_code,409)
        await self.reserve(idempotency_key='second-intent');await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:await self.reserve()
        self.assertEqual(error.exception.status_code,409)

    async def test_stale_identity_map_role_is_revalidated(self):
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async with factory() as other:
            member=await other.get(OrganizationMember,(self.f.org_a,self.f.a))
            member.role='viewer';await other.commit()
        with self.assertRaises(HTTPException) as error:await self.reserve()
        self.assertEqual(error.exception.status_code,403)
        await self.assert_unmodified()

    async def test_deleted_project_listing_and_actor_are_unavailable(self):
        from datetime import datetime,timezone
        from app.models.broker import Broker
        for target in ('project','listing','actor'):
            with self.subTest(target=target):
                if target=='actor':
                    row=await self.f.db.get(Broker,self.f.a)
                    previous_status=row.onboarding_status
                    row.onboarding_status='SUSPENDED'
                else:
                    row=await self.f.db.get(RealEstateProject if target=='project' else PropertyListing,
                        self.project_id if target=='project' else self.listing_id)
                    row.deleted_at=datetime.now(timezone.utc)
                await self.f.db.commit()
                with self.assertRaises(HTTPException):await self.reserve()
                await self.assert_unmodified()
                row=await self.f.db.get(Broker if target=='actor' else RealEstateProject if target=='project' else PropertyListing,
                    self.f.a if target=='actor' else self.project_id if target=='project' else self.listing_id)
                if target=='actor':row.onboarding_status=previous_status
                else:row.deleted_at=None
                await self.f.db.commit()

    async def test_agent_cannot_change_another_agents_unit(self):
        from app.models.broker import Broker
        actor=uuid.uuid4()
        self.f.db.add(Broker(id=actor,name='Synthetic agent',email=f'{actor}@example.invalid'))
        await self.f.db.flush()
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=actor,role='agent'))
        await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:await self.reserve(actor_id=actor)
        self.assertEqual(error.exception.status_code,403)
        await self.assert_unmodified()

    async def test_ai_cannot_create_a_valid_reservation_without_human_action(self):
        with self.assertRaises(HTTPException) as error:await self.reserve(actor_type='ai_agent')
        self.assertEqual(error.exception.status_code,403)
        await self.assert_unmodified()

    async def test_ai_cannot_turn_a_valid_human_reservation_into_a_booking(self):
        await self.reserve();await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:
            await UnitService(self.f.db).transition_status(self.f.org_a,self.unit_id,'booked',
                actor_id=self.f.a,actor_type='automation')
        self.assertEqual(error.exception.status_code,403)
        await self.f.db.rollback()
        unit=await self.f.db.get(ProjectUnit,self.unit_id)
        self.assertEqual(unit.inventory_status,'reserved')

    @unittest.skipUnless(POSTGRES,'Independent row locking requires real PostgreSQL')
    async def test_different_units_in_one_project_keep_correct_counters(self):
        second=ProjectUnit(organization_id=self.f.org_a,broker_id=self.f.a,project_id=self.project_id,
            unit_code='SYNTHETIC-102',unit_number='102',unit_type='apartment')
        self.f.db.add(second);await self.f.db.commit();second_id=second.id
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async def reserve(unit_id):
            async with factory() as db:
                await UnitService(db).transition_status(self.f.org_a,unit_id,'reserved',actor_id=self.f.a,
                    idempotency_key='different-unit-'+str(unit_id))
                await asyncio.sleep(.1)
                await db.commit()
        await asyncio.gather(reserve(self.unit_id),reserve(second_id))
        await self.f.db.refresh(self.project)
        self.assertEqual(self.project.total_units,2)
        self.assertEqual(self.project.reserved_units,2)
        self.assertEqual(self.project.available_units,0)

    @unittest.skipUnless(POSTGRES,'Independent row locking requires real PostgreSQL')
    async def test_two_connections_reserving_one_unit_have_exactly_one_winner(self):
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        original=UnitService.get_unit
        async def widen(service,*args,**kwargs):
            unit=await original(service,*args,**kwargs)
            await asyncio.sleep(.15)
            return unit
        async def reserve(index):
            async with factory() as db:
                try:
                    await UnitService(db).transition_status(self.f.org_a,self.unit_id,'reserved',
                        actor_id=self.f.a,idempotency_key='synthetic-race-'+str(index))
                    await db.commit();return 'RESERVED'
                except HTTPException as error:
                    await db.rollback()
                    if error.status_code!=409:raise
                    return 'CONFLICT'
        with patch.object(UnitService,'get_unit',new=widen):
            outcomes=await asyncio.gather(reserve(1),reserve(2))
        self.assertCountEqual(outcomes,['RESERVED','CONFLICT'])
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(ProjectUnitStatusLog).where(
            ProjectUnitStatusLog.unit_id==self.unit_id)),1)
