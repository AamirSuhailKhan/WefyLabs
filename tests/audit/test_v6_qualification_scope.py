"""Real qualification HTTP and service scope for team-assigned contacts."""
import unittest
import uuid

from sqlalchemy import delete,func,select
from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.models.qualification_models import QualificationFact


class QualificationScopeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True);self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=self.f.b,role='agent'))
        self.team=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.b,phone='+12025550171',
            name='Synthetic team-assigned contact',source='v6',budget_currency='INR',budget_max=900000,status='active')
        self.foreign=Lead(id=uuid.uuid4(),organization_id=self.f.org_b,broker_id=self.f.a,phone='+12025550172',
            name='FOREIGN_QUALIFICATION_PRIVATE',source='v6',status='active')
        self.own=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,phone='+12025550173',source='v6')
        self.f.db.add_all([self.team,self.foreign,self.own]);await self.f.db.commit()

    async def test_owner_can_qualify_and_evaluate_team_assigned_contact_in_current_workspace(self):
        response=await self.f.client.get(f'/api/v1/leads/{self.team.id}/qualification')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['organization_id'],str(self.f.org_a))
        response=await self.f.client.post(f'/api/v1/leads/{self.team.id}/sales-actions/evaluate',json={})
        self.assertEqual(response.status_code,200,response.text)

    async def test_broker_cannot_qualify_foreign_workspace_contact_even_when_assigned_to_them(self):
        response=await self.f.client.get(f'/api/v1/leads/{self.foreign.id}/qualification')
        self.assertIn(response.status_code,[403,404],response.text)
        self.assertNotIn('FOREIGN_QUALIFICATION_PRIVATE',response.text)

    async def test_revoked_member_cannot_continue_qualification_with_a_valid_token(self):
        await self.f.db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id == self.f.org_a,
            OrganizationMember.broker_id == self.f.a));await self.f.db.commit()
        response=await self.f.client.get(f'/api/v1/leads/{self.own.id}/qualification')
        self.assertEqual(response.status_code,403,response.text)

    async def test_background_caller_cannot_bootstrap_foreign_facts_under_another_workspace(self):
        from fastapi import HTTPException
        from app.modules.lead_qualification.service import LeadQualificationDomainService
        with self.assertRaises(HTTPException):
            await LeadQualificationDomainService(self.f.db).get_lead_qualification_snapshot(str(self.f.org_a),str(self.foreign.id))
        count=await self.f.db.scalar(select(func.count()).select_from(QualificationFact).where(
            QualificationFact.organization_id == str(self.f.org_a),QualificationFact.lead_id == str(self.foreign.id)))
        self.assertEqual(count,0)
