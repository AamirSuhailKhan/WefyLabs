"""NULL workspace rows cannot follow an owner's memberships across clients."""
import unittest
import uuid

from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.organization import Organization,OrganizationMember
from app.models.property_models import PropertyListing


class LegacyWorkspaceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.f.db.add(OrganizationMember(organization_id=self.f.org_b,broker_id=self.f.a,role='owner'))
        self.lead=Lead(broker_id=self.f.a,organization_id=self.f.org_a,phone='+19995550781',source='v6',
            status='active',budget_max=100,budget_currency='INR',property_type='apartment')
        self.legacy_lead=Lead(broker_id=self.f.a,organization_id=None,phone='+19995550782',source='v6',
            status='active',budget_max=100,budget_currency='INR',property_type='apartment')
        self.legacy_listing=PropertyListing(broker_id=self.f.a,organization_id=None,title='LEGACY_UNASSIGNED_LISTING',
            description='Synthetic legacy row',price=90,currency_code='INR',area_value=800,bedrooms=1,status='available')
        self.owned=PropertyListing(broker_id=self.f.a,organization_id=self.f.org_a,title='Recorded workspace A listing',
            description='Synthetic assigned row',price=90,currency_code='INR',area_value=800,bedrooms=1,status='available')
        self.f.db.add_all([self.lead,self.legacy_lead,self.legacy_listing,self.owned]);await self.f.db.commit()

    async def test_unassigned_contact_is_not_inferred_into_either_selected_workspace(self):
        for org in [self.f.org_a,self.f.org_b]:
            self.f.client.headers['X-WefyLabs-Organization-Id']=str(org)
            for route,method in [('matches','get'),('recommendations/generate','post')]:
                with self.subTest(org=str(org),route=route):
                    url=f'/api/v1/leads/{self.legacy_lead.id}/{route}'
                    response=await getattr(self.f.client,method)(url,**({'json':{'lead_id':str(self.legacy_lead.id)}} if method=='post' else {}))
                    self.assertEqual(response.status_code,404,response.text)

    async def test_unassigned_listing_is_not_shared_into_actual_workspace_matches(self):
        self.f.client.headers['X-WefyLabs-Organization-Id']=str(self.f.org_a)
        for route,method in [('matches','get'),('recommendations/generate','post')]:
            url=f'/api/v1/leads/{self.lead.id}/{route}'
            response=await getattr(self.f.client,method)(url,**({'json':{'lead_id':str(self.lead.id)}} if method=='post' else {}))
            self.assertEqual(response.status_code,200,response.text)
            self.assertNotIn('LEGACY_UNASSIGNED_LISTING',response.text)
            self.assertIn('Recorded workspace A listing',response.text)

    async def test_coalesced_personal_namespace_retains_owner_only_legacy_compatibility(self):
        self.f.db.add(Organization(id=self.f.a,name='Synthetic personal workspace',slug='personal-'+uuid.uuid4().hex))
        await self.f.db.flush()
        self.f.db.add(OrganizationMember(organization_id=self.f.a,broker_id=self.f.a,role='owner'))
        await self.f.db.commit()
        self.f.client.headers['X-WefyLabs-Organization-Id']=str(self.f.a)
        response=await self.f.client.post(f'/api/v1/leads/{self.legacy_lead.id}/recommendations/generate',
            json={'lead_id':str(self.legacy_lead.id)})
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn('LEGACY_UNASSIGNED_LISTING',response.text)
        self.assertNotIn('Recorded workspace A listing',response.text)

    async def test_workflow_cannot_infer_unassigned_contact_into_selected_workspace(self):
        from app.modules.workflow.actions.action_registry import ActionRegistry
        for org in [self.f.org_a,self.f.org_b]:
            with self.subTest(org=str(org)):
                with self.assertRaisesRegex(ValueError,'unavailable'):
                    await ActionRegistry(self.f.db)._lead({}, {'lead_id':str(self.legacy_lead.id)},str(org))
