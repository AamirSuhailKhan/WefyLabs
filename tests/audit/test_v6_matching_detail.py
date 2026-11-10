"""Actual JWT/HTTP/PostgreSQL recommendation detail must not invent success."""
import unittest
import uuid
from unittest.mock import AsyncMock,patch

from sqlalchemy import func,select
from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.property_models import PropertyListing
from app.models.recommendation_models import Recommendation


class RecommendationDetailTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.lead=Lead(organization_id=self.f.org_a,broker_id=self.f.a,name='Synthetic detail contact',
            phone='+19995550771',source='v6',status='active',property_type='apartment',budget_max=100,budget_currency='INR')
        self.listing=PropertyListing(organization_id=self.f.org_a,broker_id=self.f.a,title='Synthetic exact listing',
            description='Synthetic only',price=90,currency_code='INR',area_value=800,bedrooms=1,status='available')
        self.f.db.add_all([self.lead,self.listing]);await self.f.db.commit()
        response=await self.f.client.post(f'/api/v1/leads/{self.lead.id}/recommendations/generate',
            json={'lead_id':str(self.lead.id),'top_k':3})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(len(response.json()['items']),1,response.text)
        self.session_id=response.json()['recommendation_id']

    async def get(self,property_id,lead_id=None):
        return await self.f.client.get(f'/api/v1/leads/{lead_id or self.lead.id}/recommendations/{property_id}')

    async def count(self):
        return await self.f.db.scalar(select(func.count()).select_from(Recommendation).where(
            Recommendation.organization_id == str(self.f.org_a)))

    async def test_missing_and_foreign_ids_never_substitute_the_first_match(self):
        before=await self.count()
        for identifier in [uuid.uuid4(),self.f.properties[0]]:
            with self.subTest(identifier=str(identifier)):
                response=await self.get(identifier)
                self.assertEqual(response.status_code,404,response.text)
                self.assertNotIn('Synthetic exact listing',response.text)
        self.assertEqual(await self.count(),before)

    async def test_missing_lead_is_not_a_fabricated_active_recommendation(self):
        response=await self.get(self.listing.id,uuid.uuid4())
        self.assertEqual(response.status_code,404,response.text)

    async def test_exact_current_item_is_returned_without_creating_another_session(self):
        before=await self.count();response=await self.get(self.listing.id)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['property_id'],str(self.listing.id))
        self.assertIsNone(response.json()['confidence'])
        self.assertEqual(await self.count(),before)

    async def test_actual_session_id_returns_its_revalidated_items_without_rewriting_history(self):
        before=await self.count();response=await self.get(self.session_id)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['recommendation_id'],self.session_id)
        self.assertEqual(response.json()['detail_basis'],'CURRENT_REVALIDATION_OF_RECORDED_SESSION')
        self.assertEqual([row['property_id'] for row in response.json()['items']],[str(self.listing.id)])
        self.assertEqual(await self.count(),before)

    async def test_detail_revalidation_does_not_poison_a_later_persisted_generation_cache(self):
        response=await self.get(self.listing.id)
        self.assertEqual(response.status_code,200,response.text)
        generated=await self.f.client.post(f'/api/v1/leads/{self.lead.id}/recommendations/generate',
            json={'lead_id':str(self.lead.id),'top_k':50})
        self.assertEqual(generated.status_code,200,generated.text)
        self.assertIsNotNone(await self.f.db.get(Recommendation,generated.json()['recommendation_id']))

    async def test_malformed_cross_workspace_session_item_cannot_disclose_foreign_ids(self):
        from app.models.recommendation_models import RecommendationItem
        self.f.db.add(RecommendationItem(recommendation_id=self.session_id,property_id=str(self.f.properties[0]),
            rank_position=2,match_score=99))
        await self.f.db.commit()
        response=await self.get(self.session_id)
        self.assertEqual(response.status_code,404,response.text)
        self.assertNotIn(str(self.f.properties[0]),response.text)

    async def test_sold_item_is_not_reported_as_active(self):
        self.listing.status='sold';await self.f.db.commit()
        response=await self.get(self.listing.id)
        self.assertEqual(response.status_code,404,response.text)

    async def test_internal_failure_is_a_failure_without_exposing_raw_error(self):
        with patch('app.modules.property_recommendation.service.PropertyRecommendationService.generate_recommendations',
            new=AsyncMock(side_effect=RuntimeError('SYNTHETIC_INTERNAL_DETAIL_FAILURE'))):
            response=await self.get(self.listing.id)
        self.assertEqual(response.status_code,500,response.text)
        self.assertNotIn('SYNTHETIC_INTERNAL_DETAIL_FAILURE',response.text)
