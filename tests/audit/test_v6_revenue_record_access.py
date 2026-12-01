"""Actual JWT/PG record-level revenue access and explicit child ownership."""
import unittest
import uuid
from datetime import UTC,datetime,timedelta

from v6_fixtures import TenantFixture
from app.main import app
from app.models.broker import Broker
from app.models.calendar_models import SchedulingMeeting
from app.models.lead import Lead
from app.models.organization import Organization,OrganizationMember
from app.models.infrastructure_models import TimelineEvent
from app.models.property_models import PropertyListing
from app.models.transaction_models import DealTransaction
from app.modules.revenue_intelligence.service import RevenueIntelligenceService
from fastapi import HTTPException


class RevenueRecordAccessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.colleague=uuid.uuid4()
        self.f.db.add(Broker(id=self.colleague,name='Synthetic colleague',email=self.colleague.hex+'@example.invalid'))
        await self.f.db.flush()
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=self.colleague,role='agent'))
        self.own,self.unassigned,self.foreign=uuid.uuid4(),uuid.uuid4(),uuid.uuid4()
        for index,(lead,org,actor,name) in enumerate([
                (self.own,self.f.org_a,self.f.a,'OWN_REVENUE_JOURNEY_SENTINEL'),
                (self.unassigned,self.f.org_a,self.colleague,'COLLEAGUE_PRIVATE_JOURNEY_SENTINEL'),
                (self.foreign,self.f.org_b,self.f.b,'FOREIGN_WORKSPACE_JOURNEY_SENTINEL')]):
            self.f.db.add(Lead(id=lead,organization_id=org,broker_id=actor,name=name,
                phone='+1202555018'+str(index+5),pipeline_stage='qualified',score='hot'))
        await self.f.db.commit()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        self.routes={}
        suffixes={'get_lead_propensity':'/propensity/{lead_id}', 'get_lead_journey':'/journey/lead/{lead_id}'}
        for name,suffix in suffixes.items():
            selected=[path for path,item in app.openapi()['paths'].items()
                if path.startswith('/api/v1/revenue-intelligence/') and path.endswith(suffix)
                and item.get('get',{}).get('operationId','').startswith(name+'_')]
            self.assertEqual(len(selected),1,name);self.routes[name]=selected[0]

    async def call(self,name,lead_id=None):
        return await self.f.client.get(self.routes[name].replace('{lead_id}',str(lead_id or self.own)),headers=self.headers)

    async def agent(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        await self.f.db.commit()

    async def test_current_owner_propensity_control(self):
        response=await self.call('get_lead_propensity')
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        self.assertNotIn('features_used',response.json())

    async def test_assigned_agent_propensity_control(self):
        await self.agent();response=await self.call('get_lead_propensity')
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')

    async def test_agent_cannot_read_unassigned_lead_features(self):
        await self.agent();response=await self.call('get_lead_propensity',self.unassigned)
        with self.subTest('status'):self.assertIn(response.status_code,[403,404],response.text)
        with self.subTest('content'):self.assertNotIn('features_used',response.json())

    async def test_deleted_workspace_cannot_serve_record_features(self):
        org=await self.f.db.get(Organization,self.f.org_a);org.deleted_at=datetime.now(UTC)
        await self.f.db.commit()
        response=await self.call('get_lead_propensity')
        self.assertIn(response.status_code,[403,404],response.text)

    async def test_foreign_workspace_lead_remains_denied(self):
        response=await self.call('get_lead_propensity',self.foreign)
        self.assertEqual(response.status_code,404,response.text)

    async def test_revoked_formal_personal_workspace_does_not_fall_back_to_actor_id(self):
        personal=TenantFixture();self.addAsyncCleanup(personal.teardown);await personal.setup()
        lead_id=uuid.uuid4()
        personal.db.add(Lead(id=lead_id,organization_id=None,broker_id=personal.a,
            name='Synthetic legacy personal contact',phone='+12025550188',pipeline_stage='new',score='warm'))
        await personal.db.commit()
        await personal.db.delete(await personal.db.get(OrganizationMember,(personal.org_a,personal.a)))
        await personal.db.commit()
        response=await personal.client.get(self.routes['get_lead_propensity'].replace('{lead_id}',str(lead_id)),
            headers={'X-WefyLabs-Organization-Id':str(personal.org_a)})
        self.assertEqual(response.status_code,403,response.text)

    async def test_current_owner_journey_control(self):
        response=await self.call('get_lead_journey')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['lead_name'],'OWN_REVENUE_JOURNEY_SENTINEL')

    async def test_explicit_foreign_meeting_cannot_be_included_in_owned_journey(self):
        now=datetime.now(UTC)+timedelta(hours=2)
        self.f.db.add(SchedulingMeeting(id=str(uuid.uuid4()),organization_id=str(self.f.org_b),
            broker_id=self.f.b,lead_id=self.own,title='FOREIGN_MEETING_PRIVATE_SENTINEL',
            start_utc=now,end_utc=now+timedelta(minutes=30),customer_timezone='UTC',broker_timezone='UTC',
            duration_minutes=30,buffer_minutes_before=0,buffer_minutes_after=0,location_type='OFFICE',
            meeting_type='OFFICE_MEETING',status='CONFIRMED',virtual_provider='NONE'))
        await self.f.db.commit()
        response=await self.call('get_lead_journey')
        self.assertEqual(response.status_code,200,response.text)
        self.assertNotIn('FOREIGN_MEETING_PRIVATE_SENTINEL',response.text)

    async def test_journey_blocks_unassigned_agent_and_deleted_contact(self):
        await self.agent()
        response=await self.call('get_lead_journey',self.unassigned)
        self.assertEqual(response.status_code,403,response.text)
        lead=await self.f.db.get(Lead,self.own);lead.deleted_at=datetime.now(UTC)
        await self.f.db.commit()
        for name in self.routes:
            with self.subTest(name=name):
                response=await self.call(name)
                self.assertEqual(response.status_code,404,response.text)

    async def test_journey_includes_owned_meeting_and_only_lead_timeline(self):
        now=datetime.now(UTC)+timedelta(hours=2)
        self.f.db.add(SchedulingMeeting(id=str(uuid.uuid4()),organization_id=str(self.f.org_a),
            broker_id=self.f.a,lead_id=self.own,title='OWN_MEETING_CONTROL',
            start_utc=now,end_utc=now+timedelta(minutes=30),customer_timezone='UTC',broker_timezone='UTC',
            duration_minutes=30,buffer_minutes_before=0,buffer_minutes_after=0,location_type='OFFICE',
            meeting_type='OFFICE_MEETING',status='CONFIRMED',virtual_provider='NONE'))
        for org,kind,title in [(self.f.org_a,'lead','OWN_TIMELINE_CONTROL'),
                (self.f.org_a,'property','OTHER_RESOURCE_PRIVATE_SENTINEL'),
                (self.f.org_b,'lead','FOREIGN_TIMELINE_PRIVATE_SENTINEL')]:
            self.f.db.add(TimelineEvent(organization_id=str(org),resource_type=kind,
                resource_id=str(self.own),event_type='note_added',title=title,event_metadata={}))
        await self.f.db.commit()
        response=await self.call('get_lead_journey')
        self.assertEqual(response.status_code,200,response.text)
        for text in ['OWN_MEETING_CONTROL','OWN_TIMELINE_CONTROL','RECORDED_UNVERIFIED']:
            self.assertIn(text,response.text)
        for text in ['OTHER_RESOURCE_PRIVATE_SENTINEL','FOREIGN_TIMELINE_PRIVATE_SENTINEL']:
            self.assertNotIn(text,response.text)

    async def test_direct_services_require_current_actor_including_suspension(self):
        svc=RevenueIntelligenceService(self.f.db)
        methods=[svc.journeys.get_lead_journey,svc.propensity.calculate_lead_propensity]
        for method in methods:
            with self.subTest(method=method.__name__,context='missing'):
                with self.assertRaises(HTTPException) as error:await method(self.f.org_a,self.own)
                self.assertEqual(error.exception.status_code,403)
        actor=await self.f.db.get(Broker,self.f.a);actor.onboarding_status='SUSPENDED'
        await self.f.db.commit()
        for method in methods:
            with self.subTest(method=method.__name__,context='suspended'):
                with self.assertRaises(HTTPException) as error:
                    await method(self.f.org_a,self.own,actor_id=self.f.a)
                self.assertEqual(error.exception.status_code,403)

    async def test_ai_journey_carries_actor_and_does_not_infer_contact_owner(self):
        from app.modules.ai_agent.tool_executor.executor import _handle_get_lead_revenue_journey
        ctx={'db':self.f.db,'organization_id':self.f.org_a,'broker_id':self.f.a}
        result=await _handle_get_lead_revenue_journey({'lead_id':str(self.own)},ctx)
        self.assertTrue(result.success)
        await self.agent()
        with self.assertRaises(HTTPException) as error:
            await _handle_get_lead_revenue_journey({'lead_id':str(self.unassigned)},ctx)
        self.assertEqual(error.exception.status_code,403)
        del ctx['broker_id']
        with self.assertRaises(HTTPException) as error:
            await _handle_get_lead_revenue_journey({'lead_id':str(self.own)},ctx)
        self.assertEqual(error.exception.status_code,403)

    async def test_transactions_require_owned_property_and_broker_and_withhold_money(self):
        property_id=uuid.uuid4()
        self.f.db.add(PropertyListing(id=property_id,organization_id=self.f.org_a,broker_id=self.f.a,
            title='Owned synthetic listing',description='Synthetic',price=100,area_value=800,currency_code='USD'))
        await self.f.db.flush()
        deals=[]
        for broker,prop,title in [(self.f.a,property_id,'OWN_TRANSACTION_CONTROL'),
                (self.f.a,self.f.properties[0],'FOREIGN_PROPERTY_TRANSACTION_SENTINEL'),
                (self.f.b,property_id,'FOREIGN_BROKER_TRANSACTION_SENTINEL')]:
            deal=DealTransaction(id=uuid.uuid4(),broker_id=broker,lead_id=self.own,property_id=prop,
                deal_name=title,agreed_price=123456.78,currency='USD',estimated_commission_amount=543.21)
            self.f.db.add(deal);deals.append(deal)
        lead=await self.f.db.get(Lead,self.own);lead.budget_max=0
        await self.f.db.commit()
        response=await self.call('get_lead_journey')
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn('OWN_TRANSACTION_CONTROL',response.text)
        for text in ['FOREIGN_PROPERTY_TRANSACTION_SENTINEL','FOREIGN_BROKER_TRANSACTION_SENTINEL',
                '123456.78','543.21','₹']:
            with self.subTest(text=text):self.assertNotIn(text,response.text)
        data=response.json()
        self.assertIsNone(data['budget_max']);self.assertEqual(data['financial_evidence_status'],'UNAVAILABLE')
        await self.f.db.refresh(lead);self.assertEqual(lead.budget_max,0)
        for deal in deals:
            await self.f.db.refresh(deal)
            self.assertEqual(deal.currency,'USD');self.assertEqual(deal.agreed_price,123456.78)
