"""Actual PG/JWT legacy automation controls and truthful unavailable results."""
import unittest
import uuid
import httpx
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from sqlalchemy import delete, event

from v6_fixtures import TenantFixture
from app.main import app
from app.models.broker import Broker
from app.models.follow_up_models import FollowUpEnrollment, FollowUpExecution, FollowUpSequence
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember


class LegacyAutomationAvailabilityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        original=self.f.client
        self.f.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app,raise_app_exceptions=False),
            base_url=original.base_url,headers=original.headers)
        await original.aclose()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        self.lead_a=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic legacy automation contact',phone='+12025550901',pipeline_stage='new')
        self.lead_b=Lead(id=uuid.uuid4(),organization_id=self.f.org_b,broker_id=self.f.b,
            name='FOREIGN_PRIVATE_AUTOMATION_CONTACT',phone='+12025550902',pipeline_stage='new')
        self.sequence=FollowUpSequence(organization_id=str(self.f.org_b),name='Synthetic foreign sequence',target_lifecycle_state='NEW')
        self.f.db.add_all([self.lead_a,self.lead_b,self.sequence]);await self.f.db.flush()
        self.enrollment=FollowUpEnrollment(organization_id=str(self.f.org_b),lead_id=str(self.lead_b.id),
            sequence_id=self.sequence.id,status='ACTIVE')
        self.f.db.add(self.enrollment);await self.f.db.flush()
        self.execution=FollowUpExecution(organization_id=str(self.f.org_b),lead_id=str(self.lead_b.id),
            enrollment_id=self.enrollment.id,broker_id=str(self.f.b),status='SCHEDULED',
            scheduled_for_utc=datetime.now(UTC),recipient_identifier='synthetic',message_body='FOREIGN_PRIVATE_AUTOMATION_BODY')
        self.f.db.add(self.execution);await self.f.db.commit()

    async def request(self,lead,operation,prefix='/api/v1/followups',headers=None):
        path='/'+str(lead) if operation=='status' else ('/evaluate/'+str(lead) if operation=='evaluate'
            else '/'+str(lead)+'/'+operation)
        with patch('app.modules.follow_up.channel_selection.channel_selector.ChannelSelector.select_channel',
                new=AsyncMock(return_value=(None,0.0))),patch('app.infrastructure.ai_gateway.gateway.AIGateway') as gateway:
            gateway.return_value.complete=AsyncMock(return_value=SimpleNamespace(success=False,content=None))
            method=self.f.client.get if operation=='status' else self.f.client.post
            response=await method(prefix+path,headers=headers or self.headers)
        return response,gateway

    async def test_foreign_controls_deny_both_mounts_before_read_or_mutation(self):
        for prefix in ['/api/v1/followups','/api/v1/v1/followups']:
            for operation in ['status','evaluate','pause','resume']:
                with self.subTest(prefix=prefix,operation=operation):
                    response,_=await self.request(self.lead_b.id,operation,prefix)
                    self.assertEqual(response.status_code,404,response.text)
                    self.assertEqual(response.headers.get('cache-control'),'no-store')
                    self.assertNotIn('FOREIGN_PRIVATE',response.text)
        await self.f.db.refresh(self.lead_b);await self.f.db.refresh(self.enrollment);await self.f.db.refresh(self.execution)
        with self.subTest('parent unchanged'):self.assertEqual(self.lead_b.pipeline_stage,'new')
        with self.subTest('enrollment unchanged'):self.assertEqual(self.enrollment.status,'ACTIVE')
        with self.subTest('execution unchanged'):self.assertEqual(self.execution.status,'SCHEDULED')

    async def test_owner_gets_unavailable_without_dml_or_model_invocation(self):
        statements=[]
        def before(connection,cursor,statement,*args):statements.append(statement.strip().split()[0].upper())
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            for prefix in ['/api/v1/followups','/api/v1/v1/followups']:
                for operation in ['status','evaluate','pause','resume']:
                    with self.subTest(prefix=prefix,operation=operation):
                        response,gateway=await self.request(self.lead_a.id,operation,prefix)
                        self.assertEqual(response.status_code,503,response.text)
                        self.assertEqual(response.headers.get('cache-control'),'no-store')
                        self.assertEqual(response.json()['detail']['code'],'LEGACY_AUTOMATION_UNAVAILABLE')
                        self.assertEqual(response.json()['detail']['automation_status'],'UNKNOWN')
                        self.assertEqual(response.json()['detail']['queued_work_status'],'NOT_EVALUATED')
                        gateway.assert_not_called()
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertFalse(set(statements)&{'INSERT','UPDATE','DELETE'})
        await self.f.db.refresh(self.lead_a);self.assertEqual(self.lead_a.pipeline_stage,'new')

    async def assert_controls_status(self,status):
        for operation in ['status','evaluate','pause','resume']:
            with self.subTest(operation=operation):
                response,_=await self.request(self.lead_a.id,operation)
                self.assertEqual(response.status_code,status,response.text)

    async def test_selected_nonmember_workspace_is_not_ignored(self):
        for operation in ['status','evaluate','pause','resume']:
            with self.subTest(operation=operation):
                response,_=await self.request(self.lead_a.id,operation,
                    headers={'X-WefyLabs-Organization-Id':str(self.f.org_b)})
                self.assertEqual(response.status_code,403,response.text)

    async def test_unassigned_agent_cannot_control_contact(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        self.lead_a.broker_id=self.f.b;await self.f.db.commit()
        await self.assert_controls_status(403)

    async def test_revoked_member_cannot_control_contact(self):
        await self.f.db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id==self.f.org_a,
            OrganizationMember.broker_id==self.f.a));await self.f.db.commit()
        await self.assert_controls_status(403)

    async def test_deleted_contact_cannot_produce_status_or_controls(self):
        self.lead_a.deleted_at=datetime.now(UTC);await self.f.db.commit()
        await self.assert_controls_status(404)

    async def test_deleted_workspace_cannot_produce_status_or_controls(self):
        organization=await self.f.db.get(Organization,self.f.org_a);organization.deleted_at=datetime.now(UTC)
        await self.f.db.commit();await self.assert_controls_status(403)

    async def test_copilot_owner_cannot_receive_fake_pause_or_resume_success(self):
        from app.modules.copilot.tools.tool_registry import _handle_pause_followup,_handle_resume_followup
        actor=await self.f.db.get(Broker,self.f.a)
        for handler in [_handle_pause_followup,_handle_resume_followup]:
            with self.subTest(handler=handler.__name__):
                with self.assertRaises(HTTPException) as error:
                    await handler(self.f.db,actor,{'lead_id':str(self.lead_a.id)})
                self.assertEqual(error.exception.status_code,503)

    async def test_copilot_cannot_halt_actor_assigned_foreign_workspace_work(self):
        from app.modules.copilot.tools.tool_registry import _handle_pause_followup,_handle_resume_followup
        self.lead_b.broker_id=self.f.a;await self.f.db.commit()
        actor=await self.f.db.get(Broker,self.f.a)
        for handler in [_handle_pause_followup,_handle_resume_followup]:
            with self.subTest(handler=handler.__name__):
                with self.assertRaises(HTTPException) as error:
                    await handler(self.f.db,actor,{'lead_id':str(self.lead_b.id)})
                self.assertEqual(error.exception.status_code,404)
        await self.f.db.refresh(self.enrollment);await self.f.db.refresh(self.execution)
        with self.subTest('foreign enrollment unchanged'):self.assertEqual(self.enrollment.status,'ACTIVE')
        with self.subTest('foreign execution unchanged'):self.assertEqual(self.execution.status,'SCHEDULED')


    async def test_assigned_agent_gets_unavailable_not_activation(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        await self.f.db.commit();await self.assert_controls_status(503)
        await self.f.db.refresh(self.lead_a);self.assertEqual(self.lead_a.pipeline_stage,'new')

    async def test_invalid_jwt_denial_is_not_cached(self):
        for operation in ['status','evaluate','pause','resume']:
            with self.subTest(operation=operation):
                response,_=await self.request(self.lead_a.id,operation,
                    headers={**self.headers,'Authorization':'Bearer synthetic-invalid-token'})
                self.assertEqual(response.status_code,401,response.text)
                self.assertEqual(response.headers.get('cache-control'),'no-store')

    async def test_missing_principals_fail_before_sql(self):
        from app.modules.follow_up.legacy_availability import unavailable_legacy_automation
        statements=[]
        def before(*args):statements.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            for org,actor in [(self.f.org_a,None),(None,self.f.a)]:
                with self.subTest(actor_missing=actor is None):
                    with self.assertRaises(HTTPException) as error:
                        await unavailable_legacy_automation(self.f.db,org,actor,self.lead_a.id)
                    self.assertEqual(error.exception.status_code,403)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual(statements,[])

    async def test_unavailable_automation_operations_are_hidden_from_schema(self):
        schema=app.openapi()
        for prefix in ['/api/v1/followups','/api/v1/v1/followups']:
            for path in ['/{lead_id}','/evaluate/{lead_id}','/{lead_id}/pause','/{lead_id}/resume']:
                with self.subTest(prefix=prefix,path=path):self.assertNotIn(prefix+path,schema['paths'])
