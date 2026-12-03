"""Actual PostgreSQL Copilot task creation/current contact scope; controlled evaluator."""
import unittest
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from sqlalchemy import delete, event, func, select

from v6_fixtures import TenantFixture
from app.dependencies import TenantContext, current_tenant_ctx
from app.models.broker import Broker
from app.models.communication_models import ChannelMessage, OutboundQueue
from app.models.crm_models import Activity, Task
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember


class CopilotFollowupTaskAuthorityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        token=current_tenant_ctx.set(TenantContext(organization_id=str(self.f.org_a),broker_id=self.f.a,role='owner'))
        self.addCleanup(current_tenant_ctx.reset,token)
        self.actor=await self.f.db.get(Broker,self.f.a)
        self.lead=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic recorded task contact',phone='+12025550981',pipeline_stage='new')
        self.foreign=Lead(id=uuid.uuid4(),organization_id=self.f.org_b,broker_id=self.f.a,
            name='FOREIGN_PRIVATE_COPILOT_CONTACT',phone='+12025550982',pipeline_stage='new')
        self.f.db.add_all([self.lead,self.foreign]);await self.f.db.commit()

    async def call(self,operation,lead=None,**values):
        from app.modules.copilot.tools.tool_registry import _handle_create_followup,_handle_get_lead_followup_status
        handler=_handle_create_followup if operation=='create' else _handle_get_lead_followup_status
        args={'lead_id':str(lead or self.lead.id),'title':'Synthetic internal follow-up',**values}
        return await handler(self.f.db,self.actor,args)

    def evaluator(self):
        controller=patch('app.modules.copilot.tools.tool_registry.FollowUpOrchestratorService')
        service=controller.start();self.addCleanup(controller.stop)
        service.return_value.evaluate_lead_followup=AsyncMock(return_value=SimpleNamespace(
            is_eligible=True,is_suppressed=False,next_best_action=SimpleNamespace(model_dump=lambda:{'synthetic':True})))
        return service

    async def no_tasks_or_outreach(self):
        count=await self.f.db.scalar(select(func.count()).select_from(Task).where(Task.broker_id==self.f.a))
        with self.subTest('no actor task'):self.assertEqual(count,0)
        for model in [ChannelMessage,OutboundQueue]:
            count=await self.f.db.scalar(select(func.count()).select_from(model).where(model.organization_id==str(self.f.org_a)))
            with self.subTest(model=model.__name__):self.assertEqual(count,0)

    async def test_foreign_status_does_not_read_actor_assigned_other_workspace_contact(self):
        service=self.evaluator();result=None
        with self.subTest('contact denial'):
            with self.assertRaises(HTTPException) as error:result=await self.call('status',self.foreign.id)
            self.assertEqual(error.exception.status_code,404)
        with self.subTest('private name'):self.assertNotIn('FOREIGN_PRIVATE',str(result))
        with self.subTest('no evaluator'):service.assert_not_called()
        await self.no_tasks_or_outreach()

    async def test_owner_status_is_unavailable_without_evaluating_automation(self):
        service=self.evaluator()
        with self.subTest('unavailable'):
            with self.assertRaises(HTTPException) as error:await self.call('status')
            self.assertEqual(error.exception.status_code,503)
            self.assertEqual(error.exception.detail['code'],'LEGACY_AUTOMATION_UNAVAILABLE')
        with self.subTest('no evaluator'):service.assert_not_called()
        await self.no_tasks_or_outreach()

    async def test_unassigned_agent_cannot_evaluate_or_create_task(self):
        service=self.evaluator()
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        self.lead.broker_id=self.f.b;await self.f.db.commit()
        for operation in ['status','create']:
            with self.subTest(operation=operation):
                with self.assertRaises(HTTPException) as error:await self.call(operation)
                self.assertEqual(error.exception.status_code,403)
        with self.subTest('no evaluator'):service.assert_not_called()
        await self.no_tasks_or_outreach()

    async def test_actor_assigned_foreign_contact_cannot_create_phantom_workspace_task(self):
        with self.subTest('foreign contact denial'):
            with self.assertRaises(HTTPException) as error:await self.call('create',self.foreign.id)
            self.assertEqual(error.exception.status_code,404)
        await self.no_tasks_or_outreach()

    async def test_recorded_task_and_history_use_selected_workspace_and_current_actor(self):
        result=await self.call('create',description='Synthetic internal note',priority='high')
        task=await self.f.db.get(Task,result['task_id'])
        with self.subTest('workspace'):self.assertEqual(task.organization_id,str(self.f.org_a))
        with self.subTest('actor'):self.assertEqual((task.broker_id,task.assigned_broker_id),(self.f.a,self.f.a))
        with self.subTest('recorded state'):self.assertEqual((task.lead_id,task.status,task.priority),(self.lead.id,'pending','high'))
        activity=await self.f.db.scalar(select(Activity).where(Activity.lead_id==self.lead.id,Activity.activity_type=='followup_task_recorded'))
        with self.subTest('history'):self.assertIsNotNone(activity)
        if activity is not None:
            self.assertEqual((activity.organization_id,activity.actor_id),(str(self.f.org_a),self.f.a))
            self.assertEqual(activity.activity_data['actor_type'],'AI_AGENT')
            self.assertEqual(activity.activity_data['task_id'],task.id)
        with self.subTest('contact not requested'):self.assertEqual(result.get('outreach_status'),'NOT_REQUESTED')
        for model in [ChannelMessage,OutboundQueue]:
            self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(model).where(model.organization_id==str(self.f.org_a))),0)

    async def test_owner_can_record_task_for_contact_assigned_to_another_current_member(self):
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=self.f.b,role='agent'))
        self.lead.broker_id=self.f.b;await self.f.db.commit()
        result=await self.call('create')
        self.assertIn('task_id',result,result)
        task=await self.f.db.get(Task,result['task_id'])
        self.assertEqual((task.organization_id,task.lead_id,task.assigned_broker_id),(str(self.f.org_a),self.lead.id,self.f.a))

    async def test_revoked_membership_denies_status_and_creation(self):
        self.evaluator()
        await self.f.db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id==self.f.org_a,
            OrganizationMember.broker_id==self.f.a));await self.f.db.commit()
        for operation in ['status','create']:
            with self.subTest(operation=operation):
                with self.assertRaises(HTTPException) as error:await self.call(operation)
                self.assertEqual(error.exception.status_code,403)
        await self.no_tasks_or_outreach()

    async def test_deleted_contact_cannot_be_evaluated_or_receive_task(self):
        self.evaluator();self.lead.deleted_at=datetime.now(UTC);await self.f.db.commit()
        for operation in ['status','create']:
            with self.subTest(operation=operation):
                with self.assertRaises(HTTPException) as error:await self.call(operation)
                self.assertEqual(error.exception.status_code,404)
        await self.no_tasks_or_outreach()

    async def test_valid_other_workspace_selection_does_not_adopt_default_contact(self):
        self.evaluator();self.f.db.add(OrganizationMember(organization_id=self.f.org_b,broker_id=self.f.a,role='owner'))
        await self.f.db.commit()
        token=current_tenant_ctx.set(TenantContext(organization_id=str(self.f.org_b),broker_id=self.f.a,role='owner'))
        try:
            for operation in ['status','create']:
                with self.subTest(operation=operation):
                    with self.assertRaises(HTTPException) as error:await self.call(operation)
                    self.assertEqual(error.exception.status_code,404)
        finally:current_tenant_ctx.reset(token)
        await self.no_tasks_or_outreach()

    async def test_explicit_zero_delay_records_today_without_defaulting_to_tomorrow(self):
        before=datetime.now(UTC);result=await self.call('create',days_delay=0);after=datetime.now(UTC)
        task=await self.f.db.get(Task,result['task_id'])
        self.assertLessEqual(before,task.due_at);self.assertLessEqual(task.due_at,after)

    async def test_input_limits_reject_before_task_or_history_writes(self):
        for values in [{'days_delay':-1},{'days_delay':366},{'days_delay':True},{'days_delay':'1'},
            {'title':' '},{'title':'x'*256},{'priority':'unverified'},{'description':'x'*2001}]:
            with self.subTest(fields=list(values)):
                with self.assertRaises(HTTPException) as error:await self.call('create',**values)
                self.assertEqual(error.exception.status_code,422)
        await self.no_tasks_or_outreach()
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Activity).where(
            Activity.lead_id==self.lead.id,Activity.activity_type=='followup_task_recorded')),0)

    async def test_history_insert_failure_rolls_back_already_inserted_task(self):
        inserted=[]
        lead_id=self.lead.id
        def after(connection,cursor,statement,*args):
            text=statement.lstrip().upper()
            if text.startswith('INSERT INTO TASKS '):inserted.append('task')
            if text.startswith('INSERT INTO ACTIVITIES '):
                inserted.append('history');raise RuntimeError('Synthetic history insert failure')
        event.listen(self.f.engine.sync_engine,'after_cursor_execute',after)
        try:
            with self.assertRaisesRegex(RuntimeError,'Synthetic history insert failure'):await self.call('create')
        finally:event.remove(self.f.engine.sync_engine,'after_cursor_execute',after)
        self.assertEqual(inserted,['task','history'])
        await self.no_tasks_or_outreach()
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Activity).where(
            Activity.lead_id==lead_id,Activity.activity_type=='followup_task_recorded')),0)

    async def test_task_insert_failure_leaves_no_orphan_history(self):
        inserted=[]
        lead_id=self.lead.id
        def after(connection,cursor,statement,*args):
            if statement.lstrip().upper().startswith('INSERT INTO TASKS '):
                inserted.append(True);raise RuntimeError('Synthetic task insert failure')
        event.listen(self.f.engine.sync_engine,'after_cursor_execute',after)
        try:
            with self.assertRaisesRegex(RuntimeError,'Synthetic task insert failure'):await self.call('create')
        finally:event.remove(self.f.engine.sync_engine,'after_cursor_execute',after)
        self.assertEqual(inserted,[True]);await self.no_tasks_or_outreach()
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Activity).where(
            Activity.lead_id==lead_id,Activity.activity_type=='followup_task_recorded')),0)

    async def test_deleted_workspace_denies_both_tools(self):
        self.evaluator();org=await self.f.db.get(Organization,self.f.org_a);org.deleted_at=datetime.now(UTC)
        await self.f.db.commit()
        for operation in ['status','create']:
            with self.subTest(operation=operation):
                with self.assertRaises(HTTPException) as error:await self.call(operation)
                self.assertEqual(error.exception.status_code,403)
        await self.no_tasks_or_outreach()

    async def test_read_only_membership_cannot_evaluate_or_create(self):
        self.evaluator();member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='viewer'
        await self.f.db.commit()
        for operation in ['status','create']:
            with self.subTest(operation=operation):
                with self.assertRaises(HTTPException) as error:await self.call(operation)
                self.assertEqual(error.exception.status_code,403)
        await self.no_tasks_or_outreach()

    async def test_missing_service_principals_and_tool_actor_fail_before_sql(self):
        from app.modules.follow_up.manual_task_service import record_manual_followup
        from app.modules.copilot.tools.tool_registry import _handle_create_followup,_handle_get_lead_followup_status
        statements=[];lead_id=str(self.lead.id)
        def before(*args):statements.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            for org,actor in [(None,self.f.a),(self.f.org_a,None)]:
                with self.subTest(actor_missing=actor is None):
                    with self.assertRaises(HTTPException) as error:
                        await record_manual_followup(self.f.db,org,actor,{'lead_id':lead_id,'title':'Synthetic'})
                    self.assertEqual(error.exception.status_code,403)
            for handler in [_handle_create_followup,_handle_get_lead_followup_status]:
                with self.subTest(handler=handler.__name__):
                    with self.assertRaises(HTTPException) as error:
                        await handler(self.f.db,SimpleNamespace(id=None),{'lead_id':lead_id,'title':'Synthetic'})
                    self.assertEqual(error.exception.status_code,403)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual(statements,[])

    async def test_direct_service_canonicalizes_workspace_and_preserves_recorded_profile(self):
        from app.modules.follow_up.manual_task_service import record_manual_followup
        before=(self.lead.name,self.lead.pipeline_stage,self.lead.broker_id)
        result=await record_manual_followup(self.f.db,str(self.f.org_a).upper(),self.f.a,
            {'lead_id':str(self.lead.id),'title':'  Recorded task  '})
        task=await self.f.db.get(Task,result['task_id'])
        self.assertEqual((task.organization_id,task.title),(str(self.f.org_a),'Recorded task'))
        await self.f.db.refresh(self.lead)
        self.assertEqual((self.lead.name,self.lead.pipeline_stage,self.lead.broker_id),before)
