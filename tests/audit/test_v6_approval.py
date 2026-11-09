"""Real JWT/HTTP/PG approval boundary; planner and transport are explicit doubles."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch

from sqlalchemy import select
from v6_fixtures import TenantFixture
from app.models.global_models import ConsentRecord
from app.models.lead import Lead
from app.modules.autonomous_loop.phase2c_durable_models import PilotApprovalItem
from app.modules.communication.provider_adapters.base_provider import DeliveryStatusEnum, ProviderResponse
from app.modules.sales_action.dto import SalesActionDecisionDTO
from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard
from app.modules.sales_action.taxonomies import CommunicationChannel, SalesActionStatus, SalesActionType

REAL_TIMING = QuietHoursGuard.evaluate_timing


class ApprovalBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture()
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.lead = Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            email='synthetic@example.invalid', phone='+19995550244', source='v6', status='active')
        self.f.db.add(self.lead)
        await self.f.db.flush()
        self.f.db.add(ConsentRecord(lead_id=self.lead.id, organization_id=self.f.org_a, channel='EMAIL',
            purpose='marketing', status='GRANTED', source='EXPLICIT'))
        await self.f.db.commit()
        self.action = str(uuid.uuid4())
        self.decision = SalesActionDecisionDTO(action_id=self.action, lead_id=str(self.lead.id),
            organization_id=str(self.f.org_a), action_type=SalesActionType.ASK_QUALIFICATION,
            status=SalesActionStatus.APPROVED, recommended_channel=CommunicationChannel.EMAIL,
            reason='Synthetic planner result is not human approval', draft_message_body='Reviewed synthetic message')
        self.provider = AsyncMock()
        self.provider.provider_name = 'synthetic_transport'
        self.provider.send.return_value = ProviderResponse(success=True, provider_message_id='synthetic-only',
            delivery_status=DeliveryStatusEnum.ACCEPTED)
        self.planner = patch('app.modules.sales_action.service.SalesActionPolicyEngine.evaluate_decision',
            return_value=self.decision)
        self.planner.start();self.addCleanup(self.planner.stop)
        transport = patch('app.modules.communication.delivery_engine.real_delivery_engine.get_channel_manager',
            return_value=Mock(get_provider=Mock(return_value=self.provider)))
        transport.start();self.addCleanup(transport.stop)
        timing = patch.object(QuietHoursGuard, 'evaluate_timing', return_value=(True, datetime.now(UTC), 'UTC', None))
        timing.start();self.addCleanup(timing.stop)

    async def post(self, verb, body=None):
        return await self.f.client.post(f'/api/v1/leads/{self.lead.id}/sales-actions/{self.action}/{verb}',
            json=body or {})

    async def prepare_and_approve(self):
        proposed = await self.f.client.post(f'/api/v1/leads/{self.lead.id}/sales-actions/evaluate', json={})
        self.assertEqual(proposed.status_code, 200, proposed.text)
        response = await self.post('approve')
        self.assertEqual(response.status_code, 200, response.text)

    async def test_planner_approved_status_does_not_authorize_an_unreviewed_send(self):
        response = await self.post('execute')
        self.assertIn(response.status_code, [403,404,409], response.text)
        self.provider.send.assert_not_awaited()

    async def test_human_approval_is_persisted_with_actor_and_resource_binding(self):
        proposed = await self.f.client.post(f'/api/v1/leads/{self.lead.id}/sales-actions/evaluate', json={})
        self.assertEqual(proposed.status_code, 200, proposed.text)
        response = await self.post('approve')
        self.assertEqual(response.status_code, 200, response.text)
        item = await self.f.db.scalar(select(PilotApprovalItem).where(
            PilotApprovalItem.organization_id == str(self.f.org_a), PilotApprovalItem.approval_id == self.action))
        self.assertIsNotNone(item)
        self.assertEqual(item.reviewed_by, str(self.f.a))
        self.assertTrue(item.is_approved)
        self.assertEqual(len(item.resource_hash), 64)
        self.assertIsNotNone(item.expires_at)

    async def test_message_edit_after_approval_requires_new_review(self):
        proposed = await self.f.client.post(f'/api/v1/leads/{self.lead.id}/sales-actions/evaluate', json={})
        self.assertEqual(proposed.status_code, 200, proposed.text)
        approved = await self.post('approve')
        self.assertEqual(approved.status_code, 200, approved.text)
        response = await self.post('execute', {'custom_message_body':'UNREVIEWED changed content'})
        self.assertEqual(response.status_code, 409, response.text)
        self.provider.send.assert_not_awaited()

    async def test_reviewed_message_reaches_fake_transport_once_and_replays_honestly(self):
        await self.prepare_and_approve()
        for _ in range(2):
            response = await self.post('execute')
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['status'], 'QUEUED')
        self.provider.send.assert_awaited_once()

    async def test_expired_approval_cannot_dispatch(self):
        await self.prepare_and_approve()
        item = await self.f.db.scalar(select(PilotApprovalItem).where(PilotApprovalItem.approval_id == self.action))
        item.expires_at = datetime.now(UTC)-timedelta(seconds=1)
        await self.f.db.commit()
        response = await self.post('execute')
        self.assertEqual(response.status_code, 409, response.text)
        self.provider.send.assert_not_awaited()

    async def test_previous_template_policy_is_not_sendable_but_can_be_cancelled(self):
        await self.prepare_and_approve()
        item=await self.f.db.scalar(select(PilotApprovalItem).where(PilotApprovalItem.approval_id == self.action))
        item.policy_version='v6-supervised-1'
        await self.f.db.commit()
        self.assertEqual((await self.post('execute')).status_code,409)
        self.provider.send.assert_not_awaited()
        response=await self.post('cancel')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(item.approval_status,'CANCELLED')

    async def test_contact_change_invalidates_review(self):
        await self.prepare_and_approve()
        self.lead.email = 'changed@example.invalid'
        await self.f.db.commit()
        response = await self.post('execute')
        self.assertEqual(response.status_code, 409, response.text)
        self.provider.send.assert_not_awaited()

    async def test_revoked_membership_invalidates_review(self):
        from app.models.organization import OrganizationMember
        from sqlalchemy import delete
        await self.prepare_and_approve()
        await self.f.db.execute(delete(OrganizationMember).where(
            OrganizationMember.organization_id == self.f.org_a, OrganizationMember.broker_id == self.f.a))
        await self.f.db.commit()
        response = await self.post('execute')
        self.assertEqual(response.status_code, 403, response.text)
        self.provider.send.assert_not_awaited()

    async def test_direct_dispatcher_cannot_trust_planner_approved_enum(self):
        from app.models.broker import Broker
        from app.modules.communication.delivery_engine.real_delivery_engine import RealDeliveryEngine
        broker = await self.f.db.get(Broker, self.f.a)
        result = await RealDeliveryEngine(self.f.db).execute_sales_action_delivery(self.decision, self.lead, broker)
        self.assertEqual(result.status, SalesActionStatus.BLOCKED)
        self.provider.send.assert_not_awaited()

    async def test_direct_dispatcher_cannot_replace_reviewed_body(self):
        from app.models.broker import Broker
        from app.modules.communication.delivery_engine.real_delivery_engine import RealDeliveryEngine
        from app.modules.sales_action.approval_store import ApprovalStore
        await self.prepare_and_approve()
        decision, _ = await ApprovalStore(self.f.db).execution(self.f.org_a, self.lead.id, self.action, self.f.a)
        broker = await self.f.db.get(Broker, self.f.a)
        result = await RealDeliveryEngine(self.f.db).execute_sales_action_delivery(
            decision, self.lead, broker, custom_message='Direct unreviewed replacement')
        self.assertEqual(result.status, SalesActionStatus.BLOCKED)
        self.provider.send.assert_not_awaited()

    async def test_unreviewed_direct_dispatch_during_quiet_hours_is_blocked_without_queue(self):
        from app.models.broker import Broker
        from app.models.communication_models import OutboundQueue
        from app.modules.communication.delivery_engine.real_delivery_engine import RealDeliveryEngine
        from sqlalchemy import func
        broker = await self.f.db.get(Broker, self.f.a)
        with patch.object(QuietHoursGuard, 'evaluate_timing', return_value=(False,datetime.now(UTC)+timedelta(hours=12),'UTC','Synthetic window')):
            result = await RealDeliveryEngine(self.f.db).execute_sales_action_delivery(self.decision,self.lead,broker)
        self.assertEqual(result.status, SalesActionStatus.BLOCKED)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(OutboundQueue).where(
            OutboundQueue.organization_id == str(self.f.org_a))),0)
        self.provider.send.assert_not_awaited()

    async def test_automated_queue_without_review_is_blocked_at_worker_boundary(self):
        from app.models.communication_models import OmnichannelConversation, OutboundQueue
        from app.modules.communication.delivery_engine.engine import DeliveryEngine
        conversation = OmnichannelConversation(organization_id=str(self.f.org_a), lead_id=str(self.lead.id))
        self.f.db.add(conversation)
        await self.f.db.flush()
        engine = DeliveryEngine(Mock(get_provider=Mock(return_value=self.provider)))
        msg = await engine.enqueue(conversation, 'Unreviewed synthetic', 'email', self.lead.email,
            self.f.db, sent_by_ai=True, sent_by_agent_id=str(self.f.a))
        await self.f.db.commit()
        queue = await self.f.db.scalar(select(OutboundQueue).where(OutboundQueue.message_id == msg.id))
        result = await engine.process_queue_item(queue, self.f.db)
        self.assertFalse(result.success)
        self.provider.send.assert_not_awaited()

    async def test_cancel_revokes_review_and_preserves_reviewer_history(self):
        await self.prepare_and_approve()
        response = await self.post('cancel')
        self.assertEqual(response.status_code, 200, response.text)
        item = await self.f.db.scalar(select(PilotApprovalItem).where(PilotApprovalItem.approval_id == self.action))
        self.assertEqual(item.approval_status, 'CANCELLED')
        self.assertEqual(item.reviewed_by, str(self.f.a))
        response = await self.post('execute')
        self.assertEqual(response.status_code, 409, response.text)
        self.provider.send.assert_not_awaited()

    async def test_cancel_unknown_id_cannot_cancel_another_proposal(self):
        await self.prepare_and_approve()
        action = self.action
        self.action = str(uuid.uuid4())
        response = await self.post('cancel')
        self.assertEqual(response.status_code, 404, response.text)
        self.action = action
        response = await self.post('execute')
        self.assertEqual(response.status_code, 200, response.text)
        self.provider.send.assert_awaited_once()

    async def test_new_buyer_reply_invalidates_review(self):
        from app.models.communication_models import ChannelMessage, OmnichannelConversation
        await self.prepare_and_approve()
        conversation = OmnichannelConversation(organization_id=str(self.f.org_a), lead_id=str(self.lead.id))
        self.f.db.add(conversation)
        await self.f.db.flush()
        self.f.db.add(ChannelMessage(conversation_id=conversation.id, organization_id=str(self.f.org_a),
            lead_id=str(self.lead.id), channel='email', provider_name='synthetic_transport',
            direction='inbound', sender_identifier=self.lead.email, recipient_identifier='synthetic-agent',
            content='Synthetic new reply changes the conversation'))
        await self.f.db.commit()
        response = await self.post('execute')
        self.assertEqual(response.status_code, 409, response.text)
        self.provider.send.assert_not_awaited()

    async def test_unchanged_re_evaluation_reuses_one_pending_review_task(self):
        from app.models.crm_models import Task
        from sqlalchemy import func
        first = await self.f.client.post(f'/api/v1/leads/{self.lead.id}/sales-actions/evaluate', json={})
        self.assertEqual(first.status_code, 200, first.text)
        self.decision.action_id = str(uuid.uuid4())
        self.decision.evaluated_at = datetime.now(UTC)
        second = await self.f.client.post(f'/api/v1/leads/{self.lead.id}/sales-actions/evaluate', json={})
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(first.json()['action_id'], second.json()['action_id'])
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Task).where(
            Task.organization_id == str(self.f.org_a))), 1)

    async def test_valid_reviewed_automated_queue_reaches_transport_once(self):
        from app.models.communication_models import OmnichannelConversation, OutboundQueue
        from app.modules.communication.delivery_engine.engine import DeliveryEngine
        from app.modules.sales_action.approval_store import ApprovalStore
        await self.prepare_and_approve()
        decision, _ = await ApprovalStore(self.f.db).execution(self.f.org_a, self.lead.id, self.action, self.f.a)
        conversation = OmnichannelConversation(organization_id=str(self.f.org_a), lead_id=str(self.lead.id))
        self.f.db.add(conversation)
        await self.f.db.flush()
        manager = Mock(get_provider=Mock(return_value=self.provider))
        # Channel status discovery is an explicit adapter double, not a live account.
        manager.get_channel_statuses = Mock(return_value=[])
        engine = DeliveryEngine(manager)
        msg = await engine.enqueue(conversation, decision.draft_message_body, 'email', self.lead.email,
            self.f.db, sent_by_ai=True, sent_by_agent_id=str(self.f.a),
            content_structured={'approved_decision':decision.model_dump(mode='json')})
        await self.f.db.commit()
        queue = await self.f.db.scalar(select(OutboundQueue).where(OutboundQueue.message_id == msg.id))
        with patch('app.modules.communication.channels.ensure_channel_sendable', new=AsyncMock()):
            result = await engine.process_queue_item(queue, self.f.db)
            self.assertTrue(result.success, result)
            await self.f.db.commit()
            await engine.process_queue_item(queue, self.f.db)
        self.provider.send.assert_awaited_once()
        self.assertEqual(msg.delivery_status, 'accepted')

    async def scheduled_queue(self):
        from app.models.communication_models import OutboundQueue
        await self.prepare_and_approve()
        future = datetime.now(UTC)+timedelta(minutes=5)
        with patch.object(QuietHoursGuard, 'evaluate_timing', return_value=(False, future, 'UTC', 'Synthetic window')):
            response = await self.post('execute')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['status'], 'QUEUED')
        self.provider.send.assert_not_awaited()
        queue = await self.f.db.scalar(select(OutboundQueue).where(
            OutboundQueue.organization_id == str(self.f.org_a)))
        self.assertIsNotNone(queue)
        self.assertEqual(queue.status, 'pending')
        return queue

    async def test_deferred_review_is_durable_and_due_worker_sends_once(self):
        from app.models.follow_up_models import FollowUpExecution
        from app.modules.communication.delivery_engine.engine import DeliveryEngine
        queue = await self.scheduled_queue()
        queue.next_attempt_at = datetime.now(UTC)-timedelta(seconds=1)
        await self.f.db.commit()
        engine = DeliveryEngine(Mock(get_provider=Mock(return_value=self.provider)))
        with patch('app.modules.communication.channels.ensure_channel_sendable', new=AsyncMock()):
            result = await engine.process_queue_item(queue, self.f.db)
        self.assertTrue(result.success, result)
        await self.f.db.commit()
        self.provider.send.assert_awaited_once()
        execution = await self.f.db.scalar(select(FollowUpExecution).where(
            FollowUpExecution.organization_id == str(self.f.org_a)))
        self.assertEqual(execution.status, 'ACCEPTED')
        self.assertIsNone(execution.executed_at)

    async def test_http_queue_persists_approved_work_before_any_transport_and_replays_once(self):
        from app.models.communication_models import OutboundQueue
        from app.modules.communication.delivery_engine.engine import DeliveryEngine
        from sqlalchemy import func
        await self.prepare_and_approve()
        for _ in range(2):
            response=await self.post('queue')
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['status'],'QUEUED')
        self.provider.send.assert_not_awaited()
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(OutboundQueue).where(
            OutboundQueue.organization_id == str(self.f.org_a))),1)
        queue=await self.f.db.scalar(select(OutboundQueue).where(OutboundQueue.organization_id == str(self.f.org_a)))
        with patch('app.modules.communication.channels.ensure_channel_sendable',new=AsyncMock()):
            result=await DeliveryEngine(Mock(get_provider=Mock(return_value=self.provider))).process_queue_item(queue,self.f.db)
        self.assertTrue(result.success,result)
        self.provider.send.assert_awaited_once()

    async def test_explicit_rate_limit_retry_releases_sending_state_without_repeating_unknown_outcomes(self):
        from app.models.communication_models import OutboundQueue,ChannelMessage
        from app.modules.communication.delivery_engine.engine import DeliveryEngine
        await self.prepare_and_approve()
        self.assertEqual((await self.post('queue')).status_code,200)
        queue=await self.f.db.scalar(select(OutboundQueue).where(OutboundQueue.organization_id == str(self.f.org_a)))
        self.provider.send.side_effect=[ProviderResponse(success=False,delivery_status=DeliveryStatusEnum.RATE_LIMITED,
            error_code='SYNTHETIC_429',retryable=True),ProviderResponse(success=True,provider_message_id='synthetic-retry-ack',
            delivery_status=DeliveryStatusEnum.ACCEPTED)]
        engine=DeliveryEngine(Mock(get_provider=Mock(return_value=self.provider)))
        with patch('app.modules.communication.channels.ensure_channel_sendable',new=AsyncMock()):
            first=await engine.process_queue_item(queue,self.f.db)
            self.assertFalse(first.success)
            await self.f.db.commit()
            queue.next_attempt_at=datetime.now(UTC)-timedelta(seconds=1);await self.f.db.commit()
            second=await engine.process_queue_item(queue,self.f.db)
        self.assertTrue(second.success,second)
        self.assertEqual(self.provider.send.await_count,2)
        msg=await self.f.db.get(ChannelMessage,queue.message_id)
        self.assertEqual(msg.delivery_status,'accepted')
        self.assertIsNone(msg.sent_at)

    async def test_dispatch_uses_persisted_policy_even_when_caller_omits_it(self):
        from app.models.follow_up_models import FollowUpPolicy
        from app.models.communication_models import OutboundQueue
        policy=await self.f.db.scalar(select(FollowUpPolicy).where(FollowUpPolicy.organization_id == str(self.f.org_a)))
        if policy is None:
            policy=FollowUpPolicy(organization_id=str(self.f.org_a))
            self.f.db.add(policy)
        policy.quiet_hours_start='00:00';policy.quiet_hours_end='00:00'
        policy.working_days=[1,2,3,4,5,6,7];policy.allowed_channels=['EMAIL']
        await self.f.db.commit()
        await self.prepare_and_approve()
        with patch.object(QuietHoursGuard,'evaluate_timing',side_effect=REAL_TIMING) as timing:
            response=await self.post('queue')
        self.assertEqual(response.status_code,200,response.text)
        self.assertIsNotNone(timing.call_args.kwargs['policy'])
        self.assertEqual(timing.call_args.kwargs['policy'].id,policy.id)
        queue=await self.f.db.scalar(select(OutboundQueue).where(OutboundQueue.organization_id == str(self.f.org_a)))
        self.assertLessEqual(queue.next_attempt_at,datetime.now(UTC)+timedelta(seconds=5))

    async def test_generic_retry_hint_does_not_repeat_an_uncertain_remote_effect(self):
        from app.models.communication_models import OutboundQueue,ChannelMessage
        from app.modules.communication.delivery_engine.engine import DeliveryEngine
        await self.prepare_and_approve()
        self.assertEqual((await self.post('queue')).status_code,200)
        queue=await self.f.db.scalar(select(OutboundQueue).where(OutboundQueue.organization_id == str(self.f.org_a)))
        self.provider.send.return_value=ProviderResponse(success=False,delivery_status=DeliveryStatusEnum.FAILED,
            error_code='SYNTHETIC_503',retryable=True,provider_message_id='synthetic-uncertain-remote-id')
        engine=DeliveryEngine(Mock(get_provider=Mock(return_value=self.provider)))
        with patch('app.modules.communication.channels.ensure_channel_sendable',new=AsyncMock()):
            first=await engine.process_queue_item(queue,self.f.db)
            await self.f.db.commit()
            second=await engine.process_queue_item(queue,self.f.db)
        self.assertEqual(first.delivery_status,DeliveryStatusEnum.UNKNOWN)
        self.assertFalse(second.success)
        self.provider.send.assert_awaited_once()
        msg=await self.f.db.get(ChannelMessage,queue.message_id)
        self.assertEqual(msg.delivery_status,'unknown')
        self.assertIsNone(msg.sent_at)

    async def test_cancelling_deferred_review_cancels_queue_and_linked_task(self):
        from app.models.crm_models import Task
        from app.modules.communication.delivery_engine.engine import DeliveryEngine
        queue = await self.scheduled_queue()
        response = await self.post('cancel')
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(queue.status, 'cancelled')
        task = await self.f.db.scalar(select(Task).where(Task.organization_id == str(self.f.org_a)))
        self.assertEqual(task.status, 'cancelled')
        result = await DeliveryEngine(Mock(get_provider=Mock(return_value=self.provider))).process_queue_item(queue, self.f.db)
        self.assertFalse(result.success)
        self.provider.send.assert_not_awaited()

    async def test_deferred_review_expiry_requires_new_review_at_due_time(self):
        from app.modules.communication.delivery_engine.engine import DeliveryEngine
        queue = await self.scheduled_queue()
        item = await self.f.db.scalar(select(PilotApprovalItem).where(PilotApprovalItem.approval_id == self.action))
        item.expires_at = datetime.now(UTC)-timedelta(seconds=1)
        queue.next_attempt_at = datetime.now(UTC)-timedelta(seconds=1)
        await self.f.db.commit()
        result = await DeliveryEngine(Mock(get_provider=Mock(return_value=self.provider))).process_queue_item(queue, self.f.db)
        self.assertFalse(result.success)
        self.provider.send.assert_not_awaited()
