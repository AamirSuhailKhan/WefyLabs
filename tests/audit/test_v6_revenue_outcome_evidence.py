"""Actual JWT/PG raw calendar/feedback/stage labels are not outcome evidence."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException

from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.models.property_models import PropertyListing
from app.models.calendar_models import SchedulingMeeting
from app.models.transaction_models import DealTransaction
from app.models.revenue_autopilot_models import RevenueOpportunity, RevenueFeedbackLog
from app.modules.revenue_intelligence.service import RevenueIntelligenceService


class RevenueOutcomeEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.headers = {'X-WefyLabs-Organization-Id': str(self.f.org_a)}
        self.lead = Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            name='Synthetic labelled contact', phone='+12025550150', score='warm',
            pipeline_stage='qualified', status='qualified', budget_max=100000, budget_currency='USD')
        self.prop = PropertyListing(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            title='Synthetic owned property', description='Synthetic', price=100, area_value=800, currency_code='USD')
        self.f.db.add_all([self.lead, self.prop])
        await self.f.db.flush()
        self.opp = RevenueOpportunity(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            lead_id=self.lead.id, opportunity_type='SYNTHETIC_RECORD_TYPE', status='DISMISSED',
            priority='LOW', urgency='LOW', opportunity_score=91, confidence=.99,
            feedback_rating='YES', reason='Synthetic fixture', why_now='No validated outcome', dedup_key=uuid.uuid4().hex)
        self.deal = DealTransaction(id=uuid.uuid4(), broker_id=self.f.a, lead_id=self.lead.id,
            property_id=self.prop.id, deal_name='Synthetic commission stage only', agreed_price=1000,
            currency='USD', current_stage='commission_received', estimated_commission_amount=99)
        self.f.db.add_all([self.opp, self.deal])
        await self.f.db.flush()
        self.feedback = RevenueFeedbackLog(id=uuid.uuid4(), opportunity_id=self.opp.id,
            organization_id=self.f.org_a, broker_id=self.f.a, lead_id=self.lead.id,
            action_type='CALL_LEAD', rating='YES', actual_outcome='SITE_VISIT_DONE',
            features_snapshot={'source':'UNVERIFIED_LABEL_ONLY'})
        self.f.db.add(self.feedback)
        self.meetings = []
        for index, kind in enumerate(['SITE_VISIT', 'site_visit']):
            start = datetime.now(UTC)+timedelta(hours=index+2)
            row = SchedulingMeeting(id=str(uuid.uuid4()), organization_id=str(self.f.org_a),
                broker_id=self.f.a, lead_id=self.lead.id, title='Synthetic cancelled future calendar row',
                meeting_type=kind, status='CANCELLED', start_utc=start, end_utc=start+timedelta(minutes=30),
                customer_timezone='UTC', broker_timezone='UTC', duration_minutes=30,
                buffer_minutes_before=0, buffer_minutes_after=0, location_type='OFFICE', virtual_provider='NONE')
            self.f.db.add(row)
            self.meetings.append(row)
        await self.f.db.commit()
        self.svc = RevenueIntelligenceService(self.f.db, actor_id=self.f.a)

    async def get(self, path):
        return await self.f.client.get('/api/v1/revenue-intelligence/' + path, headers=self.headers)

    async def agent(self):
        member = await self.f.db.get(OrganizationMember, (self.f.org_a, self.f.a))
        member.role = 'agent'
        await self.f.db.commit()

    async def test_owner_team_retains_current_assignment_count_control(self):
        response = await self.get('team')
        self.assertEqual(response.status_code, 200, response.text)
        row = next(x for x in response.json()['agents'] if x['broker_id'] == str(self.f.a))
        self.assertEqual(row['assigned_leads'], 1)

    async def test_cancelled_future_calendar_rows_are_not_completed_visits_or_bookings(self):
        response = await self.get('team')
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        row = next(x for x in data['agents'] if x['broker_id'] == str(self.f.a))
        for key in ['scheduled_appointments', 'completed_site_visits', 'closed_deals',
                'contacted_leads', 'qualified_leads', 'active_opportunities']:
            with self.subTest(field=key): self.assertIsNone(row[key])
        for key, expected in [('recorded_meetings',2), ('recorded_site_visit_meetings',2),
                ('recorded_commission_stage_deals',1), ('recorded_opportunities',1)]:
            with self.subTest(field=key): self.assertEqual(row.get(key), expected)
        with self.subTest('recorded stages'):
            self.assertEqual(row.get('recorded_stage_counts'), {'qualified':1})
        with self.subTest('physical evidence'):
            self.assertEqual(data.get('physical_outcome_evidence_status'), 'UNAVAILABLE')
        for meeting in self.meetings:
            await self.f.db.refresh(meeting)
            self.assertEqual(meeting.status, 'CANCELLED')

    async def test_feedback_visit_label_and_estimated_commission_stage_do_not_certify_wins(self):
        response = await self.get('outcomes')
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data['total_feedback_records'], 1)
        self.assertEqual([(r['outcome'],r['count']) for r in data['outcome_distribution']], [('SITE_VISIT_DONE',1)])
        for key in ['win_rate_pct', 'positive_feedback_count', 'negative_feedback_count',
                'completed_deals', 'avg_opportunity_score_at_win']:
            with self.subTest(field=key): self.assertIsNone(data[key])
        with self.subTest('commission stage'):
            self.assertEqual(data.get('recorded_commission_stage_deals'), 1)
        with self.subTest('outcomes evidence'):
            self.assertEqual(data.get('outcome_evidence_status'), 'UNAVAILABLE')
        await self.f.db.refresh(self.opp)
        self.assertEqual((self.opp.opportunity_score,self.opp.confidence), (91,.99))
        await self.f.db.refresh(self.feedback)
        self.assertEqual(self.feedback.actual_outcome, 'SITE_VISIT_DONE')

    async def test_stored_opportunities_are_not_an_evaluated_learning_or_performance_cohort(self):
        response = await self.get('learning-loop')
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        for key in ['top_opportunity_types', 'top_source_by_conversion',
                'total_opportunities_evaluated', 'total_positive_signals']:
            with self.subTest(field=key): self.assertIsNone(data[key])
        with self.subTest('method'): self.assertEqual(data['computation_method'], 'RECORDED_LABEL_COUNTS')
        with self.subTest('recorded rows'): self.assertEqual(data.get('recorded_opportunities'), 1)
        with self.subTest('recorded types'):
            self.assertEqual(data.get('recorded_opportunity_types'), [{'opportunity_type':'SYNTHETIC_RECORD_TYPE',
                'total_count':1,'recorded_status_counts':{'DISMISSED':1}}])
        with self.subTest('evidence'): self.assertEqual(data.get('learning_evidence_status'), 'UNAVAILABLE')

    async def test_unvalidated_propensity_is_unavailable_for_authorized_owner(self):
        response = await self.get('propensity/'+str(self.lead.id))
        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(response.headers.get('cache-control'), 'no-store')
        self.assertNotIn('data_window_days', response.text)
        self.assertNotIn('heuristic_v1', response.text)

    async def test_direct_propensity_method_cannot_publish_handpicked_score(self):
        with self.assertRaises(HTTPException) as error:
            await self.svc.propensity.calculate_lead_propensity(self.f.org_a,self.lead.id,actor_id=self.f.a)
        self.assertEqual(error.exception.status_code, 503)

    async def test_propensity_retains_assignment_and_current_actor_authority(self):
        await self.agent()
        response = await self.get('propensity/'+str(self.lead.id))
        with self.subTest('assigned availability'): self.assertEqual(response.status_code, 503, response.text)
        self.lead.broker_id = self.f.b
        await self.f.db.commit()
        response = await self.get('propensity/'+str(self.lead.id))
        with self.subTest('reassigned denial'): self.assertEqual(response.status_code, 403, response.text)
        with self.subTest('actorless'):
            with self.assertRaises(HTTPException) as error:
                await self.svc.propensity.calculate_lead_propensity(self.f.org_a,self.lead.id)
            self.assertEqual(error.exception.status_code, 403)

    async def test_agent_cannot_read_workspace_team_outcome_or_learning_reports(self):
        await self.agent()
        for path in ['team','outcomes','learning-loop']:
            response = await self.get(path)
            with self.subTest(path=path): self.assertEqual(response.status_code, 403, response.text)

    async def test_remaining_record_tools_cannot_claim_source_verification(self):
        from app.modules.ai_agent.tool_executor.executor import (
            _handle_get_opportunity_flow, _handle_get_action_effectiveness, _handle_get_outcome_history,
            _handle_get_agent_action_history, _handle_get_lead_revenue_journey)
        ctx = {'db':self.f.db,'organization_id':self.f.org_a,'broker_id':self.f.a,'lead_id':self.lead.id}
        for handler in [_handle_get_opportunity_flow, _handle_get_action_effectiveness, _handle_get_outcome_history,
                _handle_get_agent_action_history, _handle_get_lead_revenue_journey]:
            result = await handler({},ctx)
            with self.subTest(tool=result.tool):
                self.assertTrue(result.success)
                self.assertFalse(result.source_verified)

    async def test_opportunity_and_action_aliases_do_not_restore_performance_claims(self):
        for path in ['actions','opportunities']:
            response = await self.get(path)
            with self.subTest(path=path):
                self.assertEqual(response.status_code, 200, response.text)
                data = response.json()
                self.assertEqual(data.get('recorded_opportunities'), 1)
                self.assertIsNone(data.get('top_opportunity_types'))
                self.assertEqual(data.get('learning_evidence_status'), 'UNAVAILABLE')
                self.assertEqual(data.get('computation_method'), 'RECORDED_LABEL_COUNTS')

    async def test_configured_schema_does_not_advertise_a_successful_propensity_score(self):
        from app.main import app
        # Use the configured /api/v1 schema route rather than assuming a root URL.
        response = await self.f.client.get(app.openapi_url, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        schema = response.json()
        operation = schema['paths']['/api/v1/revenue-intelligence/propensity/{lead_id}']['get']
        self.assertNotIn('200', operation['responses'])
        unavailable = operation['responses']['503']
        self.assertIn('unavailable', unavailable['description'].lower())
        self.assertTrue(unavailable['content']['application/json']['schema']['$ref'].endswith('/UnavailableEvidenceDTO'))
