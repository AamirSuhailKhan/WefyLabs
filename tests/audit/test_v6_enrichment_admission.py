"""Actual authenticated unavailable contract and bounded seed FX isolation."""
import contextlib
import importlib.util
import io
import unittest
from datetime import UTC,datetime,timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch

from sqlalchemy import delete,select,func
from sqlalchemy.ext.asyncio import async_sessionmaker
from v6_fixtures import POSTGRES,TenantFixture
from app.models.global_models import ExchangeRate,ExchangeRateSnapshot
from app.modules.global_.currencies.exchange_rate_service import ExchangeRateService


class EnrichmentAdmissionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()

    async def test_authenticated_legacy_routes_do_not_expose_or_mutate_profiles(self):
        from app.models.enrichment_models import LeadEnrichment,ConfidenceScore,EnrichmentHistory
        async def counts():
            return [await self.f.db.scalar(select(func.count()).select_from(model))
                for model in [LeadEnrichment,ConfidenceScore,EnrichmentHistory]]
        before=await counts()
        for method,path in [('get','/api/v1/enrichment/profile/synthetic-unavailable'),
            ('post','/api/v1/enrichment/enrich/synthetic-unavailable'),('post','/api/v1/enrichment/replay/synthetic-unavailable'),
            ('get','/api/v1/enrichment/metrics')]:
            with self.subTest(path=path):
                response=await self.f.client.request(method,path,headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)})
                self.assertEqual(response.status_code,501)
                self.assertEqual(response.headers.get('cache-control'),'no-store')
        self.assertEqual(await counts(),before)

    async def test_unavailable_routes_still_require_actual_authentication(self):
        response=await self.f.client.get('/api/v1/enrichment/metrics',headers={'Authorization':''})
        self.assertIn(response.status_code,{401,403})

    @unittest.skipUnless(POSTGRES,'Seed phase isolation requires the actual outer PostgreSQL transaction')
    async def test_metadata_seed_never_creates_quotes_or_rewrites_existing_quote_evidence(self):
        script=Path(__file__).resolve().parents[2]/'apps/api/scripts/seed_global_data.py'
        spec=importlib.util.spec_from_file_location('v6_local_fx_seed_probe',script)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        module.CURRENCIES=[];module.COUNTRIES=[];module.MARKETS=[]
        await self.f.db.execute(delete(ExchangeRate));await self.f.db.execute(delete(ExchangeRateSnapshot))
        observed=datetime.now(UTC)-timedelta(minutes=10)
        current=ExchangeRate(base_currency='USD',quote_currency='INR',rate=Decimal('1.23456789'),
            provider='synthetic-preserved-source',valid_from=observed,is_active=True)
        self.f.db.add(current);await self.f.db.flush();current_id=current.id
        factory=async_sessionmaker(bind=self.f.connection,expire_on_commit=False,join_transaction_mode='create_savepoint')
        with patch.object(module,'create_async_engine',return_value=SimpleNamespace(dispose=AsyncMock())),\
            patch.object(module,'sessionmaker',return_value=factory),contextlib.redirect_stdout(io.StringIO()):
            await module.seed('synthetic-outer-transaction')
        await self.f.db.refresh(current)
        self.assertEqual(current.id,current_id);self.assertEqual(current.rate,Decimal('1.23456789'))
        self.assertEqual(current.valid_from,observed)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(ExchangeRate)),1)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(ExchangeRateSnapshot)),0)

    async def test_known_bootstrap_quotes_are_not_current_or_historical_market_evidence(self):
        await self.f.db.execute(delete(ExchangeRate).where(ExchangeRate.base_currency=='USD',ExchangeRate.quote_currency=='INR'))
        await self.f.db.execute(delete(ExchangeRateSnapshot).where(ExchangeRateSnapshot.base_currency=='USD',ExchangeRateSnapshot.quote_currency=='INR'))
        now=datetime.now(UTC)
        self.f.db.add(ExchangeRate(base_currency='USD',quote_currency='INR',rate=Decimal('83.5'),
            provider='seed_data',valid_from=now,is_active=True))
        self.f.db.add(ExchangeRateSnapshot(base_currency='USD',quote_currency='INR',rate=Decimal('83.5'),
            provider='seed_data',snapshot_date=now.date()))
        await self.f.db.flush();service=ExchangeRateService(self.f.db)
        current=await service.get_rate('USD','INR');historical=await service.get_historical_rate('USD','INR',now.date())
        self.assertEqual(current.status,'FX_UNAVAILABLE');self.assertEqual(historical.status,'FX_UNAVAILABLE')
