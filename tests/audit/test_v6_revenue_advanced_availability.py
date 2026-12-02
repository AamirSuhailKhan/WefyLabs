"""Actual JWT/PG advanced legacy surfaces require current authority and evidence."""
import inspect
import re
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import event, select

from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.models.sales_pipeline_models import RevenueEvent, RevenueEventType
from app.modules.revenue_intelligence.service import RevenueIntelligenceService
from app.modules.revenue_intelligence import service_b09
from app.modules.revenue_intelligence.router_b09 import router_b09
from app.modules.revenue_intelligence.service_b09 import RevenueIntelligenceServiceV2, RevenueLedgerReader


class AdvancedRevenueAvailabilityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.headers = {'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        self.lead = Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic unverified outreach candidate',phone='+12025550160',source='SYNTHETIC_EXTENDED_RULE',
            status='pending',pipeline_stage='new',score='hot',budget_max=100000,budget_currency='USD',
            created_at=datetime.now(UTC)-timedelta(days=2),updated_at=datetime.now(UTC)-timedelta(days=2))
        self.f.db.add(self.lead)
        # Legacy rows use a broker namespace without a formal workspace. They
        # must not be adopted into the selected team view or recertified.
        for org,amount,currency in [(self.f.a,'777','USD'),(self.f.org_b,'333','USD'),(self.f.org_b,'444','INR')]:
            self.f.db.add(RevenueEvent(id=uuid.uuid4(),organization_id=org,
                event_type=RevenueEventType.PAYMENT_RECEIVED,amount=Decimal(amount),currency=currency,
                source='SYNTHETIC_UNVERIFIED',actor_type='SYSTEM',payload={'fixture':True}))
        await self.f.db.commit()

    async def analytics(self,organization_id=None):
        headers=self.headers if organization_id is None else {'X-WefyLabs-Organization-Id':str(organization_id)}
        return await self.f.client.get('/api/v1/analytics/revenue',headers=headers)

    async def agent(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        member.role='agent'
        await self.f.db.commit()

    async def test_extended_classification_is_unavailable_for_authorized_owner(self):
        response=await self.f.client.get('/api/v1/revenue-intelligence/leakage/items',headers=self.headers)
        with self.subTest('status'):self.assertEqual(response.status_code,503,response.text)
        with self.subTest('cache'):self.assertEqual(response.headers.get('cache-control'),'no-store')
        with self.subTest('outreach'):self.assertNotIn('Initiate automated',response.text)
        with self.subTest('financial impact'):self.assertNotIn('100000',response.text)
        await self.f.db.refresh(self.lead)
        self.assertEqual((self.lead.budget_max,self.lead.budget_currency),(100000,'USD'))

    async def test_direct_extended_classification_cannot_emit_unreviewed_outreach(self):
        svc=RevenueIntelligenceService(self.f.db,actor_id=self.f.a)
        with self.assertRaises(HTTPException) as error:
            await svc.leakage.get_extended_leakage_items(self.f.org_a)
        self.assertEqual(error.exception.status_code,503)

    async def test_extended_agent_denial_precedes_availability(self):
        await self.agent()
        response=await self.f.client.get('/api/v1/revenue-intelligence/leakage/items',headers=self.headers)
        self.assertEqual(response.status_code,403,response.text)

    async def test_b09_owner_cannot_receive_unvalidated_verified_all_currency_metrics(self):
        response=await self.analytics()
        with self.subTest('status'):self.assertEqual(response.status_code,503,response.text)
        with self.subTest('cache'):self.assertEqual(response.headers.get('cache-control'),'no-store')
        with self.subTest('legacy namespace'):self.assertNotIn('777',str(response.json().get('detail')))

    async def test_b09_agent_cannot_read_workspace_financial_reports(self):
        await self.agent()
        response=await self.analytics()
        with self.subTest('status'):self.assertEqual(response.status_code,403,response.text)
        with self.subTest('payload'):self.assertNotIn('777',str(response.json().get('detail')))

    async def test_b09_cannot_ignore_selected_foreign_workspace(self):
        response=await self.analytics(self.f.org_b)
        with self.subTest('status'):self.assertEqual(response.status_code,403,response.text)
        with self.subTest('payload'):self.assertNotIn('777',str(response.json().get('detail')))

    async def test_b09_rechecks_deleted_membership(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        await self.f.db.delete(member)
        await self.f.db.commit()
        response=await self.analytics()
        with self.subTest('status'):self.assertEqual(response.status_code,403,response.text)
        with self.subTest('payload'):self.assertNotIn('777',str(response.json().get('detail')))

    async def test_actorless_b09_ledger_cannot_query_foreign_financial_rows(self):
        queries=[]
        def before(*args):queries.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            with self.subTest('authority'):
                with self.assertRaises(HTTPException) as error:
                    await RevenueLedgerReader(self.f.db).get_revenue_summary(self.f.org_b)
                self.assertEqual(error.exception.status_code,403)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual(queries,[])

    async def test_actorless_b09_ai_facade_cannot_read_foreign_summary(self):
        with self.assertRaises(HTTPException) as error:
            await RevenueIntelligenceServiceV2(self.f.db).ai_get_revenue_summary(self.f.org_b,None,None)
        self.assertEqual(error.exception.status_code,403)

    def operations(self, actor_id=None, organization_id=None):
        """Enumerate every public async operation, including mutation entry points."""
        result=[]
        for cls in vars(service_b09).values():
            if not inspect.isclass(cls) or cls.__module__ != service_b09.__name__:
                continue
            for name, method in vars(cls).items():
                if name.startswith('_') or not inspect.iscoroutinefunction(method):
                    continue
                arguments={}
                for key, parameter in inspect.signature(method).parameters.items():
                    if key=='self':continue
                    if key=='organization_id':arguments[key]=organization_id or self.f.org_b
                    elif key=='actor_id':arguments[key]=str(self.f.a)  # Event metadata cannot authorize.
                    elif parameter.default is inspect.Parameter.empty:arguments[key]=None
                result.append((cls.__name__+'.'+name, getattr(cls(self.f.db,actor_id=actor_id),name),arguments))
        self.assertEqual(len(result),22)
        return result

    async def test_every_actorless_public_operation_denies_before_sql(self):
        queries=[]
        def before(*args):queries.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            for name,method,arguments in self.operations():
                with self.subTest(operation=name):
                    with self.assertRaises(HTTPException) as error:await method(**arguments)
                    self.assertEqual(error.exception.status_code,403)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual(queries,[])

    async def test_bound_public_operations_recheck_current_membership(self):
        operations=self.operations(self.f.a,self.f.org_a)
        for name,method,arguments in operations:
            with self.subTest(operation=name,role='owner'):
                with self.assertRaises(HTTPException) as error:await method(**arguments)
                self.assertEqual(error.exception.status_code,503)
                self.assertEqual(error.exception.headers.get('Cache-Control'),'no-store')
        await self.agent()
        for name,method,arguments in operations:
            with self.subTest(operation=name,role='agent'):
                with self.assertRaises(HTTPException) as error:await method(**arguments)
                self.assertEqual(error.exception.status_code,403)

    async def test_all_b09_http_routes_enforce_selected_workspace_and_role(self):
        self.assertEqual(len(router_b09.routes),20)
        for context,expected in [('owner',503),('foreign',403),('invalid_auth',401),('agent',403)]:
            if context=='agent':await self.agent()
            headers=dict(self.headers) if context!='foreign' else {'X-WefyLabs-Organization-Id':str(self.f.org_b)}
            if context=='invalid_auth':headers['Authorization']='Bearer invalid-synthetic-token'
            for route in router_b09.routes:
                path='/api/v1'+re.sub(r'\{[^}]+\}',str(uuid.uuid4()),route.path)
                method=next(iter(route.methods))
                with self.subTest(context=context,path=route.path,method=method):
                    response=await self.f.client.request(method,path,headers=headers,**({'json':{}} if method=='POST' else {}))
                    self.assertEqual(response.status_code,expected,response.text)
                    self.assertEqual(response.headers.get('cache-control'),'no-store')
                    self.assertNotIn('777',str(response.json().get('detail')))
                    self.assertNotIn('net_revenue',response.json())
        rows=(await self.f.db.execute(select(RevenueEvent.amount,RevenueEvent.currency))).all()
        self.assertCountEqual([(str(amount),currency) for amount,currency in rows],
            [('777.0000','USD'),('333.0000','USD'),('444.0000','INR')])

    async def test_unreviewed_b09_routes_are_absent_from_configured_schema(self):
        from app.main import app
        response=await self.f.client.get(app.openapi_url,headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        paths=response.json()['paths']
        self.assertFalse(any(path.startswith('/api/v1/analytics/') for path in paths))
        self.assertIn('/api/v1/revenue-intelligence/sources',paths)
        self.assertIn('503',paths['/api/v1/revenue-intelligence/leakage/items']['get']['responses'])
