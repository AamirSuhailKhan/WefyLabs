"""Real JWT/HTTP/PostgreSQL recovery projections; no auth or database mocks."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from v6_fixtures import POSTGRES,TenantFixture
from app.models.lead import Lead
from app.models.organization import OrganizationMember


class RecoveryReadTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.own=Lead(id=uuid.uuid4(),broker_id=self.f.a,organization_id=self.f.org_a,
            name='Synthetic review contact',phone='+19995550391',source='v6',status='active')
        self.foreign=Lead(id=uuid.uuid4(),broker_id=self.f.b,organization_id=self.f.org_b,
            name='FOREIGN_PRIVATE_CONTACT',phone='+19995550392',source='v6',status='active')
        self.f.db.add_all([self.own,self.foreign]);await self.f.db.commit()
        if POSTGRES:
            from app.models.billing_models import EntitlementGrant
            self.f.db.add(EntitlementGrant(organization_id=self.f.org_a,entitlement_key='exports',limit_value=2,
                valid_from=datetime.now(UTC)-timedelta(minutes=1),valid_to=datetime.now(UTC)+timedelta(hours=1),
                source='SYNTHETIC_READ_MODEL_TEST'))
            await self.f.db.commit()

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

    async def test_maximum_valid_cohort_date_includes_its_last_microsecond(self):
        self.own.created_at=datetime.max.replace(tzinfo=UTC)
        await self.f.db.commit()
        response=await self.f.client.get('/api/v1/recovery/results',
            params={'start':'9999-12-31','end':'9999-12-31'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['contacts'],1)
        self.assertEqual(response.json()['cohort_end'],'9999-12-31')
        self.assertIsNone(response.json()['roi'])
        self.assertNotIn('FOREIGN_PRIVATE',response.text)

    async def test_cohort_rejects_reversed_and_excessive_ranges(self):
        for start,end in [('2026-12-07','2026-12-06'),('2025-01-01','2026-01-03')]:
            with self.subTest(start=start,end=end):
                response=await self.f.client.get('/api/v1/recovery/results',params={'start':start,'end':end})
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
        response=await self.f.client.get('/api/v1/recovery/results.csv',params={'start':today,'end':today},
            headers={'Idempotency-Key':str(uuid.uuid4())})
        if not POSTGRES:
            self.assertEqual(response.status_code,503,response.text)
            return  # Unsupported durable budget backend must fail closed.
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

    async def test_current_policy_proposal_is_visible_and_old_policy_is_not_counted_as_reviewable(self):
        from app.modules.sales_action.approval_store import ApprovalStore
        from app.modules.sales_action.dto import SalesActionDecisionDTO
        from app.modules.sales_action.taxonomies import SalesActionType,CommunicationChannel
        from app.modules.autonomous_loop.phase2c_durable_models import PilotApprovalItem
        store=ApprovalStore(self.f.db)
        def decision():
            return SalesActionDecisionDTO(action_id=str(uuid.uuid4()),lead_id=str(self.own.id),
                organization_id=str(self.f.org_a),action_type=SalesActionType.ASK_QUALIFICATION,status='HUMAN_REVIEW',
                recommended_channel=CommunicationChannel.EMAIL,reason='Synthetic recorded proposal',
                draft_message_body='Synthetic current-policy draft')
        old=await store.propose(decision(),self.f.a)
        old_item=await self.f.db.scalar(select(PilotApprovalItem).where(PilotApprovalItem.approval_id == old.action_id))
        old_item.policy_version='v6-supervised-1';await self.f.db.commit()
        current=await store.propose(decision(),self.f.a);await self.f.db.commit()
        response=await self.f.client.get(f'/api/v1/recovery/leads/{self.own.id}')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual([row['id'] for row in response.json()['proposals']],[current.action_id])
        queue=await self.f.client.get('/api/v1/recovery/queue')
        self.assertEqual(queue.status_code,200,queue.text)
        self.assertEqual(queue.json()['items'][0]['pending_reviews'],1)
