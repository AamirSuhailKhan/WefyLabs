"""Actual PG fixture partition/queue spies before legacy bridge effects; no real tasks."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from sqlalchemy import func, select

from v6_fixtures import TenantFixture, approve_decision
from app.models.lead import Lead
from app.models.follow_up import FollowUp
from app.models.follow_up_models import FollowUpExecution
from app.models.organization import OrganizationMember
from app.models.communication_models import ChannelMessage, OutboundQueue
from app.modules.autonomous_loop.phase2c_durable_models import PilotApprovalItem
from app.modules.follow_up.service import FollowUpOrchestratorService
from app.modules.sales_action.dto import SalesActionDecisionDTO
from app.modules.sales_action.taxonomies import SalesActionType, SalesActionStatus, CommunicationChannel
from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard
from app.tasks.followup_tasks import async_check_and_schedule_followups, async_send_follow_up, send_follow_up


class LegacyFollowupPreflightTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.lead=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic legacy review',phone='+12025550401',status='active')
        self.followup=FollowUp(id=uuid.uuid4(),lead_id=self.lead.id,sequence_number=1,
            scheduled_at=datetime.now(UTC)-timedelta(minutes=1),status='scheduled',
            message='Please confirm your recorded requirements.')
        self.f.db.add_all([self.lead,self.followup]);await self.f.db.commit()
        timing=patch.object(QuietHoursGuard,'evaluate_timing',return_value=(True,datetime.now(UTC),'UTC',None))
        timing.start();self.addCleanup(timing.stop)

    async def reviewed_execution(self,approved=True):
        decision=SalesActionDecisionDTO(action_id=str(uuid.uuid4()),lead_id=str(self.lead.id),
            organization_id=str(self.f.org_a),action_type=SalesActionType.ASK_QUALIFICATION,
            status=SalesActionStatus.HUMAN_REVIEW,recommended_channel=CommunicationChannel.IN_APP,
            reason='Synthetic legacy exact human review',draft_message_body=self.followup.message)
        if approved:decision=await approve_decision(self.f.db,decision,self.f.a)
        else:decision=decision.model_copy(update={'source_evidence':{'approval_id':decision.action_id}})
        execution=FollowUpExecution(id=str(uuid.uuid5(uuid.NAMESPACE_URL,f'wefylabs:legacy-followup:{self.followup.id}')),
            lead_id=str(self.lead.id),organization_id=str(self.f.org_a),broker_id=str(self.f.a),
            channel='WEB',reason_type='LEGACY_FOLLOWUP',status='SCHEDULED',
            scheduled_for_utc=datetime.now(UTC)-timedelta(minutes=1),recipient_identifier=str(self.lead.id),
            message_body=self.followup.message,grounded_facts=[{'approved_decision':decision.model_dump(mode='json')}])
        self.f.db.add(execution);await self.f.db.commit()
        return execution,decision

    async def poll(self):
        # The system poller scans all tenants. Partition only its FollowUp
        # selection so tests never observe retained schedules outside this fixture.
        db=self.f.db;lead_id=self.lead.id
        class Partition:
            def __getattr__(self,name):return getattr(db,name)
            async def execute(self,statement,*args,**kwargs):
                if any(row.get('entity') is FollowUp for row in getattr(statement,'column_descriptions',[])):
                    statement=statement.where(FollowUp.lead_id==lead_id)
                return await db.execute(statement,*args,**kwargs)
        with patch.object(send_follow_up,'delay') as queued:
            count=await async_check_and_schedule_followups(session=Partition())
        return count,queued

    async def test_raw_schedule_without_persisted_review_is_not_enqueued(self):
        count,queued=await self.poll()
        with self.subTest('count'):self.assertEqual(count,0)
        with self.subTest('queue'):queued.assert_not_called()

    async def test_direct_bridge_rejects_before_creating_an_unreviewed_execution(self):
        with patch.object(FollowUpOrchestratorService,'dispatch_execution',new=AsyncMock(
                side_effect=ValueError('PERSISTED_HUMAN_APPROVAL_REQUIRED'))) as dispatch:
            result=await async_send_follow_up(str(self.followup.id),session=self.f.db)
        self.assertFalse(result)
        with self.subTest('dispatcher'):dispatch.assert_not_awaited()
        with self.subTest('execution'):
            self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(FollowUpExecution).where(
                FollowUpExecution.organization_id==str(self.f.org_a))),0)

    async def test_forged_review_dictionary_does_not_authorize_queueing(self):
        await self.reviewed_execution(approved=False)
        count,queued=await self.poll()
        with self.subTest('count'):self.assertEqual(count,0)
        with self.subTest('queue'):queued.assert_not_called()

    async def test_current_persisted_review_can_queue_without_consuming_approval(self):
        _,decision=await self.reviewed_execution()
        count,queued=await self.poll()
        self.assertEqual(count,1)
        queued.assert_called_once_with(str(self.followup.id))
        item=await self.f.db.scalar(select(PilotApprovalItem).where(PilotApprovalItem.approval_id==decision.action_id,
            PilotApprovalItem.organization_id==str(self.f.org_a)))
        self.assertEqual(item.approval_status,'APPROVED')
        self.assertNotIn('_dispatch_key',item.reasoning)

    async def test_revoked_membership_blocks_existing_review_before_queue(self):
        await self.reviewed_execution()
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        await self.f.db.delete(member);await self.f.db.commit()
        count,queued=await self.poll()
        with self.subTest('count'):self.assertEqual(count,0)
        with self.subTest('queue'):queued.assert_not_called()

    async def test_rejected_bridge_preserves_existing_sent_timestamp_evidence(self):
        original=datetime.now(UTC)-timedelta(days=2)
        self.followup.sent_at=original;await self.f.db.commit()
        with patch.object(FollowUpOrchestratorService,'dispatch_execution',new=AsyncMock(
                side_effect=ValueError('PERSISTED_HUMAN_APPROVAL_REQUIRED'))):
            self.assertFalse(await async_send_follow_up(str(self.followup.id),session=self.f.db))
        await self.f.db.refresh(self.followup)
        self.assertEqual(self.followup.sent_at,original)

    async def test_edited_execution_body_cannot_reuse_review_for_queueing(self):
        execution,_=await self.reviewed_execution()
        execution.message_body='Changed after review';await self.f.db.commit()
        count,queued=await self.poll()
        self.assertEqual(count,0);queued.assert_not_called()

    async def test_expired_review_is_checked_before_queueing(self):
        _,decision=await self.reviewed_execution()
        item=await self.f.db.scalar(select(PilotApprovalItem).where(PilotApprovalItem.approval_id==decision.action_id,
            PilotApprovalItem.organization_id==str(self.f.org_a)))
        item.expires_at=datetime.now(UTC)-timedelta(minutes=1);await self.f.db.commit()
        count,queued=await self.poll()
        self.assertEqual(count,0);queued.assert_not_called()

    async def test_future_canonical_execution_is_not_advanced_by_raw_due_time(self):
        execution,_=await self.reviewed_execution()
        execution.scheduled_for_utc=datetime.now(UTC)+timedelta(days=1);await self.f.db.commit()
        count,queued=await self.poll()
        self.assertEqual(count,0);queued.assert_not_called()

    async def test_reviewed_bridge_queues_without_claiming_send_or_erasing_past_evidence(self):
        original=datetime.now(UTC)-timedelta(days=2)
        self.followup.sent_at=original;await self.f.db.commit()
        execution,_=await self.reviewed_execution()
        result=await async_send_follow_up(str(self.followup.id),session=self.f.db)
        self.assertFalse(result)
        message=await self.f.db.scalar(select(ChannelMessage).where(
            ChannelMessage.organization_id==str(self.f.org_a),ChannelMessage.idempotency_key==f'followup:{execution.id}'))
        self.assertIsNotNone(message)
        self.assertEqual(message.delivery_status.upper(),'QUEUED')
        self.assertIsNone(message.sent_at)
        self.assertIsNone(message.provider_message_id)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(OutboundQueue).where(
            OutboundQueue.organization_id==str(self.f.org_a))),1)
        await self.f.db.refresh(self.followup)
        self.assertEqual(self.followup.sent_at,original)
        self.assertEqual(self.followup.status,'scheduled')
