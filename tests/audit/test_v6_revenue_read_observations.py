"""Real JWT/PostgreSQL source/leakage/overview reads must remain observations."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.models.property_models import PropertyListing
from app.models.transaction_models import DealTransaction
from app.models.revenue_intelligence_models import RevenueLeakageEvent


class RevenueReadObservationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.headers = {'X-WefyLabs-Organization-Id': str(self.f.org_a)}

    async def get(self, path):
        return await self.f.client.get('/api/v1/revenue-intelligence/' + path, headers=self.headers)

    async def leads(self, status='converted'):
        rows = []
        for index, currency in enumerate(['USD', 'INR']):
            row = Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
                name='Synthetic observation contact', phone='+1202555014'+str(index),
                score='warm', pipeline_stage='qualified', status=status,
                source='SYNTHETIC_RECORDED_CHANNEL', budget_max=100000, budget_currency=currency,
                updated_at=datetime.now(UTC)-timedelta(days=30))
            self.f.db.add(row)
            rows.append(row)
        await self.f.db.commit()
        return rows

    async def count_events(self):
        return await self.f.db.scalar(select(func.count(RevenueLeakageEvent.id)).where(
            RevenueLeakageEvent.organization_id == self.f.org_a))

    async def test_owner_empty_report_access_control(self):
        for path in ['sources', 'leakage', 'overview']:
            response = await self.get(path)
            with self.subTest(path=path): self.assertEqual(response.status_code, 200, response.text)

    async def test_source_status_labels_and_budgets_cannot_establish_revenue_or_conversion(self):
        rows = await self.leads()
        response = await self.get('sources')
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data['total_sources'], 1)
        source = data['by_source'][0]
        self.assertEqual(source['lead_count'], 2)
        for key in ['converted_count', 'conversion_rate_pct', 'estimated_revenue_estimate']:
            with self.subTest(field=key): self.assertIsNone(source[key])
        with self.subTest('recorded status'): self.assertEqual(source.get('recorded_converted_status_count'), 2)
        with self.subTest('ranking'): self.assertIsNone(data['top_source_by_conversion'])
        with self.subTest('evidence'): self.assertEqual(data.get('evidence_status'), 'RECORDED_UNVERIFIED')
        for row in rows:
            await self.f.db.refresh(row)
        self.assertEqual([(r.budget_max, r.budget_currency) for r in rows], [(100000, 'USD'), (100000, 'INR')])

    async def test_leakage_candidates_are_not_loss_events_or_stage_durations(self):
        await self.leads(status='lost')
        response = await self.get('leakage')
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        for key in ['total_leakage_events', 'total_estimated_value_at_risk_estimate']:
            with self.subTest(field=key): self.assertIsNone(data[key])
        with self.subTest('recorded candidates'): self.assertEqual(data.get('recorded_candidate_contacts'), 2)
        self.assertEqual(len(data['by_stage']), 1)
        stage = data['by_stage'][0]
        for key in ['lost_count', 'total_estimated_value_lost_estimate', 'avg_days_in_stage']:
            with self.subTest(field=key): self.assertIsNone(stage[key])
        with self.subTest('recorded status'): self.assertEqual(stage.get('recorded_lost_status_count'), 2)
        with self.subTest('evidence'): self.assertEqual(data.get('evidence_status'), 'RECORDED_UNVERIFIED')

    async def test_get_leakage_does_not_create_historical_events(self):
        await self.leads(status='lost')
        before = await self.count_events()
        response = await self.get('leakage')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(await self.count_events(), before)

    async def test_overview_does_not_assign_currency_or_attributed_receipts(self):
        leads = await self.leads()
        prop = PropertyListing(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            title='Synthetic owned property', description='Synthetic', price=100, area_value=800, currency_code='USD')
        self.f.db.add(prop)
        await self.f.db.flush()
        deal = DealTransaction(broker_id=self.f.a, lead_id=leads[0].id, property_id=prop.id,
            deal_name='Synthetic recorded commission stage', agreed_price=1000, currency='USD',
            current_stage='commission_received', estimated_commission_amount=99)
        self.f.db.add(deal)
        await self.f.db.commit()
        response = await self.get('overview')
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data['total_leads'], 2)
        for key in ['currency', 'realized_revenue', 'current_pipeline_estimate', 'revenue_at_risk_estimate',
                'attributed_revenue', 'unattributed_revenue', 'attribution_coverage_pct']:
            with self.subTest(field=key): self.assertIsNone(data[key])
        with self.subTest('presence'): self.assertEqual(data.get('recorded_source_field_coverage_pct'), 100)
        with self.subTest('evidence'): self.assertEqual(data.get('financial_evidence_status'), 'UNAVAILABLE')
        await self.f.db.refresh(deal)
        self.assertEqual((deal.estimated_commission_amount, deal.currency), (99, 'USD'))

    async def test_get_overview_does_not_create_historical_loss_events(self):
        await self.leads(status='lost')
        before = await self.count_events()
        response = await self.get('overview')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(await self.count_events(), before)

    async def test_report_tools_cannot_mark_recorded_data_verified(self):
        from app.modules.ai_agent.tool_executor.executor import (
            _handle_get_revenue_overview, _handle_get_leakage_summary,
            _handle_get_source_attribution, _handle_get_revenue_at_risk)
        ctx = {'db': self.f.db, 'organization_id': self.f.org_a, 'broker_id': self.f.a}
        for handler in [_handle_get_revenue_overview, _handle_get_leakage_summary,
                _handle_get_source_attribution, _handle_get_revenue_at_risk]:
            result = await handler({}, ctx)
            with self.subTest(tool=result.tool):
                self.assertTrue(result.success)
                self.assertFalse(result.source_verified)
                self.assertEqual(result.result.get('evidence_status'), 'RECORDED_UNVERIFIED')

    async def test_agent_cannot_read_or_write_workspace_report_data(self):
        await self.leads(status='lost')
        member = await self.f.db.get(OrganizationMember, (self.f.org_a, self.f.a))
        member.role = 'agent'
        await self.f.db.commit()
        for path in ['sources', 'leakage', 'overview']:
            response = await self.get(path)
            with self.subTest(path=path): self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(await self.count_events(), 0)

    async def test_existing_historical_event_is_preserved_without_recertification(self):
        leads = await self.leads(status='lost')
        event = RevenueLeakageEvent(id=uuid.uuid4(), organization_id=self.f.org_a, lead_id=leads[0].id,
            lost_at_stage='qualified', leakage_reason='UNKNOWN', estimated_value_lost=1234,
            source_channel='UNPROVEN_HISTORICAL_SOURCE_SENTINEL')
        self.f.db.add(event)
        await self.f.db.commit()
        response = await self.get('leakage')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn('UNPROVEN_HISTORICAL_SOURCE_SENTINEL', response.text)
        await self.f.db.refresh(event)
        self.assertEqual((event.estimated_value_lost, event.source_channel),
            (1234, 'UNPROVEN_HISTORICAL_SOURCE_SENTINEL'))

    async def test_blank_or_unknown_source_fields_do_not_count_as_present(self):
        rows = await self.leads()
        rows[0].source = ''
        rows[1].source = ' UNKNOWN '
        await self.f.db.commit()
        response = await self.get('overview')
        self.assertEqual(response.status_code, 200, response.text)
        with self.subTest('overview presence'):
            self.assertEqual(response.json().get('recorded_source_field_coverage_pct'), 0)
        response = await self.get('data-quality')
        self.assertEqual(response.status_code, 200, response.text)
        source = next(row for row in response.json()['issues'] if row['metric'] == 'leads_missing_source')
        with self.subTest('missing fields'):
            self.assertEqual((source['missing_count'], source['coverage_pct']), (2, 0))
        response = await self.get('sources')
        self.assertEqual(response.status_code, 200, response.text)
        with self.subTest('unverified unknown bucket'):
            self.assertEqual([(r['source'], r['lead_count']) for r in response.json()['by_source']], [('unknown', 2)])
