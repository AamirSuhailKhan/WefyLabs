"""Real JWT and persisted operator allowlist policy; unknown is not healthy/paid."""
import unittest
from unittest.mock import patch

from sqlalchemy import func,select
from v6_fixtures import TenantFixture
from app.config import settings
from app.models.broker import Broker


class OperatorTruthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        broker=await self.f.db.get(Broker,self.f.a)
        policy=patch.object(settings,'SUPER_ADMIN_EMAILS',[broker.email])
        policy.start();self.addCleanup(policy.stop)

    async def test_overview_does_not_convert_record_counts_into_revenue_or_profit(self):
        response=await self.f.client.get('/api/v1/super-admin/overview')
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        for key in ['mrr_usd','arr_usd','trial_conversions_rate_pct','ai_infrastructure_cost_usd','net_profit_margin_pct']:
            self.assertIsNone(data['financials'][key],key)
        expected=await self.f.db.scalar(select(func.count()).select_from(Broker).where(Broker.onboarding_status=='ONBOARDED'))
        self.assertEqual(data['total_active_brokers'],expected)
        self.assertEqual(data['platform_status'],'UNKNOWN')

    async def test_unchecked_provider_worker_and_cache_health_are_unknown(self):
        response=await self.f.client.get('/api/v1/super-admin/overview')
        self.assertEqual(response.status_code,200,response.text)
        rows=response.json()['system_health']
        database=next(row for row in rows if row['component'].endswith(' Database'))
        self.assertEqual(database['status'],'REACHABLE')
        self.assertEqual(database['backend'],self.f.engine.dialect.name)
        self.assertGreaterEqual(database['latency_ms'],0)
        for row in rows:
            if row is database:continue
            self.assertEqual(row['status'],'UNKNOWN')
            self.assertIsNone(row['latency_ms'])

    async def test_ai_metrics_do_not_invent_provider_tokens_cost_or_quality(self):
        response=await self.f.client.get('/api/v1/super-admin/ai-observability')
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        for key in ['total_prompt_tokens','total_completion_tokens','total_ai_cost_usd','fallback_rate_pct','hallucination_flag_count']:
            self.assertIsNone(data[key],key)
        self.assertEqual(data['observability_scope'],'RECORDED_METADATA; ACCOUNT_USAGE_UNVERIFIED')

    async def test_unimplemented_maintenance_cannot_report_services_stopped(self):
        enabled=settings.LIVE_EXTERNAL_ACTIONS_ENABLED
        response=await self.f.client.post('/api/v1/super-admin/maintenance-mode',
            json={'maintenance_enabled':True,'reason':'Synthetic no-op must not claim operational containment'})
        self.assertEqual(response.status_code,501,'Unimplemented maintenance must be unavailable')
        self.assertEqual(settings.LIVE_EXTERNAL_ACTIONS_ENABLED,enabled)
        self.assertNotIn('"status":"success"',response.text)

    async def test_unimplemented_impersonation_cannot_mint_fake_identity_or_token(self):
        response=await self.f.client.post('/api/v1/super-admin/impersonate',json={'target_broker_id':str(self.f.b)})
        self.assertEqual(response.status_code,501,'Unimplemented impersonation must be unavailable')
        self.assertNotIn('impersonation_token',response.json())
        self.assertNotIn('target_broker_email',response.json())

    async def test_unavailable_incident_feed_cannot_invent_a_resolved_incident(self):
        response=await self.f.client.get('/api/v1/super-admin/incidents')
        self.assertEqual(response.status_code,503,response.text)
        self.assertNotIn('inc_2026',response.text)

    def test_cache_cannot_invent_latency_or_a_perfect_hit_ratio_without_observations(self):
        from app.core.cache_manager import HighScaleCacheManager
        with patch.dict(HighScaleCacheManager._STATS,{'hits':0,'misses':0},clear=True):
            stats=HighScaleCacheManager.get_performance_stats()
        self.assertIsNone(stats['avg_latency_ms'])
        self.assertIsNone(stats['hit_ratio_pct'])
        self.assertEqual(stats['scope'],'PROCESS_LOCAL')

    async def test_scaling_metadata_has_no_unmeasured_capacity_latency_or_cdn_guarantee(self):
        response=await self.f.client.get('/api/v1/scale/metrics')
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        self.assertIsNone(data['target_capacity'])
        self.assertIsNone(data['sub_second_guarantee'])
        self.assertIsNone(data['content_delivery_cdn'])
        self.assertEqual(data['evidence_status'],'NOT_BENCHMARKED')

    async def test_single_query_cannot_claim_a_completed_concurrent_load_test(self):
        response=await self.f.client.post('/api/v1/scale/load-test',json={'simulated_concurrent_requests':1000})
        self.assertEqual(response.status_code,501,response.text)
        self.assertNotIn('successful_requests',response.json())
        self.assertNotIn('sub_second_pass',response.json())

    async def test_scaling_status_requires_operator_authorization(self):
        import httpx
        from app.main import app
        with patch.object(settings,'SUPER_ADMIN_EMAILS',[]):
            response=await self.f.client.get('/api/v1/scale/metrics')
            self.assertEqual(response.status_code,403,response.text)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://v6.local') as anonymous:
            response=await anonymous.get('/api/v1/scale/metrics')
            self.assertEqual(response.status_code,401,response.text)

    async def test_ordinary_member_is_denied_before_any_operator_behavior(self):
        with patch.object(settings,'SUPER_ADMIN_EMAILS',[]):
            for method,path,payload in [('GET','overview',None),('GET','ai-observability',None),
                ('GET','incidents',None),('POST','maintenance-mode',{'maintenance_enabled':True}),
                ('POST','impersonate',{'target_broker_id':str(self.f.b)})]:
                with self.subTest(path=path):
                    response=await self.f.client.request(method,'/api/v1/super-admin/'+path,json=payload)
                    self.assertEqual(response.status_code,403,response.text)
