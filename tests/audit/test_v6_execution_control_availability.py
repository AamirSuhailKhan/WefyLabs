"""Actual PG/JWT legacy execution controls cannot mint review/cancellation truth."""
import unittest
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, event

from v6_fixtures import TenantFixture
from app.models.follow_up_models import FollowUpExecution
from app.models.lead import Lead
from app.models.organization import OrganizationMember


class ExecutionControlAvailabilityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        self.lead_a=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic execution control',phone='+12025550601')
        self.lead_b=Lead(id=uuid.uuid4(),organization_id=self.f.org_b,broker_id=self.f.b,
            name='FOREIGN_PRIVATE_CONTACT',phone='+12025550602')
        self.f.db.add_all([self.lead_a,self.lead_b]);await self.f.db.flush()
        self.execution_a=FollowUpExecution(organization_id=str(self.f.org_a),lead_id=str(self.lead_a.id),
            broker_id=str(self.f.a),scheduled_for_utc=datetime.now(UTC),recipient_identifier='synthetic',
            message_body='Synthetic unreviewed execution',status='PENDING_APPROVAL')
        self.execution_b=FollowUpExecution(organization_id=str(self.f.org_b),lead_id=str(self.lead_b.id),
            broker_id=str(self.f.b),scheduled_for_utc=datetime.now(UTC),recipient_identifier='FOREIGN_PRIVATE_RECIPIENT',
            message_body='FOREIGN_PRIVATE_BODY',status='PENDING_APPROVAL')
        self.f.db.add_all([self.execution_a,self.execution_b]);await self.f.db.commit()

    async def request(self,execution_id,operation,prefix='/api/v1/followups',headers=None):
        return await self.f.client.post(prefix+'/'+execution_id+'/'+operation,headers=headers or self.headers)

    async def test_foreign_approval_is_denied_without_status_mutation_or_content(self):
        for prefix in ['/api/v1/followups','/api/v1/v1/followups']:
            with self.subTest(prefix=prefix):
                response=await self.request(self.execution_b.id,'approve',prefix)
                self.assertEqual(response.status_code,404,response.text)
                self.assertEqual(response.headers.get('cache-control'),'no-store')
                self.assertNotIn('FOREIGN_PRIVATE',response.text)
        await self.f.db.refresh(self.execution_b);self.assertEqual(self.execution_b.status,'PENDING_APPROVAL')

    async def test_foreign_cancellation_is_denied_without_status_mutation(self):
        response=await self.request(self.execution_b.id,'cancel')
        self.assertEqual(response.status_code,404,response.text)
        await self.f.db.refresh(self.execution_b);self.assertEqual(self.execution_b.status,'PENDING_APPROVAL')

    async def test_owner_control_stays_unavailable_without_review_or_compensation(self):
        for prefix in ['/api/v1/followups','/api/v1/v1/followups']:
            for operation in ['approve','cancel']:
                with self.subTest(prefix=prefix,operation=operation):
                    response=await self.request(self.execution_a.id,operation,prefix)
                    self.assertEqual(response.status_code,503,response.text)
                    self.assertEqual(response.headers.get('cache-control'),'no-store')
                    self.assertEqual(response.json()['detail']['code'],'LEGACY_EXECUTION_CONTROL_UNAVAILABLE')
                    self.assertNotIn('Synthetic unreviewed execution',response.text)
        await self.f.db.refresh(self.execution_a);self.assertEqual(self.execution_a.status,'PENDING_APPROVAL')

    async def test_agent_cannot_control_another_contact_assignment(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        self.lead_a.broker_id=self.f.b;await self.f.db.commit()
        response=await self.request(self.execution_a.id,'approve')
        self.assertEqual(response.status_code,403,response.text)
        await self.f.db.refresh(self.execution_a);self.assertEqual(self.execution_a.status,'PENDING_APPROVAL')

    async def test_selected_nonmember_workspace_is_not_ignored(self):
        response=await self.request(self.execution_a.id,'cancel',headers={'X-WefyLabs-Organization-Id':str(self.f.org_b)})
        self.assertEqual(response.status_code,403,response.text)
        await self.f.db.refresh(self.execution_a);self.assertEqual(self.execution_a.status,'PENDING_APPROVAL')

    async def test_revoked_membership_cannot_control_execution(self):
        await self.f.db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id==self.f.org_a,
            OrganizationMember.broker_id==self.f.a));await self.f.db.commit()
        response=await self.request(self.execution_a.id,'approve')
        self.assertEqual(response.status_code,403,response.text)
        await self.f.db.refresh(self.execution_a);self.assertEqual(self.execution_a.status,'PENDING_APPROVAL')

    async def test_deleted_contact_is_unavailable(self):
        self.lead_a.deleted_at=datetime.now(UTC);await self.f.db.commit()
        response=await self.request(self.execution_a.id,'cancel')
        self.assertEqual(response.status_code,404,response.text)
        await self.f.db.refresh(self.execution_a);self.assertEqual(self.execution_a.status,'PENDING_APPROVAL')


    async def test_foreign_contact_association_is_not_adopted(self):
        self.execution_a.lead_id=str(self.lead_b.id);await self.f.db.commit()
        response=await self.request(self.execution_a.id,'approve')
        self.assertEqual(response.status_code,404,response.text)
        await self.f.db.refresh(self.execution_a);self.assertEqual(self.execution_a.status,'PENDING_APPROVAL')

    async def test_unavailable_control_has_no_dml_and_preserves_existing_outcome(self):
        self.execution_a.status='SENT';self.execution_a.executed_at=datetime.now(UTC)
        self.execution_a.grounded_facts=[{'synthetic_recorded_fact':True}];await self.f.db.commit()
        await self.f.db.refresh(self.execution_a)
        original=(self.execution_a.status,self.execution_a.executed_at,self.execution_a.updated_at,
            list(self.execution_a.grounded_facts))
        statements=[]
        def before(connection,cursor,statement,*args):statements.append(statement.strip().split()[0].upper())
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            response=await self.request(self.execution_a.id,'cancel')
            self.assertEqual(response.status_code,503,response.text)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        await self.f.db.refresh(self.execution_a)
        self.assertEqual((self.execution_a.status,self.execution_a.executed_at,self.execution_a.updated_at,
            list(self.execution_a.grounded_facts)),original)
        self.assertFalse(set(statements)&{'INSERT','UPDATE','DELETE'})

    async def test_invalid_jwt_denial_is_not_cached(self):
        response=await self.f.client.post('/api/v1/followups/'+self.execution_a.id+'/approve',
            headers={**self.headers,'Authorization':'Bearer synthetic-invalid-token'})
        self.assertEqual(response.status_code,401,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')

    async def test_legacy_controls_are_not_published_as_available_schema_operations(self):
        from app.main import app
        schema=app.openapi()
        for prefix in ['/api/v1/followups','/api/v1/v1/followups']:
            for operation in ['approve','cancel']:
                with self.subTest(prefix=prefix,operation=operation):
                    self.assertNotIn(prefix+'/{execution_id}/'+operation,schema['paths'])
