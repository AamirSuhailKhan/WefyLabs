"""Real JWT/HTTP/PostgreSQL recovery projections; no auth or database mocks."""
import unittest
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.organization import OrganizationMember


class RecoveryReadTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.own=Lead(id=uuid.uuid4(),broker_id=self.f.a,organization_id=self.f.org_a,
            name='Synthetic review contact',phone='+19995550391',source='v6',status='active')
        self.foreign=Lead(id=uuid.uuid4(),broker_id=self.f.b,organization_id=self.f.org_b,
            name='FOREIGN_PRIVATE_CONTACT',phone='+19995550392',source='v6',status='active')
        self.f.db.add_all([self.own,self.foreign]);await self.f.db.commit()

    async def test_queue_search_detail_and_counts_are_scoped_to_selected_workspace(self):
        response=await self.f.client.get('/api/v1/recovery/queue?page_size=1')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['total'],1)
        self.assertNotIn('FOREIGN_PRIVATE',response.text)
        response=await self.f.client.get(f'/api/v1/recovery/leads/{self.foreign.id}')
        self.assertEqual(response.status_code,404,response.text)
        response=await self.f.client.get(f'/api/v1/recovery/leads/{self.own.id}')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['lead']['currency'],None)
        self.assertFalse(response.json()['consent']['EMAIL']['permitted'])

    async def test_search_wildcards_are_literal_and_page_bounds_are_enforced(self):
        response=await self.f.client.get('/api/v1/recovery/queue',params={'q':'%'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['total'],0)
        for url in ['/api/v1/recovery/queue?page_size=51','/api/v1/recovery/queue?page=0']:
            response=await self.f.client.get(url)
            self.assertEqual(response.status_code,422,response.text)

    async def test_results_expose_denominators_and_unknown_evidence_without_inventing_roi(self):
        today=datetime.now(UTC).date().isoformat()
        response=await self.f.client.get('/api/v1/recovery/results',params={'start':today,'end':today})
        self.assertEqual(response.status_code,200,response.text)
        result=response.json()
        self.assertEqual(result['contacts'],1)
        self.assertEqual(result['contacts_with_confirmed_send'],0)
        self.assertIsNone(result['roi'])
        self.assertIsNone(result['independently_verified_attendance'])
        response=await self.f.client.get('/api/v1/recovery/results.csv',params={'start':today,'end':today})
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn('UNKNOWN',response.text)
        self.assertNotIn(self.own.phone,response.text)
        from app.models.audit_log import AuditLog
        audit=await self.f.db.scalar(select(AuditLog).where(AuditLog.organization_id == self.f.org_a,
            AuditLog.action == 'recovery.cohort_export'))
        self.assertIsNotNone(audit)

    async def test_agent_cannot_export_or_see_another_agents_contact(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        # Add B as an agent in A, then assign the contact to B.
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=self.f.b,role='agent'))
        self.own.broker_id=self.f.b;await self.f.db.commit()
        response=await self.f.client.get('/api/v1/recovery/queue')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['total'],0)
        today=datetime.now(UTC).date().isoformat()
        response=await self.f.client.get('/api/v1/recovery/results.csv',params={'start':today,'end':today})
        self.assertEqual(response.status_code,403,response.text)

    async def test_revoked_member_cannot_read_previously_visible_queue(self):
        await self.f.db.execute(delete(OrganizationMember).where(
            OrganizationMember.organization_id == self.f.org_a,OrganizationMember.broker_id == self.f.a))
        await self.f.db.commit()
        response=await self.f.client.get('/api/v1/recovery/queue')
        self.assertEqual(response.status_code,403,response.text)
