"""Legacy scheduled rows cannot create a second or unreviewed contact path."""
import unittest
import uuid
from datetime import datetime,timedelta,timezone
from unittest.mock import patch

from sqlalchemy import func,select
from v6_fixtures import TenantFixture,approve_decision
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.follow_up_models import FollowUpExecution
from app.models.communication_models import OutboundQueue,ChannelMessage
from app.models.organization import OrganizationMember
from app.modules.follow_up.service import FollowUpOrchestratorService
from app.modules.sales_action.dto import SalesActionDecisionDTO
from app.modules.sales_action.taxonomies import SalesActionType,SalesActionStatus,CommunicationChannel
from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard


class LegacyDispatchReviewTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.lead=Lead(broker_id=self.f.a,organization_id=self.f.org_a,phone='+19995550931',status='active')
        self.f.db.add(self.lead);await self.f.db.commit()
        self.broker=await self.f.db.get(Broker,self.f.a)
        timing=patch.object(QuietHoursGuard,'evaluate_timing',return_value=(True,datetime.now(timezone.utc),'UTC',None))
        timing.start();self.addCleanup(timing.stop)

    async def decision(self):
        value=SalesActionDecisionDTO(action_id=str(uuid.uuid4()),lead_id=str(self.lead.id),organization_id=str(self.f.org_a),
            action_type=SalesActionType.ASK_QUALIFICATION,status=SalesActionStatus.HUMAN_REVIEW,
            recommended_channel=CommunicationChannel.IN_APP,reason='Synthetic exact human review',draft_message_body='Please confirm your recorded requirements.')
        return await approve_decision(self.f.db,value,self.f.a)

    async def execution(self,review=None):
        row=FollowUpExecution(id=str(uuid.uuid4()),lead_id=str(self.lead.id),organization_id=str(self.f.org_a),
            broker_id=str(self.f.a),channel='WEB',reason_type='UNANSWERED_INQUIRY',status='SCHEDULED',
            scheduled_for_utc=datetime.now(timezone.utc)-timedelta(minutes=1),recipient_identifier=str(self.lead.id),
            message_body='Please confirm your recorded requirements.',
            grounded_facts=[{'approved_decision':review.model_dump(mode='json')}] if review else [])
        self.f.db.add(row);await self.f.db.commit();return row

    async def test_scheduled_status_does_not_grant_human_approval(self):
        row=await self.execution()
        with self.assertRaisesRegex(ValueError,'PERSISTED_HUMAN_APPROVAL_REQUIRED'):
            await FollowUpOrchestratorService(self.f.db).dispatch_execution(row.id,str(self.f.org_a))
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(OutboundQueue).where(OutboundQueue.organization_id==str(self.f.org_a))),0)

    async def test_exact_review_is_bound_to_queued_message_and_actor(self):
        review=await self.decision();row=await self.execution(review)
        result=await FollowUpOrchestratorService(self.f.db).dispatch_execution(row.id,str(self.f.org_a))
        self.assertEqual(result['status'],'dispatched')
        message=await self.f.db.get(ChannelMessage,result['message_id'])
        self.assertEqual((message.content_structured or {}).get('approved_decision'),review.model_dump(mode='json'))
        self.assertEqual(message.sent_by_agent_id,str(self.f.a))
        self.assertIsNone(message.sent_at)

    async def test_edited_legacy_body_cannot_reuse_review(self):
        row=await self.execution(await self.decision())
        row.message_body='Changed after review';await self.f.db.commit()
        with self.assertRaisesRegex(ValueError,'REVIEWED_EXECUTION_CHANGED'):
            await FollowUpOrchestratorService(self.f.db).dispatch_execution(row.id,str(self.f.org_a))
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(OutboundQueue).where(OutboundQueue.organization_id==str(self.f.org_a))),0)

    async def test_canonical_delayed_queue_is_reused_by_legacy_dispatcher(self):
        from app.modules.communication.delivery_engine.real_delivery_engine import RealDeliveryEngine
        result=await RealDeliveryEngine(self.f.db).execute_sales_action_delivery(await self.decision(),self.lead,self.broker,defer_to_queue=True)
        self.assertEqual(result.status,SalesActionStatus.QUEUED)
        replay=await FollowUpOrchestratorService(self.f.db).dispatch_execution(result.details['execution_id'],str(self.f.org_a))
        self.assertEqual(replay['status'],'already_dispatched')
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(OutboundQueue).where(OutboundQueue.organization_id==str(self.f.org_a))),1)

    async def test_read_only_role_cannot_authorize_contact(self):
        from app.modules.communication.contact_policy import validate_contact
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        member.role='viewer';await self.f.db.commit()
        with self.assertRaisesRegex(ValueError,'Contact actor'):
            await validate_contact(self.f.db,self.lead.id,self.f.org_a,'WEB',actor_id=self.f.a)
