"""Actual PG/JWT aggregate access; stored snapshots are observations, not audited money."""
import unittest
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import event, func, select

from v6_fixtures import TenantFixture
from app.models.broker import Broker
from app.models.organization import OrganizationMember
from app.models.organization import Organization
from app.models.property_models import PropertyListing
from app.main import app
from app.models.revenue_intelligence_models import RevenueFunnelSnapshot
from app.modules.revenue_intelligence.service import RevenueIntelligenceService
from app.modules.ai_agent.tool_executor.executor import _handle_get_outcome_history


class RevenueAggregateAccessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.snapshot_id=uuid.uuid4()
        for sid,org,sentinel in [(self.snapshot_id,self.f.org_a,'OWN_SNAPSHOT_CONTROL'),
                (uuid.uuid4(),self.f.org_b,'FOREIGN_SNAPSHOT_PRIVATE_SENTINEL')]:
            self.f.db.add(RevenueFunnelSnapshot(id=sid,organization_id=org,
                snapshot_date=datetime.now(UTC).replace(hour=0,minute=0,second=0,microsecond=0),
                period_type='DAILY',metrics={'recorded_note':sentinel}))
        await self.f.db.commit()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        self.ctx={'db':self.f.db,'organization_id':self.f.org_a,'broker_id':self.f.a}

    async def agent(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        await self.f.db.commit()

    async def test_owner_snapshot_availability_withholds_unproven_workspace_history(self):
        response=await self.f.client.get('/api/v1/revenue-intelligence/snapshots',headers=self.headers)
        self.assertEqual(response.status_code,503,response.text)
        self.assertNotIn('OWN_SNAPSHOT_CONTROL',response.text)
        self.assertNotIn('FOREIGN_SNAPSHOT_PRIVATE_SENTINEL',response.text)

    async def test_assigned_agent_cannot_read_workspace_snapshots(self):
        await self.agent()
        response=await self.f.client.get('/api/v1/revenue-intelligence/snapshots',headers=self.headers)
        with self.subTest('status'):self.assertEqual(response.status_code,403,response.text)
        with self.subTest('payload'):self.assertNotIn('OWN_SNAPSHOT_CONTROL',response.text)

    async def test_direct_snapshot_read_requires_actor(self):
        svc=RevenueIntelligenceService(self.f.db)
        with self.assertRaises(HTTPException) as error:
            await svc.snapshots.list_snapshots(self.f.org_b)
        self.assertEqual(error.exception.status_code,403)

    async def test_owner_ai_outcome_control(self):
        result=await _handle_get_outcome_history({},self.ctx)
        self.assertTrue(result.success)
        self.assertEqual(result.result['organization_id'],str(self.f.org_a))

    async def test_ai_outcome_cannot_omit_actor(self):
        del self.ctx['broker_id']
        with self.assertRaises(HTTPException) as error:await _handle_get_outcome_history({},self.ctx)
        self.assertEqual(error.exception.status_code,403)

    async def test_ai_outcome_cannot_select_foreign_workspace(self):
        self.ctx['organization_id']=self.f.org_b
        with self.assertRaises(HTTPException) as error:await _handle_get_outcome_history({},self.ctx)
        self.assertEqual(error.exception.status_code,403)

    async def test_ai_outcome_rechecks_suspension_and_report_role(self):
        await self.agent()
        with self.subTest('agent'):
            with self.assertRaises(HTTPException) as error:await _handle_get_outcome_history({},self.ctx)
            self.assertEqual(error.exception.status_code,403)

        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='owner'
        actor=await self.f.db.get(Broker,self.f.a);actor.onboarding_status='SUSPENDED'
        await self.f.db.commit()
        with self.subTest('suspended'):
            with self.assertRaises(HTTPException) as error:await _handle_get_outcome_history({},self.ctx)
            self.assertEqual(error.exception.status_code,403)

    async def test_current_report_roles_are_checked_per_request(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        for role,expected in [('admin',503),('manager',503),('agent',403),('read_only',403),('unknown_role',403)]:
            member.role=role;await self.f.db.commit()
            with self.subTest(role=role):
                response=await self.f.client.get('/api/v1/revenue-intelligence/snapshots',headers=self.headers)
                self.assertEqual(response.status_code,expected,response.text)

    async def test_bound_service_rechecks_role_and_membership(self):
        svc=RevenueIntelligenceService(self.f.db,actor_id=self.f.a)
        with self.assertRaises(HTTPException) as unavailable:
            await svc.snapshots.list_snapshots(self.f.org_a)
        self.assertEqual(unavailable.exception.status_code,503)
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:await svc.snapshots.list_snapshots(self.f.org_a)
        self.assertEqual(error.exception.status_code,403)
        member.role='owner';await self.f.db.commit()
        with self.assertRaises(HTTPException) as unavailable:
            await svc.snapshots.list_snapshots(self.f.org_a)
        self.assertEqual(unavailable.exception.status_code,503)
        await self.f.db.delete(member);await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:await svc.snapshots.list_snapshots(self.f.org_a)
        self.assertEqual(error.exception.status_code,403)

    async def test_actorless_public_report_operations_do_not_query_or_write(self):
        svc=RevenueIntelligenceService(self.f.db)
        operations=[(svc.funnel.get_funnel_summary,()),(svc.leakage.get_leakage_report,()),
            (svc.leakage.get_extended_leakage_items,()),(svc.outcomes.get_outcome_summary,()),
            (svc.attribution.get_attribution_report,()),(svc.learning.get_learning_summary,()),
            (svc.snapshots.capture,()),(svc.snapshots.list_snapshots,()),
            (svc.data_quality.get_data_quality_report,()),(svc.team.get_team_metrics,()),
            (svc.overview.get_overview,()),(svc.journeys.get_property_journey,(uuid.uuid4(),))]
        queries=[]
        def count_query(*args):queries.append(1)
        engine=self.f.engine.sync_engine;event.listen(engine,'before_cursor_execute',count_query)
        try:
            for method,args in operations:
                with self.subTest(operation=method.__name__):
                    with self.assertRaises(HTTPException) as error:await method(self.f.org_a,*args)
                    self.assertEqual(error.exception.status_code,403)
            self.assertEqual(len(queries),0)
        finally:event.remove(engine,'before_cursor_execute',count_query)

    async def test_agent_cannot_enter_legacy_http_report_operations_or_write_snapshots(self):
        await self.agent();selected=[]
        for path,item in app.openapi()['paths'].items():
            if not path.startswith('/api/v1/revenue-intelligence/') or '{lead_id}' in path:continue
            for method in ['get','post']:
                if method not in item:continue
                selected.append((method,path))
        self.assertGreaterEqual(len(selected),10)
        for method,path in selected:
            with self.subTest(method=method,path=path):
                response=await self.f.client.request(method.upper(),path.replace('{property_id}',str(uuid.uuid4())),
                    headers=self.headers,json={'period_type':'DAILY'} if method=='post' else None)
                self.assertEqual(response.status_code,403,response.text)
                self.assertEqual(response.headers.get('cache-control'),'no-store')
        total=await self.f.db.scalar(select(func.count(RevenueFunnelSnapshot.id)).where(
            RevenueFunnelSnapshot.organization_id.in_([self.f.org_a,self.f.org_b])))
        self.assertEqual(total,2)

    async def test_bound_foreign_actor_is_denied_but_own_workspace_remains_readable(self):
        svc=RevenueIntelligenceService(self.f.db,actor_id=self.f.b)
        with self.assertRaises(HTTPException) as error:await svc.snapshots.list_snapshots(self.f.org_a)
        self.assertEqual(error.exception.status_code,403)
        own=await svc.funnel.get_funnel_summary(self.f.org_b)
        self.assertEqual(own['organization_id'],str(self.f.org_b))
        with self.assertRaises(HTTPException) as unavailable:
            await svc.snapshots.list_snapshots(self.f.org_b)
        self.assertEqual(unavailable.exception.status_code,503)

    async def test_property_report_does_not_read_foreign_or_deleted_property(self):
        deleted=uuid.uuid4()
        self.f.db.add(PropertyListing(id=deleted,organization_id=self.f.org_a,broker_id=self.f.a,
            title='Synthetic deleted property',description='Synthetic',price=100,area_value=800,
            currency_code='USD',deleted_at=datetime.now(UTC)))
        await self.f.db.commit()
        svc=RevenueIntelligenceService(self.f.db,actor_id=self.f.a)
        for property_id in [deleted,self.f.properties[0]]:
            with self.subTest(property_id=property_id):
                result=await svc.journeys.get_property_journey(self.f.org_a,property_id,actor_id=self.f.a)
                self.assertIsNone(result)

    async def test_deleted_workspace_blocks_legacy_ai_report_handlers(self):
        from app.modules.ai_agent.tool_executor import executor
        workspace=await self.f.db.get(Organization,self.f.org_a);workspace.deleted_at=datetime.now(UTC)
        await self.f.db.commit()
        names=['get_revenue_overview','get_funnel_metrics','get_leakage_summary','get_source_attribution',
            'get_opportunity_flow','get_action_effectiveness','get_outcome_history','get_data_quality',
            'get_property_conversion_history','get_agent_action_history','get_revenue_at_risk']
        for name in names:
            with self.subTest(tool=name):
                with self.assertRaises(HTTPException) as error:
                    await getattr(executor,'_handle_'+name)({'property_id':str(self.f.properties[0])},self.ctx)
                self.assertEqual(error.exception.status_code,403)
