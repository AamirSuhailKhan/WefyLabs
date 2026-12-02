"""Actual JWT/PG global reports must not certify default samples or caller totals."""
import unittest
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import event

from v6_fixtures import TenantFixture
from app.models.broker import Broker
from app.models.organization import Organization, OrganizationMember
from app.modules.global_.analytics.cross_country_analytics import CrossCountryAnalyticsEngine


class GlobalRevenueAvailabilityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        self.path='/api/v1/global/analytics/revenue-consolidated'

    async def test_owner_cannot_receive_hardcoded_default_market_revenue(self):
        response=await self.f.client.get(self.path,headers=self.headers)
        with self.subTest('availability'):self.assertEqual(response.status_code,503,response.text)
        with self.subTest('cache'):self.assertEqual(response.headers.get('cache-control'),'no-store')
        for field in ['markets','total_consolidated_revenue','fx_method']:
            with self.subTest(field=field):self.assertNotIn(field,response.json())

    async def test_agent_cannot_receive_workspace_financial_report(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        member.role='agent';await self.f.db.commit()
        response=await self.f.client.get(self.path,headers=self.headers)
        self.assertEqual(response.status_code,403,response.text)

    async def test_selected_foreign_workspace_remains_denied(self):
        response=await self.f.client.get(self.path,headers={'X-WefyLabs-Organization-Id':str(self.f.org_b)})
        self.assertEqual(response.status_code,403,response.text)

    async def test_removed_membership_remains_denied(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        await self.f.db.delete(member);await self.f.db.commit()
        response=await self.f.client.get(self.path,headers=self.headers)
        self.assertEqual(response.status_code,403,response.text)

    async def denied_before_sql(self, **kwargs):
        queries=[]
        def before(*args):queries.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            with self.subTest('authority'):
                with self.assertRaises(HTTPException) as error:
                    await CrossCountryAnalyticsEngine(self.f.db).generate_global_revenue_report(
                        str(self.f.org_b),**kwargs)
                self.assertEqual(error.exception.status_code,403)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual(queries,[])

    async def test_actorless_default_cannot_invent_foreign_workspace_report(self):
        await self.denied_before_sql()

    async def test_actorless_empty_input_cannot_activate_sample_fallback(self):
        await self.denied_before_sql(market_revenues=[])

    async def test_actorless_caller_totals_are_not_authoritative_revenue(self):
        await self.denied_before_sql(market_revenues=[{'market_id':'synthetic-market',
            'market_name':'Unverified caller total','country_code':'US','native_currency':'USD',
            'amount':Decimal('123456789.12'),'deals':999}])

    async def test_bound_service_rechecks_role_and_removed_membership(self):
        service=CrossCountryAnalyticsEngine(self.f.db,actor_id=self.f.a)
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        for role,expected in [('owner',503),('manager',503),('agent',403),('read_only',403)]:
            member.role=role;await self.f.db.commit()
            with self.subTest(role=role):
                with self.assertRaises(HTTPException) as error:
                    await service.generate_global_revenue_report(str(self.f.org_a))
                self.assertEqual(error.exception.status_code,expected)
        await self.f.db.delete(member);await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:
            await service.generate_global_revenue_report(str(self.f.org_a))
        self.assertEqual(error.exception.status_code,403)

    async def test_bound_service_cannot_adopt_foreign_workspace(self):
        service=CrossCountryAnalyticsEngine(self.f.db,actor_id=self.f.a)
        with self.assertRaises(HTTPException) as error:
            await service.generate_global_revenue_report(str(self.f.org_b))
        self.assertEqual(error.exception.status_code,403)

    async def test_bound_service_rechecks_suspension_and_deleted_workspace(self):
        service=CrossCountryAnalyticsEngine(self.f.db,actor_id=self.f.a)
        actor=await self.f.db.get(Broker,self.f.a)
        previous_status=actor.onboarding_status
        actor.onboarding_status='SUSPENDED'
        await self.f.db.commit()
        with self.subTest('suspended'):
            with self.assertRaises(HTTPException) as error:
                await service.generate_global_revenue_report(str(self.f.org_a))
            self.assertEqual(error.exception.status_code,403)
        actor.onboarding_status=previous_status
        workspace=await self.f.db.get(Organization,self.f.org_a);workspace.deleted_at=datetime.now(UTC)
        await self.f.db.commit()
        with self.subTest('deleted workspace'):
            with self.assertRaises(HTTPException) as error:
                await service.generate_global_revenue_report(str(self.f.org_a))
            self.assertEqual(error.exception.status_code,403)

    async def test_unvalidated_currency_input_cannot_produce_a_financial_zero(self):
        for currency in ['USD','ZZZ','']:
            with self.subTest(currency=currency):
                response=await self.f.client.get(self.path,headers=self.headers,params={'target_currency':currency})
                self.assertEqual(response.status_code,503,response.text)
                self.assertEqual(response.headers.get('cache-control'),'no-store')
                self.assertNotIn('total_consolidated_revenue',response.json())

    async def test_configured_schema_declares_unavailable_and_public_country_reads_remain(self):
        from app.main import app
        schema=await self.f.client.get(app.openapi_url,headers=self.headers)
        self.assertEqual(schema.status_code,200,schema.text)
        responses=schema.json()['paths'][self.path]['get']['responses']
        self.assertIn('503',responses)
        self.assertNotIn('200',responses)
        response=await self.f.client.get('/api/v1/global/countries',headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        self.assertIsInstance(response.json()['countries'],list)
