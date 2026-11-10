"""Effective newer recommendation HTTP contract must not fabricate trust/FX."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.property_models import PropertyListing
from app.models.recommendation_models import RecommendationItem
from sqlalchemy import select
from app.models.global_models import ExchangeRate
from app.modules.global_.currencies.exchange_rate_service import _rate_cache


class ModernMatchingHttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        _rate_cache.clear()
        self.f = TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.f.client.headers['X-WefyLabs-Organization-Id'] = str(self.f.org_a)
        self.lead = Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            phone='+19995550324', source='v6', status='active', property_type='apartment',
            budget_min=0, budget_max=100, budget_currency='INR')
        self.listing = PropertyListing(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            title='Synthetic INR listing',property_code='SYNTHETIC-RECORDED-CODE', description='Synthetic only', price=90, currency_code='INR',
            area_value=800, bedrooms=1, status='available')
        self.f.db.add_all([self.lead, self.listing])
        await self.f.db.commit()

    async def request(self):
        response = await self.f.client.post(f'/api/v1/leads/{self.lead.id}/recommendations/generate',
            json={'lead_id':str(self.lead.id), 'top_k':3})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def test_listing_record_is_not_calibrated_confidence_normalized_aed_or_verified_inventory(self):
        data = await self.request()
        self.assertEqual(len(data['items']), 1, data)
        item = data['items'][0]
        self.assertEqual(item['evidence_references']['property_code'],'SYNTHETIC-RECORDED-CODE')
        self.assertEqual(data['constraint_policy'],'STRICT_RECORDED_REQUIREMENTS')
        with self.subTest(claim='confidence'):
            self.assertIsNone(item['confidence'])
        with self.subTest(claim='AED conversion'):
            self.assertIsNone(item['normalized_price_aed'])
        with self.subTest(claim='independent inventory verification'):
            self.assertFalse(item['evidence_references'].get('inventory_verified', False))
        stored = await self.f.db.scalar(select(RecommendationItem).where(
            RecommendationItem.recommendation_id == data['recommendation_id']))
        self.assertIsNone(stored.recommendation_confidence)
        self.assertIsNone(stored.inventory_verified_at)

    async def test_missing_buyer_currency_cannot_be_inferred_to_authorize_affordability(self):
        self.lead.budget_currency = None
        await self.f.db.commit()
        data = await self.request()
        self.assertEqual(data['items'], [])

    async def test_matching_widget_aliases_preserve_truth_and_hard_currency_boundary(self):
        for suffix in ['property-matches', 'matches']:
            with self.subTest(route=suffix):
                response = await self.f.client.get(f'/api/v1/leads/{self.lead.id}/{suffix}')
                self.assertEqual(response.status_code, 200, response.text)
                item = response.json()['items'][0]
                self.assertIsNone(item['confidence'])
                self.assertIsNone(item['normalized_price_aed'])
        self.listing.currency_code = 'USD'
        self.listing.price = 1
        await self.f.db.commit()
        response = await self.f.client.get(f'/api/v1/leads/{self.lead.id}/matches?allow_alternatives=true')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['items'], [])

    async def test_valid_second_membership_cannot_reuse_other_workspace_matches(self):
        from app.models.organization import OrganizationMember
        self.f.db.add(OrganizationMember(organization_id=self.f.org_b, broker_id=self.f.a, role='owner'))
        await self.f.db.commit()
        for suffix in ['property-matches', 'matches']:
            response = await self.f.client.get(f'/api/v1/leads/{self.lead.id}/{suffix}')
            self.assertEqual(response.status_code, 200, response.text)
        self.f.client.headers['X-WefyLabs-Organization-Id'] = str(self.f.org_b)
        for suffix in ['property-matches', 'matches']:
            response = await self.f.client.get(f'/api/v1/leads/{self.lead.id}/{suffix}')
            self.assertEqual(response.status_code, 404, response.text)
            self.assertNotIn('Synthetic INR listing', response.text)

    async def test_dated_synthetic_fx_normalizes_then_expiry_removes_normalization(self):
        rate = ExchangeRate(id=uuid.uuid4(), base_currency='INR', quote_currency='AED', rate=Decimal('.04'),
            provider='SYNTHETIC_MODERN_V6', valid_from=datetime.now(UTC), is_active=True)
        self.f.db.add(rate)
        await self.f.db.commit()
        item = (await self.request())['items'][0]
        self.assertEqual(item['normalized_price_aed'], 3.6)
        self.assertEqual(item['fx_metadata']['fx_source'], 'SYNTHETIC_MODERN_V6')
        self.assertIsNone(item['confidence'])
        rate.valid_from = datetime.now(UTC)-timedelta(days=2)
        await self.f.db.commit()
        _rate_cache.clear()
        item = (await self.request())['items'][0]
        self.assertIsNone(item['normalized_price_aed'])

    async def test_downgrade_refuses_to_invent_evidence_for_unknown_rows(self):
        import importlib.util
        from pathlib import Path
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        data = await self.request()
        self.assertEqual(len(data['items']), 1)
        path = Path(__file__).resolve().parents[2]/'apps/api/alembic/versions/0059_unknown_recommendation_evidence.py'
        spec = importlib.util.spec_from_file_location('evidence_migration', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)

        def downgrade(connection):
            with Operations.context(MigrationContext.configure(connection)):
                migration.downgrade()

        connection = await self.f.db.connection()
        with self.assertRaisesRegex(RuntimeError, 'would invent evidence'):
            await connection.run_sync(downgrade)
