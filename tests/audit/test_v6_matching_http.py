"""Mounted matching pipeline with real synthetic rows/auth and dated rate records."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.models.global_models import ExchangeRate
from app.models.lead import Lead
from app.models.property_models import PropertyListing
from app.models.recommendation_models import BuyerProfile
from app.modules.global_.currencies.exchange_rate_service import _rate_cache
from sqlalchemy import select, delete
from v6_fixtures import TenantFixture


class MatchingHttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture();self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        # Only our explicitly synthetic rate fixtures in the validated disposable DB.
        # PostgreSQL outer rollback restores prior state; no customer/provider data touched.
        await self.f.db.execute(delete(ExchangeRate).where(
            ExchangeRate.provider.in_(['SYNTHETIC_V6_TEST','SYNTHETIC_STALE']),
            ExchangeRate.base_currency.in_(['INR','USD']), ExchangeRate.quote_currency=='AED'))
        self.lead=Lead(id=uuid.uuid4(),organization_id=self.f.a,broker_id=self.f.a,phone='+19995550333',
                       status='active',source='v6',budget_max=100,budget_currency='INR',country_code='IN')
        self.prop=PropertyListing(id=uuid.uuid4(),organization_id=self.f.a,broker_id=self.f.a,title='Own INR unit',
                                  description='Synthetic',price=200,area_value=800,currency_code='INR',status='available')
        self.f.db.add_all([self.lead,self.prop]);await self.f.db.commit();_rate_cache.clear()

    async def recommend(self):
        response=await self.f.client.post('/api/v1/recommendations',json={'lead_id':str(self.lead.id)})
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    async def test_empty_then_eligible_dated_fx_and_simulation_does_not_change_profile(self):
        self.assertEqual((await self.recommend())['items'],[])
        self.prop.price=90;await self.f.db.commit()
        data=await self.recommend()
        self.assertEqual(len(data['items']),1)
        self.assertIsNone(data['items'][0]['recommendation_confidence'])
        self.assertIsNone(data['items'][0]['normalized_price_aed'])
        self.f.db.add(ExchangeRate(id=uuid.uuid4(),base_currency='INR',quote_currency='AED',rate=Decimal('.04'),
                                   provider='SYNTHETIC_V6_TEST',valid_from=datetime.now(UTC),is_active=True))
        await self.f.db.commit();_rate_cache.clear()
        item=(await self.recommend())['items'][0]
        self.assertEqual(item['normalized_price_aed'],3.6)
        self.assertEqual(item['fx_metadata']['fx_source'],'SYNTHETIC_V6_TEST')
        response=await self.f.client.post('/api/v1/recommendations/simulate',json={'lead_id':str(self.lead.id),'budget_delta_pct':10})
        self.assertEqual(response.status_code,200,response.text)
        profile=(await self.f.db.execute(select(BuyerProfile).where(BuyerProfile.lead_id==str(self.lead.id)))).scalar_one()
        await self.f.db.refresh(profile)
        self.assertEqual(profile.max_budget,100)

    async def test_stale_rate_never_authorizes_cross_currency_affordability(self):
        self.prop.currency_code='USD';self.prop.price=1
        self.f.db.add(ExchangeRate(id=uuid.uuid4(),base_currency='USD',quote_currency='AED',rate=Decimal('3.67'),
                                   provider='SYNTHETIC_STALE',valid_from=datetime.now(UTC)-timedelta(days=2),is_active=True))
        await self.f.db.commit();_rate_cache.clear()
        self.assertEqual((await self.recommend())['items'],[])
