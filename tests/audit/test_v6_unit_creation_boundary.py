"""Real PG/JWT unit creation must preserve tenant, parent and atomic effects."""
import asyncio
import unittest
import uuid
from datetime import UTC,datetime
from unittest.mock import AsyncMock,patch

from fastapi import HTTPException
from sqlalchemy import func,select

from v6_fixtures import POSTGRES,TenantFixture
from sqlalchemy.ext.asyncio import async_sessionmaker
import test_v6_unit_reservations as inventory_fixtures
from app.models.inventory_models import (ProjectUnit,ProjectUnitStatusLog,RealEstateProject,
    ProjectPhase,ProjectBuilding,ProjectFloor,InventoryAvailabilitySnapshot)
from app.models.organization import Organization,OrganizationMember
from app.models.broker import Broker
from app.models.outbox_models import OutboxEvent
from app.models.property_models import PropertyListing
from app.modules.inventory.service import UnitService


class UnitCreationBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.project_id=uuid.uuid4()
        self.project=RealEstateProject(id=self.project_id,organization_id=self.f.org_a,broker_id=self.f.a,
            project_code='CREATE-'+uuid.uuid4().hex,project_name='Synthetic owned creation project')
        self.other_project=RealEstateProject(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            project_code='OTHER-'+uuid.uuid4().hex,project_name='Synthetic other owned project')
        self.f.db.add_all([self.project,self.other_project]);await self.f.db.flush()
        self.phase=ProjectPhase(id=uuid.uuid4(),organization_id=self.f.org_a,project_id=self.project_id,
            phase_code='OWN',phase_name='Owned phase')
        self.other_phase=ProjectPhase(id=uuid.uuid4(),organization_id=self.f.org_a,project_id=self.other_project.id,
            phase_code='OTHER',phase_name='Wrong project phase')
        self.foreign_phase=ProjectPhase(id=uuid.uuid4(),organization_id=self.f.org_b,project_id=self.f.project_b,
            phase_code='PRIVATE',phase_name='Foreign private phase')
        self.f.db.add_all([self.phase,self.other_phase,self.foreign_phase]);await self.f.db.flush()
        self.building=ProjectBuilding(id=uuid.uuid4(),organization_id=self.f.org_a,phase_id=self.phase.id,
            building_code='OWN',building_name='Own building')
        self.other_building=ProjectBuilding(id=uuid.uuid4(),organization_id=self.f.org_a,phase_id=self.other_phase.id,
            building_code='OTHER',building_name='Wrong project building')
        self.f.db.add_all([self.building,self.other_building]);await self.f.db.flush()
        self.floor=ProjectFloor(id=uuid.uuid4(),organization_id=self.f.org_a,building_id=self.building.id,floor_number=1)
        self.other_floor=ProjectFloor(id=uuid.uuid4(),organization_id=self.f.org_a,building_id=self.other_building.id,floor_number=1)
        self.f.db.add_all([self.floor,self.other_floor]);await self.f.db.commit()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}

    def payload(self,**extra):
        return dict(unit_number='Synthetic101',unit_type='apartment',currency='USD',**extra)

    async def create(self,project_id=None,**extra):
        return await self.f.client.post(f'/api/v1/inventory/projects/{project_id or self.project_id}/units',
            headers=self.headers,json=self.payload(**extra))

    async def counts(self):
        return [await self.f.db.scalar(select(func.count()).select_from(model))
                for model in [ProjectUnit,ProjectUnitStatusLog,OutboxEvent]]

    async def test_foreign_project_is_rejected_without_creating_malformed_stock(self):
        before=await self.counts()
        response=await self.create(self.f.project_b)
        self.assertEqual(response.status_code,404,response.text)
        self.assertEqual(await self.counts(),before)

    async def test_deleted_project_cannot_receive_new_units(self):
        self.project.deleted_at=datetime.now(UTC);await self.f.db.commit()
        before=await self.counts();response=await self.create()
        self.assertEqual(response.status_code,404,response.text)
        self.assertEqual(await self.counts(),before)

    async def test_viewer_cannot_create_inventory_through_http(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        member.role='viewer';await self.f.db.commit()
        before=await self.counts();response=await self.create()
        self.assertEqual(response.status_code,403,response.text)
        self.assertEqual(await self.counts(),before)

    async def test_direct_service_rechecks_current_membership(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        await self.f.db.delete(member);await self.f.db.commit();before=await self.counts()
        with self.assertRaises(HTTPException) as error:
            await UnitService(self.f.db).create_unit(self.f.org_a,self.f.a,self.payload(project_id=self.project_id))
        self.assertEqual(error.exception.status_code,403)
        await self.f.db.commit();self.assertEqual(await self.counts(),before)

    async def test_foreign_and_wrong_project_hierarchy_links_do_not_create_rows(self):
        before=await self.counts()
        for key,value in [('phase_id',self.foreign_phase.id),('phase_id',self.other_phase.id),
                          ('building_id',self.other_building.id),('floor_id',self.other_floor.id)]:
            with self.subTest(key=key,value=value):
                response=await self.create(**{key:str(value)})
                self.assertIn(response.status_code,[404,409],response.text)
                self.assertEqual(await self.counts(),before)

    async def test_foreign_and_deleted_listing_links_are_rejected(self):
        own=PropertyListing(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            title='Synthetic deleted link',description='Synthetic',price=100,area_value=800,
            deleted_at=datetime.now(UTC))
        self.f.db.add(own);await self.f.db.commit();before=await self.counts()
        for listing in [self.f.properties[0],own.id]:
            with self.subTest(listing=listing):
                response=await self.create(property_listing_id=str(listing))
                self.assertEqual(response.status_code,404,response.text)
                self.assertEqual(await self.counts(),before)

    async def test_owned_creation_records_actual_actor_log_outbox_and_counts(self):
        before=await self.counts()
        response=await self.create(phase_id=str(self.phase.id),building_id=str(self.building.id),floor_id=str(self.floor.id))
        self.assertEqual(response.status_code,201,response.text)
        unit=await self.f.db.get(ProjectUnit,uuid.UUID(response.json()['id']))
        self.assertEqual((unit.organization_id,unit.broker_id,unit.project_id),(self.f.org_a,self.f.a,self.project_id))
        log=await self.f.db.scalar(select(ProjectUnitStatusLog).where(ProjectUnitStatusLog.unit_id==unit.id))
        self.assertEqual(str(log.changed_by_id),str(self.f.a));self.assertEqual(log.changed_by_type,'user')
        self.assertEqual(await self.counts(),[x+1 for x in before])
        await self.f.db.refresh(self.project)
        self.assertEqual((self.project.total_units,self.project.available_units),(1,1))

    async def test_status_log_failure_cannot_leave_a_unit_after_caller_commit(self):
        before=await self.counts()
        with patch.object(UnitService,'_write_status_log',new=AsyncMock(side_effect=RuntimeError('Synthetic log failure'))):
            with self.assertRaisesRegex(RuntimeError,'Synthetic log failure'):
                await UnitService(self.f.db).create_unit(self.f.org_a,self.f.a,self.payload(project_id=self.project_id))
        await self.f.db.commit();self.assertEqual(await self.counts(),before)

    async def test_outbox_failure_cannot_leave_a_unit_after_caller_commit(self):
        before=await self.counts()
        with patch('app.infrastructure.outbox.outbox_service.OutboxService.record_event',
                   new=AsyncMock(side_effect=RuntimeError('Synthetic outbox failure'))):
            with self.assertRaisesRegex(RuntimeError,'Synthetic outbox failure'):
                await UnitService(self.f.db).create_unit(self.f.org_a,self.f.a,self.payload(project_id=self.project_id))
        await self.f.db.commit();self.assertEqual(await self.counts(),before)

    async def test_floor_only_uses_verified_parent_chain_without_mutating_caller_data(self):
        values=self.payload(project_id=self.project_id,floor_id=str(self.floor.id))
        original=dict(values)
        unit=await UnitService(self.f.db).create_unit(self.f.org_a,self.f.a,values)
        await self.f.db.commit()
        self.assertEqual(values,original)
        self.assertEqual((unit.phase_id,unit.building_id,unit.floor_id),(self.phase.id,self.building.id,self.floor.id))

    async def test_conflicting_and_malformed_link_requests_leave_no_effects(self):
        before=await self.counts()
        response=await self.create(phase_id=str(self.other_phase.id),building_id=str(self.building.id),floor_id=str(self.floor.id))
        self.assertEqual(response.status_code,409,response.text)
        for key in ['phase_id','building_id','floor_id','property_listing_id']:
            with self.subTest(key=key):
                response=await self.create(**{key:'malformed'})
                self.assertEqual(response.status_code,422,response.text)
        self.assertEqual(await self.counts(),before)

    async def test_deleted_ancestors_cannot_be_bypassed_with_a_floor_only_link(self):
        before=await self.counts()
        self.phase.deleted_at=datetime.now(UTC);await self.f.db.commit()
        response=await self.create(floor_id=str(self.floor.id))
        self.assertEqual(response.status_code,404,response.text)
        self.phase.deleted_at=None;self.building.deleted_at=datetime.now(UTC);await self.f.db.commit()
        response=await self.create(floor_id=str(self.floor.id))
        self.assertEqual(response.status_code,404,response.text)
        self.assertEqual(await self.counts(),before)

    async def test_suspended_actor_and_deleted_workspace_are_rechecked_by_service(self):
        broker=await self.f.db.get(Broker,self.f.a)
        broker.onboarding_status='SUSPENDED';await self.f.db.commit();before=await self.counts()
        with self.assertRaises(HTTPException) as error:
            await UnitService(self.f.db).create_unit(self.f.org_a,self.f.a,self.payload(project_id=self.project_id))
        self.assertEqual(error.exception.status_code,403)
        broker.onboarding_status='ONBOARDED'
        organization=await self.f.db.get(Organization,self.f.org_a)
        organization.deleted_at=datetime.now(UTC);await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:
            await UnitService(self.f.db).create_unit(self.f.org_a,self.f.a,self.payload(project_id=self.project_id))
        self.assertEqual(error.exception.status_code,403)
        await self.f.db.commit();self.assertEqual(await self.counts(),before)

    async def test_agent_cannot_use_another_agents_project(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        member.role='agent';self.project.broker_id=self.f.b;await self.f.db.commit()
        before=await self.counts();response=await self.create()
        self.assertEqual(response.status_code,403,response.text)
        self.assertEqual(await self.counts(),before)

    async def test_snapshot_failure_rolls_back_unit_log_counter_and_event(self):
        before=await self.counts()
        with patch('app.modules.inventory.service.InventorySnapshotService.materialize_snapshot',
                   new=AsyncMock(side_effect=RuntimeError('Synthetic snapshot failure'))):
            with self.assertRaisesRegex(RuntimeError,'Synthetic snapshot failure'):
                await UnitService(self.f.db).create_unit(self.f.org_a,self.f.a,self.payload(project_id=self.project_id))
        await self.f.db.commit();self.assertEqual(await self.counts(),before)
        project=await self.f.db.get(RealEstateProject,self.project_id)
        self.assertEqual((project.total_units,project.available_units),(0,0))

    async def test_caller_rollback_removes_the_entire_creation_bundle(self):
        before=await self.counts()
        snapshots=await self.f.db.scalar(select(func.count()).select_from(InventoryAvailabilitySnapshot))
        unit=await UnitService(self.f.db).create_unit(self.f.org_a,self.f.a,self.payload(project_id=self.project_id))
        unit_id=unit.id
        await self.f.db.rollback()
        self.assertIsNone(await self.f.db.get(ProjectUnit,unit_id))
        self.assertEqual(await self.counts(),before)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(InventoryAvailabilitySnapshot)),snapshots)
        project=await self.f.db.get(RealEstateProject,self.project_id)
        self.assertEqual((project.total_units,project.available_units),(0,0))

    async def test_duplicate_unit_code_returns_conflict_and_preserves_first_bundle(self):
        first=await self.create(unit_code='SYNTHETIC-REPEATED')
        self.assertEqual(first.status_code,201,first.text);before=await self.counts()
        second=await self.create(unit_code='SYNTHETIC-REPEATED')
        self.assertEqual(second.status_code,409,second.text)
        self.assertEqual(await self.counts(),before)


class UnitCreationRaceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if not POSTGRES:
            self.skipTest('Unit creation race requires actual PostgreSQL row locks')
        await inventory_fixtures.UnitReservationTests.asyncSetUp(self)

    async def race(self,codes):
        maker=async_sessionmaker(self.f.engine,expire_on_commit=False)
        ready=0
        gate=asyncio.Event()
        async def create(code):
            nonlocal ready
            async with maker() as db:
                await db.connection()
                ready+=1
                if ready==2:
                    gate.set()
                await gate.wait()
                try:
                    unit=await UnitService(db).create_unit(self.f.org_a,self.f.a,{
                        'project_id':self.project_id,'unit_code':code,'unit_number':code,
                        'unit_type':'apartment','currency':'USD'})
                    await db.commit()
                    return ('created',unit.id)
                except HTTPException as exc:
                    await db.rollback()
                    return ('rejected',exc.status_code)
        return await asyncio.wait_for(asyncio.gather(*(create(code) for code in codes)),timeout=20)

    async def assert_bundle(self,count):
        async with async_sessionmaker(self.f.engine,expire_on_commit=False)() as db:
            project=await db.get(RealEstateProject,self.project_id)
            self.assertEqual((project.total_units,project.available_units),(count+1,count+1))
            self.assertEqual(await db.scalar(select(func.count()).select_from(ProjectUnit).where(
                ProjectUnit.project_id==self.project_id)),count+1)
            self.assertEqual(await db.scalar(select(func.count()).select_from(ProjectUnitStatusLog).where(
                ProjectUnitStatusLog.organization_id==self.f.org_a)),count)
            self.assertEqual(await db.scalar(select(func.count()).select_from(OutboxEvent).where(
                OutboxEvent.tenant_id==str(self.f.org_a),OutboxEvent.event_type=='inventory.unit.created')),count)
            snapshot=await db.scalar(select(InventoryAvailabilitySnapshot).where(
                InventoryAvailabilitySnapshot.project_id==self.project_id).order_by(
                    InventoryAvailabilitySnapshot.snapshot_at.desc()).limit(1))
            self.assertEqual(snapshot.total_units,count+1)
            self.assertEqual(snapshot.available_units,count+1)
            self.assertIsNone(snapshot.price_range_available)

    async def test_two_creates_preserve_counts_snapshots_logs_and_outbox(self):
        result=await self.race(['RACE-A','RACE-B'])
        self.assertEqual([r[0] for r in result],['created','created'])
        self.assertNotEqual(result[0][1],result[1][1])
        await self.assert_bundle(2)

    async def test_same_code_race_creates_one_bundle_and_one_conflict(self):
        result=await self.race(['RACE-SAME','RACE-SAME'])
        self.assertEqual(sorted(r[0] for r in result),['created','rejected'])
        self.assertIn(('rejected',409),result)
        await self.assert_bundle(1)
