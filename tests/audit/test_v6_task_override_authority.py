"""Actual PG/JWT human task overrides, current authority and atomic history."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, event, func, select
from fastapi import HTTPException
from unittest.mock import patch

from v6_fixtures import TenantFixture
from app.models.crm_models import Activity, Task
from app.models.lead import Lead
from app.models.broker import Broker
from app.models.organization import Organization, OrganizationMember
from app.modules.follow_up.service import FollowUpOrchestratorService


class TaskOverrideAuthorityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        self.old_due=datetime.now(UTC)+timedelta(hours=1)
        self.new_due=self.old_due+timedelta(days=1)
        self.lead_a=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic override contact',phone='+12025550501')
        self.lead_b=Lead(id=uuid.uuid4(),organization_id=self.f.org_b,broker_id=self.f.b,
            name='FOREIGN_PRIVATE_CONTACT',phone='+12025550502')
        self.f.db.add_all([self.lead_a,self.lead_b]);await self.f.db.flush()
        self.task_a=Task(organization_id=str(self.f.org_a),broker_id=self.f.a,lead_id=self.lead_a.id,
            title='Synthetic task override',due_at=self.old_due)
        self.task_b=Task(organization_id=str(self.f.org_b),broker_id=self.f.b,lead_id=self.lead_b.id,
            title='FOREIGN_PRIVATE_TASK',due_at=self.old_due)
        self.f.db.add_all([self.task_a,self.task_b]);await self.f.db.commit()

    async def request(self,task_id,operation='snooze',prefix='/api/v1/followups',headers=None):
        field='snooze_until' if operation=='snooze' else 'new_due_at'
        return await self.f.client.post(prefix+'/tasks/'+task_id+'/'+operation,
            headers=headers or self.headers,json={field:self.new_due.isoformat(),'reason':'Synthetic human override'})

    async def test_foreign_tasks_deny_both_overrides_and_mounts_without_writes(self):
        for prefix in ['/api/v1/followups','/api/v1/v1/followups']:
            for operation in ['snooze','reschedule']:
                with self.subTest(prefix=prefix,operation=operation):
                    response=await self.request(self.task_b.id,operation,prefix)
                    self.assertEqual(response.status_code,404,response.text)
                    self.assertEqual(response.headers.get('cache-control'),'no-store')
                    self.assertNotIn('FOREIGN_PRIVATE',response.text)
        await self.f.db.refresh(self.task_b)
        self.assertEqual(self.task_b.due_at,self.old_due)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Activity).where(
            Activity.organization_id==str(self.f.org_b))),0)

    async def test_selected_nonmember_workspace_cannot_be_ignored(self):
        response=await self.request(self.task_a.id,headers={'X-WefyLabs-Organization-Id':str(self.f.org_b)})
        self.assertEqual(response.status_code,403,response.text)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.old_due)

    async def test_agent_cannot_override_task_assigned_to_another_actor(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        self.task_a.assigned_broker_id=self.f.b;await self.f.db.commit()
        response=await self.request(self.task_a.id)
        self.assertEqual(response.status_code,403,response.text)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.old_due)

    async def test_deleted_linked_contact_cannot_be_overridden(self):
        self.lead_a.deleted_at=datetime.now(UTC);await self.f.db.commit()
        response=await self.request(self.task_a.id)
        self.assertEqual(response.status_code,404,response.text)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.old_due)

    async def test_revoked_membership_cannot_change_task(self):
        await self.f.db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id==self.f.org_a,
            OrganizationMember.broker_id==self.f.a));await self.f.db.commit()
        response=await self.request(self.task_a.id)
        self.assertEqual(response.status_code,403,response.text)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.old_due)

    async def test_current_owner_can_override_and_records_original_due_time(self):
        response=await self.request(self.task_a.id,'reschedule')
        self.assertEqual(response.status_code,200,response.text)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.new_due)
        history=(await self.f.db.scalars(select(Activity).where(Activity.organization_id==str(self.f.org_a),
            Activity.activity_type=='task_snoozed'))).all()
        self.assertEqual(len(history),1)
        self.assertEqual(history[0].actor_id,self.f.a)
        self.assertEqual(datetime.fromisoformat(history[0].activity_data['previous_due_at']),self.old_due)

    async def test_current_assigned_agent_can_override(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        self.task_a.assigned_broker_id=self.f.a;await self.f.db.commit()
        response=await self.request(self.task_a.id)
        self.assertEqual(response.status_code,200,response.text)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.new_due)


    async def test_direct_missing_principals_deny_before_sql(self):
        statements=[]
        def before(*args):statements.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            service=FollowUpOrchestratorService(self.f.db)
            for method in [service.snooze_task,service.reschedule_task]:
                for actor,org in [(self.f.a,None),(None,self.f.org_a)]:
                    with self.subTest(method=method.__name__,actor_missing=actor is None):
                        with self.assertRaises(HTTPException) as error:
                            await method(actor,self.task_a.id,self.new_due,organization_id=org)
                        self.assertEqual(error.exception.status_code,403)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual(statements,[])

    async def test_controlled_history_failure_rolls_back_task_change(self):
        def fail_history(session,*args):
            if any(isinstance(row,Activity) and row.activity_type=='task_snoozed' for row in session.new):
                raise ValueError('Synthetic history persistence fault')
        event.listen(self.f.db.sync_session,'before_flush',fail_history)
        try:
            with self.assertRaisesRegex(ValueError,'Synthetic history persistence fault'):
                await FollowUpOrchestratorService(self.f.db).snooze_task(self.f.a,self.task_a.id,self.new_due,
                    organization_id=self.f.org_a)
        finally:event.remove(self.f.db.sync_session,'before_flush',fail_history)
        await self.f.db.refresh(self.task_a)
        self.assertEqual(self.task_a.due_at,self.old_due)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Activity).where(
            Activity.organization_id==str(self.f.org_a))),0)

    async def test_standalone_task_override_has_atomic_workspace_history(self):
        self.task_a.lead_id=None;await self.f.db.commit()
        response=await self.request(self.task_a.id)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        history=await self.f.db.scalar(select(Activity).where(Activity.organization_id==str(self.f.org_a),
            Activity.activity_type=='task_snoozed'))
        self.assertIsNotNone(history);self.assertIsNone(history.lead_id)
        self.assertEqual(history.activity_data['task_id'],self.task_a.id)

    async def test_direct_service_rechecks_current_role_suspension_and_workspace(self):
        service=FollowUpOrchestratorService(self.f.db)
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        actor=await self.f.db.get(Broker,self.f.a);original_status=actor.onboarding_status
        organization=await self.f.db.get(Organization,self.f.org_a)
        for state in ['role','suspended','deleted_workspace']:
            member.role='agent' if state=='role' else 'owner'
            self.task_a.assigned_broker_id=self.f.b if state=='role' else self.f.a
            actor.onboarding_status='SUSPENDED' if state=='suspended' else original_status
            organization.deleted_at=datetime.now(UTC) if state=='deleted_workspace' else None
            await self.f.db.commit()
            with self.subTest(state=state):
                with self.assertRaises(HTTPException) as error:
                    await service.reschedule_task(self.f.a,self.task_a.id,self.new_due,organization_id=self.f.org_a)
                self.assertEqual(error.exception.status_code,403)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.old_due)

    async def test_agent_cannot_override_another_contact_assignment(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        self.lead_a.broker_id=self.f.b;await self.f.db.commit()
        response=await self.request(self.task_a.id)
        self.assertEqual(response.status_code,403,response.text)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.old_due)

    async def test_task_cannot_adopt_a_foreign_linked_contact(self):
        self.task_a.lead_id=self.lead_b.id;await self.f.db.commit()
        response=await self.request(self.task_a.id)
        self.assertEqual(response.status_code,404,response.text)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.old_due)

    async def test_current_manager_can_override_another_current_member_task(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='manager'
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=self.f.b,role='agent'))
        self.task_a.broker_id=self.f.b;self.task_a.assigned_broker_id=self.f.b;self.lead_a.broker_id=self.f.b
        await self.f.db.commit()
        response=await self.request(self.task_a.id)
        self.assertEqual(response.status_code,200,response.text)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.new_due)

    async def test_controlled_association_change_denies_without_override_or_history(self):
        from app.infrastructure.security.lead_read_access import require_lead
        async def changed(*args,**kwargs):
            lead=await require_lead(*args,**kwargs)
            self.task_a.lead_id=None;await self.f.db.flush()
            return lead
        with patch('app.modules.follow_up.service.require_lead',side_effect=changed):
            with self.assertRaises(HTTPException) as error:
                await FollowUpOrchestratorService(self.f.db).snooze_task(self.f.a,self.task_a.id,self.new_due,
                    organization_id=self.f.org_a)
        self.assertEqual(error.exception.status_code,409)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.old_due)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Activity).where(
            Activity.organization_id==str(self.f.org_a))),0)

    async def test_actor_owned_null_workspace_task_is_not_adopted(self):
        self.task_a.organization_id=None;await self.f.db.commit()
        response=await self.request(self.task_a.id)
        self.assertEqual(response.status_code,404,response.text)
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.old_due)

    async def test_invalid_jwt_does_not_mutate_and_denial_is_not_cached(self):
        response=await self.f.client.post('/api/v1/followups/tasks/'+self.task_a.id+'/snooze',
            headers={**self.headers,'Authorization':'Bearer synthetic-invalid-token'},
            json={'snooze_until':self.new_due.isoformat()})
        self.assertEqual(response.status_code,401,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        await self.f.db.refresh(self.task_a);self.assertEqual(self.task_a.due_at,self.old_due)
