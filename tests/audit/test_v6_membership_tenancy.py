"""Resolve actual organization IDs and revalidate membership, not legacy broker aliases."""
import unittest
import uuid

from sqlalchemy import delete
from v6_fixtures import TenantFixture

from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.models.property_models import PropertyListing


class MembershipTests(unittest.IsolatedAsyncioTestCase):
    async def setup_fixture(self,separate):
        self.f=TenantFixture(separate_organizations=separate);self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.lead=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,phone='+19995550555',source='v6',status='active')
        self.properties=[uuid.uuid4(),uuid.uuid4()]
        self.f.db.add(self.lead)
        for pid in self.properties:
            self.f.db.add(PropertyListing(id=pid,organization_id=self.f.org_a,broker_id=self.f.a,title='Own organization listing',
                                          description='Synthetic',price=100,area_value=800,currency_code='INR'))
        await self.f.db.commit()

    async def compare(self,org):
        return await self.f.client.post('/api/v1/recommendations/compare',
            headers={'X-WefyLabs-Organization-Id':str(org)},json={'lead_id':str(self.lead.id),'property_ids':list(map(str,self.properties))})

    async def test_distinct_organization_owner_works_and_foreign_workspace_is_denied(self):
        await self.setup_fixture(True)
        own=await self.compare(self.f.org_a)
        self.assertEqual(own.status_code,200,own.text)
        denied=await self.compare(self.f.org_b)
        self.assertEqual(denied.status_code,403,denied.text)

    async def test_revoked_membership_cannot_continue_using_valid_broker_token(self):
        await self.setup_fixture(False)
        self.assertEqual((await self.compare(self.f.org_a)).status_code,200)
        await self.f.db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id==self.f.org_a,
                                                                OrganizationMember.broker_id==self.f.a))
        await self.f.db.commit()
        denied=await self.compare(self.f.org_a)
        self.assertEqual(denied.status_code,403,denied.text)
