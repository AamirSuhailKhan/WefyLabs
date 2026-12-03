"""Legacy operator controls cannot impersonate customer STOP or bypass request scope."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException
from sqlalchemy import delete, event, func, select

from v6_fixtures import TenantFixture, approve_decision
from app.dependencies import TenantContext, current_tenant_ctx
from app.main import app
from app.models.broker import Broker
from app.models.communication_models import ChannelMessage, OutboundQueue
from app.models.follow_up_models import CommunicationConsent, FollowUpEnrollment, FollowUpExecution, FollowUpSequence
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember
from app.modules.sales_action.dto import SalesActionDecisionDTO
from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard
from app.modules.sales_action.taxonomies import CommunicationChannel, SalesActionStatus, SalesActionType


class LegacyContactControlAuthorityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture()
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        original=self.f.client
        self.f.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app,raise_app_exceptions=False),
            base_url=original.base_url,headers=original.headers)
        await original.aclose()
        context=current_tenant_ctx.set(None);self.addCleanup(current_tenant_ctx.reset,context)
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        self.lead=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic legacy contact control',phone='+12025550971',pipeline_stage='new')
        self.foreign=Lead(id=uuid.uuid4(),organization_id=self.f.org_b,broker_id=self.f.b,
            name='FOREIGN_PRIVATE_CONTROL_CONTACT',phone='+12025550972',pipeline_stage='new')
        sequence=FollowUpSequence(organization_id=str(self.f.org_a),name='Synthetic control sequence',target_lifecycle_state='NEW')
        self.f.db.add_all([self.lead,self.foreign,sequence]);await self.f.db.flush()
        self.enrollment=FollowUpEnrollment(organization_id=str(self.f.org_a),lead_id=str(self.lead.id),
            sequence_id=sequence.id,status='ACTIVE')
        self.f.db.add(self.enrollment);await self.f.db.flush()
        self.execution=FollowUpExecution(organization_id=str(self.f.org_a),lead_id=str(self.lead.id),
            broker_id=str(self.f.a),enrollment_id=self.enrollment.id,status='SCHEDULED',channel='WEB',
            scheduled_for_utc=datetime.now(UTC)-timedelta(minutes=1),recipient_identifier=str(self.lead.id),
            message_body='Please confirm your recorded requirements.')
        self.f.db.add(self.execution);await self.f.db.commit()
        timing=patch.object(QuietHoursGuard,'evaluate_timing',
            return_value=(True,datetime.now(UTC),'UTC',None))
        timing.start();self.addCleanup(timing.stop)

    async def request(self,operation,identifier=None,prefix='/api/v1/followups',headers=None):
        current_tenant_ctx.set(None)
        identifier=identifier or (self.execution.id if operation=='dispatch' else str(self.lead.id))
        return await self.f.client.post(prefix+'/'+identifier+'/'+operation,headers=headers or self.headers)

    async def assert_unchanged(self):
        await self.f.db.refresh(self.lead);await self.f.db.refresh(self.enrollment);await self.f.db.refresh(self.execution)
        for actual,expected in [(self.lead.pipeline_stage,'new'),(self.enrollment.status,'ACTIVE'),(self.execution.status,'SCHEDULED')]:
            with self.subTest(actual=actual,expected=expected):self.assertEqual(actual,expected)
        for model in [CommunicationConsent,ChannelMessage,OutboundQueue]:
            count=await self.f.db.scalar(select(func.count()).select_from(model).where(model.organization_id==str(self.f.org_a)))
            with self.subTest(model=model.__name__):self.assertEqual(count,0)

    async def test_selected_nonmember_stop_cannot_record_customer_withdrawal(self):
        response=await self.request('stop',headers={'X-WefyLabs-Organization-Id':str(self.f.org_b)})
        with self.subTest('HTTP denial'):self.assertEqual(response.status_code,403,response.text)
        await self.assert_unchanged()

    async def test_unassigned_agent_cannot_record_stop(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        self.lead.broker_id=self.f.b;await self.f.db.commit()
        response=await self.request('stop')
        with self.subTest('HTTP denial'):self.assertEqual(response.status_code,403,response.text)
        await self.assert_unchanged()

    async def test_owner_legacy_stop_is_unavailable_without_dml_or_false_receipt(self):
        statements=[]
        def before(connection,cursor,statement,*args):statements.append(statement.strip().split()[0].upper())
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            for prefix in ['/api/v1/followups','/api/v1/v1/followups']:
                response=await self.request('stop',prefix=prefix)
                with self.subTest(prefix=prefix):
                    self.assertEqual(response.status_code,503,response.text)
                    self.assertEqual(response.json()['detail']['code'],'LEGACY_STOP_UNAVAILABLE')
                    self.assertEqual(response.json()['detail']['withdrawal_status'],'NOT_RECORDED_BY_THIS_ENDPOINT')
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        with self.subTest('no DML'):self.assertFalse(set(statements)&{'INSERT','UPDATE','DELETE'})
        await self.assert_unchanged()

    async def test_copilot_unassigned_agent_cannot_record_customer_stop(self):
        from app.modules.copilot.tools.tool_registry import _handle_stop_followup
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        self.lead.broker_id=self.f.b;await self.f.db.commit()
        actor=await self.f.db.get(Broker,self.f.a)
        token=current_tenant_ctx.set(TenantContext(organization_id=str(self.f.org_a),broker_id=self.f.a,role='agent'))
        try:
            with self.subTest('direct current-principal denial'):
                with self.assertRaises(HTTPException) as error:
                    await _handle_stop_followup(self.f.db,actor,{'lead_id':str(self.lead.id)})
                self.assertEqual(error.exception.status_code,403)
        finally:current_tenant_ctx.reset(token)
        await self.assert_unchanged()

    async def test_selected_nonmember_cannot_queue_exact_review_in_default_workspace(self):
        decision=SalesActionDecisionDTO(action_id=str(uuid.uuid4()),lead_id=str(self.lead.id),organization_id=str(self.f.org_a),
            action_type=SalesActionType.ASK_QUALIFICATION,status=SalesActionStatus.HUMAN_REVIEW,
            recommended_channel=CommunicationChannel.IN_APP,reason='Synthetic persisted human review',
            draft_message_body=self.execution.message_body)
        review=await approve_decision(self.f.db,decision,self.f.a)
        self.execution.grounded_facts=[{'approved_decision':review.model_dump(mode='json')}]
        await self.f.db.commit()
        response=await self.request('dispatch',headers={'X-WefyLabs-Organization-Id':str(self.f.org_b)})
        with self.subTest('HTTP denial'):self.assertEqual(response.status_code,403,response.text)
        await self.assert_unchanged()

    async def test_dispatch_rejects_unassigned_requester_before_dispatch_service(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        self.lead.broker_id=self.f.b;await self.f.db.commit()
        with patch('app.modules.follow_up.router.FollowUpOrchestratorService') as service:
            service.return_value.dispatch_execution=AsyncMock(return_value={'status':'synthetic-dispatch-spy'})
            response=await self.request('dispatch')
        with self.subTest('HTTP denial'):self.assertEqual(response.status_code,403,response.text)
        with self.subTest('no downstream call'):service.assert_not_called()
        await self.assert_unchanged()

    async def test_owner_legacy_dispatch_stays_unavailable_before_service(self):
        with patch('app.modules.follow_up.router.FollowUpOrchestratorService') as service:
            service.return_value.dispatch_execution=AsyncMock(return_value={'status':'synthetic-dispatch-spy'})
            for prefix in ['/api/v1/followups','/api/v1/v1/followups']:
                response=await self.request('dispatch',prefix=prefix)
                with self.subTest(prefix=prefix):
                    self.assertEqual(response.status_code,503,response.text)
                    self.assertEqual(response.json()['detail']['code'],'LEGACY_EXECUTION_CONTROL_UNAVAILABLE')
                    self.assertEqual(response.json()['detail']['dispatch_status'],'NOT_REQUESTED')
        with self.subTest('no service'):service.assert_not_called()
        await self.assert_unchanged()

    async def test_foreign_stop_and_foreign_execution_graph_are_denied(self):
        self.execution.lead_id=str(self.foreign.id);await self.f.db.commit()
        for prefix in ['/api/v1/followups','/api/v1/v1/followups']:
            for operation,identifier in [('stop',str(self.foreign.id)),('dispatch',self.execution.id)]:
                response=await self.request(operation,identifier,prefix)
                with self.subTest(prefix=prefix,operation=operation):
                    self.assertEqual(response.status_code,404,response.text)
                    self.assertEqual(response.headers.get('cache-control'),'no-store')
                    self.assertNotIn('FOREIGN_PRIVATE',response.text)
        await self.f.db.refresh(self.foreign);self.assertEqual(self.foreign.pipeline_stage,'new')
        await self.assert_unchanged()

    async def test_unavailable_stop_and_dispatch_are_hidden_from_schema(self):
        schema=app.openapi()
        for prefix in ['/api/v1/followups','/api/v1/v1/followups']:
            for path in ['/{lead_id}/stop','/{execution_id}/dispatch']:
                with self.subTest(prefix=prefix,path=path):self.assertNotIn(prefix+path,schema['paths'])

    async def test_invalid_authentication_denials_are_not_cached(self):
        for operation in ['stop','dispatch']:
            response=await self.request(operation,headers={**self.headers,'Authorization':'Bearer synthetic-invalid'})
            with self.subTest(operation=operation):
                self.assertEqual(response.status_code,401,response.text)
                self.assertEqual(response.headers.get('cache-control'),'no-store')

    async def assert_control_status(self,status):
        for operation in ['stop','dispatch']:
            response=await self.request(operation)
            with self.subTest(operation=operation):
                self.assertEqual(response.status_code,status,response.text)
                self.assertEqual(response.headers.get('cache-control'),'no-store')
        await self.assert_unchanged()

    async def test_revoked_membership_cannot_control_contact(self):
        await self.f.db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id==self.f.org_a,
            OrganizationMember.broker_id==self.f.a));await self.f.db.commit()
        await self.assert_control_status(403)

    async def test_deleted_workspace_cannot_control_contact(self):
        org=await self.f.db.get(Organization,self.f.org_a);org.deleted_at=datetime.now(UTC)
        await self.f.db.commit();await self.assert_control_status(403)

    async def test_deleted_contact_cannot_be_adopted_by_control(self):
        self.lead.deleted_at=datetime.now(UTC);await self.f.db.commit()
        await self.assert_control_status(404)

    async def test_read_only_membership_cannot_control_contact(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='viewer'
        await self.f.db.commit();await self.assert_control_status(403)

    async def test_valid_other_workspace_selection_does_not_adopt_default_workspace_contact(self):
        self.f.db.add(OrganizationMember(organization_id=self.f.org_b,broker_id=self.f.a,role='owner'))
        await self.f.db.commit()
        for operation in ['stop','dispatch']:
            response=await self.request(operation,headers={'X-WefyLabs-Organization-Id':str(self.f.org_b)})
            with self.subTest(operation=operation):self.assertEqual(response.status_code,404,response.text)
        await self.assert_unchanged()

    async def test_foreign_and_blank_execution_workspace_are_not_adopted(self):
        for org in [str(self.f.org_b),'']:
            self.execution.organization_id=org;await self.f.db.commit()
            response=await self.request('dispatch')
            with self.subTest(org_blank=org==''):self.assertEqual(response.status_code,404,response.text)
        await self.assert_unchanged()

    async def test_copilot_owner_gets_unavailable_without_false_stop_receipt(self):
        from app.modules.copilot.tools.tool_registry import _handle_stop_followup
        actor=await self.f.db.get(Broker,self.f.a)
        with self.assertRaises(HTTPException) as error:
            await _handle_stop_followup(self.f.db,actor,{'lead_id':str(self.lead.id)})
        self.assertEqual(error.exception.status_code,503)
        self.assertEqual(error.exception.detail['withdrawal_status'],'NOT_RECORDED_BY_THIS_ENDPOINT')
        await self.assert_unchanged()

    async def test_missing_principal_context_fails_before_sql(self):
        from types import SimpleNamespace
        from app.modules.follow_up.legacy_availability import unavailable_legacy_stop
        from app.modules.follow_up.router import _unavailable_execution_control
        statements=[]
        def before(*args):statements.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            for org,actor in [(None,self.f.a),(self.f.org_a,None)]:
                for operation in ['stop','dispatch']:
                    with self.subTest(operation=operation,actor_missing=actor is None):
                        with self.assertRaises(HTTPException) as error:
                            if operation=='stop':await unavailable_legacy_stop(self.f.db,org,actor,self.lead.id)
                            else:await _unavailable_execution_control(self.execution.id,self.f.db,
                                SimpleNamespace(organization_id=org,broker_id=actor))
                        self.assertEqual(error.exception.status_code,403)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual(statements,[])

    async def test_recorded_sent_outcome_is_preserved_with_no_dispatch_dml(self):
        self.execution.status='SENT';self.execution.executed_at=datetime.now(UTC)
        self.execution.grounded_facts=[{'synthetic_recorded_outcome':True}]
        await self.f.db.commit();await self.f.db.refresh(self.execution)
        original=(self.execution.status,self.execution.executed_at,self.execution.updated_at,list(self.execution.grounded_facts))
        statements=[]
        def before(connection,cursor,statement,*args):statements.append(statement.strip().split()[0].upper())
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            response=await self.request('dispatch')
            self.assertEqual(response.status_code,503,response.text)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        await self.f.db.refresh(self.execution)
        self.assertEqual((self.execution.status,self.execution.executed_at,self.execution.updated_at,
            list(self.execution.grounded_facts)),original)
        self.assertFalse(set(statements)&{'INSERT','UPDATE','DELETE'})
