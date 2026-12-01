"""Actual JWT/PostgreSQL observations cannot certify finance, cohorts or history."""
import unittest
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, select

from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.models.property_models import PropertyListing
from app.models.transaction_models import DealTransaction
from app.models.revenue_intelligence_models import RevenueFunnelSnapshot
from app.modules.revenue_intelligence.service import RevenueIntelligenceService


class RevenueEvidenceAvailabilityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.headers = {'X-WefyLabs-Organization-Id': str(self.f.org_a)}
        self.svc = RevenueIntelligenceService(self.f.db, actor_id=self.f.a)

    async def get(self, path):
        return await self.f.client.get('/api/v1/revenue-intelligence/' + path, headers=self.headers)

    async def lead(self, stage='qualified', currency=None, budget=None):
        row = Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            name='Synthetic evidence contact', phone='+12025550133', score='warm',
            pipeline_stage=stage, budget_max=budget, budget_currency=currency, source="unknown", timeline=None)
        self.f.db.add(row)
        await self.f.db.flush()
        return row

    async def test_empty_funnel_retains_owner_record_count_control(self):
        response = await self.get('funnel')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['total_leads'], 0)

    async def test_mixed_currency_budgets_are_not_one_pipeline_amount(self):
        rows = [await self.lead(currency='USD', budget=100000), await self.lead(currency='INR', budget=100000)]
        await self.f.db.commit()
        response = await self.get('funnel')
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data['total_leads'], 2)
        with self.subTest('amount'): self.assertIsNone(data['estimated_pipeline_value_estimate'])
        with self.subTest('evidence'): self.assertEqual(data.get('financial_evidence_status'), 'UNAVAILABLE')
        for row in rows:
            await self.f.db.refresh(row)
        self.assertEqual([(r.budget_max, r.budget_currency) for r in rows], [(100000, 'USD'), (100000, 'INR')])

    async def test_estimated_commission_and_recorded_stage_are_not_confirmed_revenue(self):
        lead = await self.lead()
        prop = PropertyListing(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            title='Synthetic owned property', description='Synthetic', price=100, area_value=800, currency_code='USD')
        self.f.db.add(prop)
        await self.f.db.flush()
        deal = DealTransaction(broker_id=self.f.a, lead_id=lead.id, property_id=prop.id,
            deal_name='Synthetic stage observation', agreed_price=1000, currency='USD',
            current_stage='commission_received', estimated_commission_amount=99)
        self.f.db.add(deal)
        await self.f.db.commit()
        response = await self.get('funnel')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsNone(response.json()['confirmed_revenue'])
        await self.f.db.refresh(deal)
        self.assertEqual((deal.estimated_commission_amount, deal.currency), (99, 'USD'))

    async def test_current_status_counts_are_not_longitudinal_conversion_rates(self):
        await self.lead(stage='new')
        await self.lead(stage='contacted')
        await self.lead(stage='converted')
        await self.f.db.commit()
        response = await self.get('funnel')
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data['total_leads'], 3)
        with self.subTest('overall'): self.assertIsNone(data['overall_conversion_rate_pct'])
        with self.subTest('cohort'): self.assertEqual(data.get('conversion_evidence_status'), 'UNAVAILABLE')
        for row in data['stages']:
            with self.subTest(stage=row['stage']): self.assertIsNone(row['conversion_rate_pct'])
        self.assertEqual(sum(row['count'] for row in data['stages']), 3)

    async def test_empty_quality_report_cannot_certify_health(self):
        response = await self.get('data-quality')
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data['total_records_audited'], 0)
        self.assertEqual(data['issues'], [])
        with self.subTest('health'): self.assertIsNone(data['data_health_score_pct'])
        with self.subTest('evidence'): self.assertEqual(data.get('quality_evidence_status'), 'UNAVAILABLE')

    async def test_field_presence_keeps_zero_coverage_without_quality_severity(self):
        await self.lead()
        await self.f.db.commit()
        response = await self.get('data-quality')
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data['total_records_audited'], 1)
        self.assertIsNone(data['data_health_score_pct'])
        self.assertGreater(len(data['issues']), 0)
        for issue in data['issues']:
            with self.subTest(metric=issue['metric']):
                self.assertEqual((issue['missing_count'], issue['total_count'], issue['coverage_pct']), (1, 1, 0))
                self.assertIsNone(issue['severity'])

    async def seed_snapshot(self):
        row = RevenueFunnelSnapshot(id=uuid.uuid4(), organization_id=self.f.org_a,
            snapshot_date=datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0),
            period_type='DAILY', total_leads=777, confirmed_revenue=999,
            metrics={'old_private_source': 'UNPROVEN_LEGACY_SNAPSHOT_SENTINEL'})
        self.f.db.add(row)
        await self.f.db.commit()
        return row

    async def test_historical_snapshot_without_provenance_is_not_returned(self):
        row = await self.seed_snapshot()
        response = await self.get('snapshots')
        with self.subTest('status'): self.assertEqual(response.status_code, 503, response.text)
        with self.subTest('cache'): self.assertEqual(response.headers.get('cache-control'), 'no-store')
        with self.subTest('payload'): self.assertNotIn('UNPROVEN_LEGACY_SNAPSHOT_SENTINEL', response.text)
        await self.f.db.refresh(row)
        self.assertEqual((row.total_leads, row.confirmed_revenue), (777, 999))

    async def test_capture_and_recompute_do_not_overwrite_unproven_history(self):
        row = await self.seed_snapshot()
        for path in ['snapshots/capture', 'recompute']:
            response = await self.f.client.post('/api/v1/revenue-intelligence/' + path,
                headers=self.headers, json={'period_type': 'DAILY'})
            with self.subTest(path=path):
                self.assertEqual(response.status_code, 503, response.text)
                self.assertEqual(response.headers.get('cache-control'), 'no-store')
        await self.f.db.refresh(row)
        self.assertEqual((row.total_leads, row.confirmed_revenue), (777, 999))
        self.assertEqual(row.metrics, {'old_private_source': 'UNPROVEN_LEGACY_SNAPSHOT_SENTINEL'})
        count = await self.f.db.scalar(select(func.count(RevenueFunnelSnapshot.id)).where(
            RevenueFunnelSnapshot.organization_id == self.f.org_a))
        self.assertEqual(count, 1)

    async def test_snapshot_direct_entrypoints_withhold_unproven_history(self):
        await self.seed_snapshot()
        for method in [self.svc.snapshots.capture, self.svc.snapshots.list_snapshots]:
            with self.subTest(method=method.__name__):
                with self.assertRaises(HTTPException) as error:
                    await method(self.f.org_a)
                self.assertEqual(error.exception.status_code, 503)

    async def test_snapshot_availability_does_not_replace_current_authority(self):
        member = await self.f.db.get(OrganizationMember, (self.f.org_a, self.f.a))
        member.role = 'agent'
        await self.f.db.commit()
        for path in ['funnel', 'data-quality', 'snapshots']:
            response = await self.get(path)
            with self.subTest(path=path): self.assertEqual(response.status_code, 403, response.text)

    async def test_ai_record_reports_do_not_claim_source_verification(self):
        from app.modules.ai_agent.tool_executor.executor import _handle_get_funnel_metrics, _handle_get_data_quality
        ctx = {'db': self.f.db, 'organization_id': self.f.org_a, 'broker_id': self.f.a}
        for handler in [_handle_get_funnel_metrics, _handle_get_data_quality]:
            result = await handler({}, ctx)
            with self.subTest(tool=result.tool):
                self.assertTrue(result.success)
                self.assertFalse(result.source_verified)
                self.assertEqual(result.result.get('evidence_status'), 'RECORDED_UNVERIFIED')
