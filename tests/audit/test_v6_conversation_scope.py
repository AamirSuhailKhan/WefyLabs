"""Conversation intelligence must share current qualification access boundaries."""
import unittest
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import delete, select
from v6_fixtures import TenantFixture
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.modules.conversation_intelligence.service import ResponseIntelligenceService


class ConversationScopeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.own=Lead(broker_id=self.f.a,organization_id=self.f.org_a,name='Synthetic conversation contact',
            phone='+19995550871',status='active')
        self.legacy=Lead(broker_id=self.f.a,organization_id=None,name='UNASSIGNED_PRIVATE_CONTACT',
            phone='+19995550872',status='active')
        self.f.db.add_all([self.own,self.legacy]);await self.f.db.commit()
        self.broker=await self.f.db.get(Broker,self.f.a)

    async def test_owned_active_contact_is_readable(self):
        response=await self.f.client.get(f'/api/v1/leads/{self.own.id}/conversation/intelligence')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['lead_id'],str(self.own.id))

    async def test_unassigned_legacy_contact_cannot_follow_actor_into_actual_workspace(self):
        response=await self.f.client.get(f'/api/v1/leads/{self.legacy.id}/conversation/intelligence')
        self.assertEqual(response.status_code,404,response.text)
        self.assertNotIn('UNASSIGNED_PRIVATE_CONTACT',response.text)

    async def test_deleted_contact_is_not_readable(self):
        self.own.deleted_at=datetime.now(timezone.utc);await self.f.db.commit()
        response=await self.f.client.get(f'/api/v1/leads/{self.own.id}/conversation/intelligence')
        self.assertEqual(response.status_code,404,response.text)

    async def test_service_rejects_revoked_member_even_with_previously_loaded_actor(self):
        await self.f.db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id==self.f.org_a,
            OrganizationMember.broker_id==self.f.a));await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:
            await ResponseIntelligenceService(self.f.db)._validate_lead_tenant(str(self.own.id),str(self.f.org_a),self.broker)
        self.assertEqual(error.exception.status_code,403)

    async def test_agent_cannot_read_another_agents_contact_via_service(self):
        member=await self.f.db.scalar(select(OrganizationMember).where(OrganizationMember.organization_id==self.f.org_a,
            OrganizationMember.broker_id==self.f.a))
        member.role='agent';self.own.broker_id=self.f.b
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=self.f.b,role='agent'))
        await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:
            await ResponseIntelligenceService(self.f.db)._validate_lead_tenant(str(self.own.id),str(self.f.org_a),self.broker)
        self.assertEqual(error.exception.status_code,403)
