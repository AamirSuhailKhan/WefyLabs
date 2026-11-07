"""V6 safe-contract regressions: real JWT/auth/HTTP and synthetic SQLite, providers disabled."""
import unittest
import uuid
from datetime import date

from app.models.inventory_models import (
    PriceBookEntry,
    ProjectPriceBook,
    RealEstateProject,
)
from app.models.lead import Lead
from app.models.property_models import PropertyListing
from sqlalchemy import func, select
from v6_fixtures import TenantFixture


class V6SecurityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture()
        await self.f.setup()
        self.lead = Lead(id=uuid.uuid4(), broker_id=self.f.a, organization_id=self.f.a,
                         name='Synthetic V6 subject', phone='+19995550111', email='erase@example.invalid', source='v6', status='active')
        self.project = RealEstateProject(id=uuid.uuid4(), organization_id=self.f.a, broker_id=self.f.a,
                                        project_code='A-V6', project_name='Synthetic A')
        self.own = [uuid.uuid4(), uuid.uuid4()]
        self.f.db.add_all([self.lead, self.project])
        await self.f.db.flush()
        self.book = ProjectPriceBook(id=uuid.uuid4(), organization_id=self.f.a, project_id=self.project.id,
                                     version=1, title='A prices', effective_from=date.today())
        self.f.db.add(self.book)
        for pid in self.own:
            self.f.db.add(PropertyListing(id=pid, organization_id=self.f.a, broker_id=self.f.a, title='A authorized listing',
                                          description='Synthetic', price=100, area_value=800, currency_code='INR'))
        await self.f.db.commit()

    async def asyncTearDown(self):
        await self.f.teardown()

    async def test_compare_all_foreign_mixed_aliases_and_authorized_positive(self):
        for alias in ['/api/v1/recommendations/compare', '/api/v1/v1/recommendations/compare']:
            for ids in [self.f.properties, [self.own[0], self.f.properties[0]]]:
                with self.subTest(alias=alias, foreign=True):
                    response = await self.f.client.post(alias, json={'lead_id':str(self.lead.id), 'property_ids':list(map(str,ids))})
                    self.assertEqual(response.status_code, 404, response.text)
                    self.assertNotIn('Synthetic B', response.text)
            with self.subTest(alias=alias, foreign=False):
                response = await self.f.client.post(alias, json={'lead_id':str(self.lead.id), 'property_ids':list(map(str,self.own))})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()['compared_count'], 2)
                self.assertEqual({r['property_id'] for r in response.json()['properties']}, set(map(str,self.own)))

    async def test_price_book_foreign_parent_denied_no_mutation_and_own_write(self):
        before = await self.f.db.scalar(select(func.count()).select_from(PriceBookEntry))
        response = await self.f.client.post(f'/api/v1/inventory/price-books/{self.f.book_b}/entries', json={'base_price':'123.00'})
        self.assertEqual(response.status_code,404,response.text)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(PriceBookEntry)),before)
        response = await self.f.client.post(f'/api/v1/inventory/price-books/{self.book.id}/entries', json={'base_price':'123.00'})
        self.assertEqual(response.status_code,201,response.text)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(PriceBookEntry)),before+1)

    async def test_security_claims_and_erasure_status_are_evidence_bound(self):
        response = await self.f.client.get('/api/v1/compliance/security-status')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['soc2_readiness'],'UNKNOWN')
        self.assertEqual(response.json()['iso27001_readiness'],'UNKNOWN')
        self.assertEqual(response.json()['tenant_isolation'],'UNKNOWN')
        response = await self.f.client.post('/api/v1/compliance/gdpr/forget',json={'lead_id':str(self.lead.id)})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['status'],'PARTIAL')
        self.assertTrue(response.json()['incomplete_reasons'])
        await self.f.db.refresh(self.lead)
        self.assertIsNone(self.lead.email)
        self.assertNotEqual(self.lead.phone,'+19995550111')
        self.assertIsNotNone(self.lead.deleted_at)
