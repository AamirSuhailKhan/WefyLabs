"""Actual JWT/PG personal legacy isolation and native report query controls."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta

from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.broker import Broker
from app.models.calendar_models import SchedulingMeeting, Viewing
from app.models.property_models import PropertyListing
from app.models.revenue_autopilot_models import RevenueOpportunity, RevenueFeedbackLog
from app.models.transaction_models import DealTransaction
from app.models.organization import Organization, OrganizationMember
from app.modules.revenue_intelligence.service import RevenueIntelligenceService


class RevenueLegacyScopeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        for actor in [self.f.a,self.f.b]:
            self.f.db.add(Organization(id=actor,name='Synthetic personal workspace',slug='personal-'+actor.hex))
        await self.f.db.flush()
        self.f.db.add_all([
            OrganizationMember(organization_id=self.f.a,broker_id=self.f.a,role='owner'),
            OrganizationMember(organization_id=self.f.b,broker_id=self.f.b,role='owner'),
            OrganizationMember(organization_id=self.f.org_a,broker_id=self.f.b,role='agent'),
        ])
        self.own_lead=uuid.uuid4()
        self.own_personal_lead,self.peer_personal_lead,self.foreign_lead=uuid.uuid4(),uuid.uuid4(),uuid.uuid4()
        for index,(lid,org,actor,source) in enumerate([
                (self.own_lead,self.f.org_a,self.f.a,'OWN_TEAM_SOURCE_CONTROL'),
                (self.own_personal_lead,None,self.f.a,'OWN_PERSONAL_SOURCE_CONTROL'),
                (self.peer_personal_lead,None,self.f.b,'COLLEAGUE_PERSONAL_SOURCE_PRIVATE'),
                (self.foreign_lead,self.f.org_b,self.f.b,'FOREIGN_EXPLICIT_SOURCE_PRIVATE')]):
            self.f.db.add(Lead(id=lid,organization_id=org,broker_id=actor,source=source,
                name='Synthetic source isolation contact',phone='+1202555013'+str(index),
                score='warm',pipeline_stage='qualified',budget_max=None))
        await self.f.db.commit()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}

    async def get(self,path,organization_id=None):
        headers=self.headers if organization_id is None else {'X-WefyLabs-Organization-Id':str(organization_id)}
        return await self.f.client.get('/api/v1/revenue-intelligence/'+path,headers=headers)

    async def test_owner_team_source_control(self):
        response=await self.get('sources')
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn('OWN_TEAM_SOURCE_CONTROL',response.text)

    async def test_team_cannot_adopt_its_members_personal_null_workspace_contacts(self):
        response=await self.get('sources')
        self.assertEqual(response.status_code,200,response.text)
        for source in ['OWN_PERSONAL_SOURCE_CONTROL','COLLEAGUE_PERSONAL_SOURCE_PRIVATE']:
            with self.subTest(source=source):self.assertNotIn(source,response.text)

    async def test_team_funnel_counts_only_explicit_workspace_contacts(self):
        response=await self.get('funnel')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['total_leads'],1)

    async def test_owner_personal_namespace_retains_own_null_workspace_contacts(self):
        response=await self.get('sources',self.f.a)
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn('OWN_PERSONAL_SOURCE_CONTROL',response.text)
        self.assertNotIn('COLLEAGUE_PERSONAL_SOURCE_PRIVATE',response.text)
        self.assertNotIn('OWN_TEAM_SOURCE_CONTROL',response.text)

    async def test_colleague_personal_namespace_retains_its_owner_control(self):
        svc=RevenueIntelligenceService(self.f.db,actor_id=self.f.b)
        report=await svc.attribution.get_attribution_report(self.f.b)
        self.assertEqual([row['source'] for row in report['by_source']],['COLLEAGUE_PERSONAL_SOURCE_PRIVATE'])

    async def test_explicit_foreign_organization_is_never_adopted(self):
        response=await self.get('sources')
        self.assertEqual(response.status_code,200,response.text)
        self.assertNotIn('FOREIGN_EXPLICIT_SOURCE_PRIVATE',response.text)

    async def test_owner_data_quality_native_query_control(self):
        response=await self.get('data-quality')
        self.assertEqual(response.status_code,200,response.text)

    async def test_owner_team_metrics_native_query_control(self):
        response=await self.get('team')
        self.assertEqual(response.status_code,200,response.text)

    async def test_owner_leakage_items_unavailable_control(self):
        response=await self.get('leakage/items')
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')

    async def make_property(self):
        row=PropertyListing(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            title='Owned synthetic observation property',description='Synthetic',price=100,area_value=800,currency_code='USD')
        self.f.db.add(row);await self.f.db.flush();return row

    async def make_meeting(self,org,lead,title,property_id=None,meeting_type='CALL'):
        now=datetime.now(UTC)+timedelta(hours=2)
        row=SchedulingMeeting(id=str(uuid.uuid4()),organization_id=str(org),broker_id=self.f.a,
            lead_id=lead,title=title,meeting_type=meeting_type,status='CONFIRMED',start_utc=now,
            end_utc=now+timedelta(minutes=30),customer_timezone='UTC',broker_timezone='UTC',
            duration_minutes=30,buffer_minutes_before=0,buffer_minutes_after=0,location_type='OFFICE',virtual_provider='NONE')
        self.f.db.add(row);await self.f.db.flush()
        if property_id is not None:
            self.f.db.add(Viewing(meeting_id=row.id,property_id=str(property_id)))
            await self.f.db.flush()
        return row

    async def test_meetings_require_explicit_tag_and_visible_contact(self):
        await self.make_meeting(self.f.org_a,self.own_lead,'OWN_MEETING_CONTROL')
        await self.make_meeting(self.f.org_b,self.own_lead,'FOREIGN_TAG_PRIVATE')
        await self.make_meeting(self.f.org_a,self.foreign_lead,'FOREIGN_CONTACT_PRIVATE')
        await self.make_meeting(self.f.org_a,self.peer_personal_lead,'PERSONAL_CONTACT_PRIVATE')
        await self.f.db.commit()
        response=await self.get('team');self.assertEqual(response.status_code,200,response.text)
        actor=next(row for row in response.json()['agents'] if row['broker_id']==str(self.f.a))
        self.assertIsNone(actor['scheduled_appointments']);self.assertEqual(actor['recorded_meetings'],1)

    async def test_viewing_links_require_owned_property(self):
        prop=await self.make_property()
        await self.make_meeting(self.f.org_a,self.own_lead,'UNLINKED_RECORD_CONTROL')
        await self.make_meeting(self.f.org_a,self.own_lead,'OWN_VIEWING_CONTROL',prop.id)
        await self.make_meeting(self.f.org_a,self.own_lead,'FOREIGN_PROPERTY_PRIVATE',self.f.properties[0])
        await self.make_meeting(self.f.org_a,self.own_lead,'UNKNOWN_PROPERTY_REFERENCE','not-a-property')
        await self.f.db.commit()
        response=await self.get('team');self.assertEqual(response.status_code,200,response.text)
        actor=next(row for row in response.json()['agents'] if row['broker_id']==str(self.f.a))
        self.assertIsNone(actor['scheduled_appointments']);self.assertEqual(actor['recorded_meetings'],2)

    async def test_property_activity_does_not_invent_matches_qualifications_or_finance(self):
        prop=await self.make_property()
        await self.make_meeting(self.f.org_a,self.own_lead,'OWN_EXPLICIT_VIEWING',prop.id,meeting_type='SITE_VISIT')
        await self.make_meeting(self.f.org_b,self.own_lead,'FOREIGN_TAG_VIEWING',prop.id)
        await self.make_meeting(self.f.org_a,self.foreign_lead,'FOREIGN_CONTACT_VIEWING',prop.id)
        await self.make_meeting(self.f.org_a,self.own_lead,'UNLINKED_OWN_MEETING')
        await self.f.db.commit()
        response=await self.get('property/'+str(prop.id));self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        for key in ['price','total_matches','qualified_leads_count','appointments_count','site_visits_count',
                'deals_closed','confirmed_revenue','conversion_rate_pct']:
            with self.subTest(metric=key):self.assertIsNone(data.get(key))
        with self.subTest('recorded meetings'):self.assertEqual(data.get('recorded_meetings'),1)
        with self.subTest('recorded visit meeting'):self.assertEqual(data.get('recorded_site_visit_meetings'),1)
        with self.subTest('evidence'):self.assertEqual(data.get('evidence_status'),'RECORDED_UNVERIFIED')
        with self.subTest('finance'):self.assertEqual(data.get('financial_evidence_status'),'UNAVAILABLE')
        await self.f.db.refresh(prop);self.assertEqual((prop.price,prop.currency_code),(100,'USD'))

    async def test_absent_property_tool_result_cannot_claim_success_or_verification(self):
        from app.modules.ai_agent.tool_executor.executor import _handle_get_property_conversion_history
        result=await _handle_get_property_conversion_history({'property_id':str(self.f.properties[0])},
            {'db':self.f.db,'organization_id':self.f.org_a,'broker_id':self.f.a})
        self.assertFalse(result.success);self.assertIsNone(result.result)
        with self.subTest('status'):self.assertEqual(result.status,'not_found')
        with self.subTest('source'):self.assertFalse(result.source_verified)

    async def test_deal_counts_require_owned_lead_property_and_current_broker(self):
        prop=await self.make_property();outsider=uuid.uuid4()
        self.f.db.add(Broker(id=outsider,name='Synthetic outside broker',email=outsider.hex+'@example.invalid'))
        await self.f.db.flush()
        for broker,lead,property_id in [(self.f.a,self.own_lead,prop.id),
                (self.f.a,self.own_lead,self.f.properties[0]),(self.f.a,self.foreign_lead,prop.id),
                (outsider,self.own_lead,prop.id)]:
            self.f.db.add(DealTransaction(broker_id=broker,lead_id=lead,property_id=property_id,
                deal_name='Synthetic recorded-stage row',agreed_price=1000,currency='USD',
                current_stage='commission_received',estimated_commission_amount=10))
        await self.f.db.commit()
        response=await self.get('team');self.assertEqual(response.status_code,200,response.text)
        actor=next(row for row in response.json()['agents'] if row['broker_id']==str(self.f.a))
        self.assertIsNone(actor['closed_deals']);self.assertEqual(actor['recorded_commission_stage_deals'],1)

    async def test_opportunity_and_feedback_parent_graph_cannot_cross_workspaces(self):
        prop=await self.make_property();opportunities=[]
        for org,lead,property_id in [(self.f.org_a,self.own_lead,prop.id),
                (self.f.org_a,self.foreign_lead,prop.id),(self.f.org_a,self.own_lead,self.f.properties[0]),
                (self.f.org_b,self.own_lead,prop.id)]:
            row=RevenueOpportunity(id=uuid.uuid4(),organization_id=org,broker_id=self.f.a,lead_id=lead,
                property_id=property_id,opportunity_type='SYNTHETIC_SCOPE_CHECK',status='NEW',
                priority='LOW',urgency='LOW',opportunity_score=1,match_score=0,confidence=0,
                reason='Synthetic ownership test',why_now='Synthetic test only',dedup_key=uuid.uuid4().hex)
            self.f.db.add(row);opportunities.append(row)
        await self.f.db.flush()
        for opp,lead,property_id in [(opportunities[0],self.own_lead,prop.id),
                (opportunities[1],self.foreign_lead,prop.id),(opportunities[2],self.own_lead,self.f.properties[0]),
                (opportunities[3],self.own_lead,prop.id),(opportunities[0],self.foreign_lead,prop.id)]:
            self.f.db.add(RevenueFeedbackLog(opportunity_id=opp.id,organization_id=self.f.org_a,
                broker_id=self.f.a,lead_id=lead,property_id=property_id,action_type='FEEDBACK',rating='YES',
                actual_outcome='RECORDED_UNVERIFIED',features_snapshot={}))
        await self.f.db.commit()
        response=await self.get('funnel');self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['active_opportunities'],1)
        response=await self.get('outcomes');self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['total_feedback_records'],1)

    async def test_direct_canonical_string_ids_are_normalized(self):
        svc=RevenueIntelligenceService(self.f.db,actor_id=str(self.f.a))
        report=await svc.attribution.get_attribution_report(str(self.f.org_a))
        self.assertEqual([row['source'] for row in report['by_source']],['OWN_TEAM_SOURCE_CONTROL'])

    async def test_organization_uuid_cannot_imply_a_nonmember_broker_identity(self):
        unrelated=uuid.uuid4()
        self.f.db.add(Broker(id=unrelated,name='NONMEMBER_BROKER_PRIVATE',email=unrelated.hex+'@example.invalid'))
        self.f.db.add(Organization(id=unrelated,name='Synthetic independent workspace',slug='independent-'+unrelated.hex))
        await self.f.db.flush()
        self.f.db.add(OrganizationMember(organization_id=unrelated,broker_id=self.f.a,role='owner'))
        await self.f.db.commit()
        response=await self.get('team',unrelated);self.assertEqual(response.status_code,200,response.text)
        self.assertEqual([row['broker_id'] for row in response.json()['agents']],[str(self.f.a)])
        self.assertNotIn('NONMEMBER_BROKER_PRIVATE',response.text)

    async def test_owned_property_tool_exposes_recorded_unverified_observations(self):
        from app.modules.ai_agent.tool_executor.executor import _handle_get_property_conversion_history
        prop=await self.make_property();await self.f.db.commit()
        result=await _handle_get_property_conversion_history({'property_id':str(prop.id)},
            {'db':self.f.db,'organization_id':self.f.org_a,'broker_id':self.f.a})
        self.assertTrue(result.success);self.assertEqual(result.status,'success');self.assertFalse(result.source_verified)
        self.assertEqual(result.result['evidence_status'],'RECORDED_UNVERIFIED')
        self.assertEqual(result.result['financial_evidence_status'],'UNAVAILABLE')
        self.assertEqual(result.result['recorded_meetings'],0);self.assertIsNone(result.result['price'])
