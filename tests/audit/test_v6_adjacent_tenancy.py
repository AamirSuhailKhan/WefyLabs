"""Adjacent profile, reverse matching and price-book parent boundaries."""
import unittest
import uuid
from datetime import date

from app.models.inventory_models import ProjectPriceBook, RealEstateProject
from app.models.lead import Lead
from app.models.property_models import PropertyListing
from app.models.recommendation_models import (
    BuyerProfile,
    Recommendation,
    RecommendationFeedback,
)
from app.modules.recommendation.buyer_profile.profile_builder import BuyerProfileBuilder
from sqlalchemy import func, select
from v6_fixtures import TenantFixture


class AdjacentTenantTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture()
        await self.f.setup()
        self.lead_a = Lead(id=uuid.uuid4(),broker_id=self.f.a,organization_id=self.f.a,phone='+19995550211',
                           source='v6',status='active',budget_max=100,budget_currency='INR')
        self.lead_b = Lead(id=uuid.uuid4(),broker_id=self.f.b,organization_id=self.f.b,phone='+19995550222',
                           source='v6',status='active',budget_max=100,budget_currency='INR')
        self.f.db.add_all([self.lead_a,self.lead_b])
        self.f.db.add(BuyerProfile(id=str(uuid.uuid4()),lead_id=str(self.lead_b.id),broker_id=str(self.f.b),
                                  organization_id=str(self.f.b),currency='INR',max_budget=100))
        await self.f.db.commit()

    async def asyncTearDown(self):
        await self.f.teardown()

    async def test_existing_foreign_profile_denied_before_read_or_create(self):
        builder=BuyerProfileBuilder(self.f.db)
        before=await self.f.db.scalar(select(func.count()).select_from(BuyerProfile))
        with self.assertRaises(ValueError):
            await builder.get_or_create_profile(str(self.lead_b.id),str(self.f.a),str(self.f.a))
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(BuyerProfile)),before)
        own=await builder.get_or_create_profile(str(self.lead_a.id),str(self.f.a),str(self.f.a))
        self.assertEqual(own.organization_id,str(self.f.a))
        self.assertEqual(own.currency,'INR')

    async def test_reverse_foreign_property_denied(self):
        response=await self.f.client.get(f'/api/v1/recommendations/properties/{self.f.properties[0]}/matching-leads')
        self.assertEqual(response.status_code,404,response.text)
        self.assertNotIn('Synthetic B',response.text)

    async def test_feedback_cannot_mutate_foreign_session_and_own_feedback_succeeds(self):
        foreign=Recommendation(id=str(uuid.uuid4()),lead_id=str(self.lead_b.id),broker_id=str(self.f.b),organization_id=str(self.f.b))
        self.f.db.add(foreign);await self.f.db.commit()
        before=await self.f.db.scalar(select(func.count()).select_from(RecommendationFeedback))
        response=await self.f.client.post(f'/api/v1/recommendations/{foreign.id}/feedback',
            params={'lead_id':str(self.lead_b.id)},json={'property_id':str(self.f.properties[0]),'action':'saved'})
        self.assertEqual(response.status_code,404,response.text)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(RecommendationFeedback)),before)
        own=Recommendation(id=str(uuid.uuid4()),lead_id=str(self.lead_a.id),broker_id=str(self.f.a),organization_id=str(self.f.a))
        prop=PropertyListing(id=uuid.uuid4(),organization_id=self.f.a,broker_id=self.f.a,title='Own',description='Synthetic',price=100,area_value=800)
        self.f.db.add_all([own,prop]);await self.f.db.commit()
        response=await self.f.client.post(f'/api/v1/recommendations/{own.id}/feedback',
            params={'lead_id':str(self.lead_a.id)},json={'property_id':str(prop.id),'action':'saved'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(RecommendationFeedback)),before+1)

    async def test_foreign_project_cannot_receive_book_and_publish_is_tenant_scoped(self):
        before=await self.f.db.scalar(select(func.count()).select_from(ProjectPriceBook))
        response=await self.f.client.post(f'/api/v1/inventory/projects/{self.f.project_b}/price-books',
                                         json={'effective_from':date.today().isoformat()})
        self.assertEqual(response.status_code,404,response.text)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(ProjectPriceBook)),before)
        project=RealEstateProject(id=uuid.uuid4(),organization_id=self.f.a,broker_id=self.f.a,
                                  project_code='A-OWN',project_name='A own')
        self.f.db.add(project);await self.f.db.commit()
        response=await self.f.client.post(f'/api/v1/inventory/projects/{project.id}/price-books',
                                         json={'effective_from':date.today().isoformat()})
        self.assertEqual(response.status_code,201,response.text)
        response=await self.f.client.post(f'/api/v1/inventory/price-books/{self.f.book_b}/publish')
        self.assertEqual(response.status_code,404,response.text)
