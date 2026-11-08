"""Independent PostgreSQL transactions at the durable-claim/send boundary."""
import unittest
import uuid
import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from v6_fixtures import POSTGRES, TenantFixture, approve_decision

from app.models.communication_models import ChannelMessage, OmnichannelConversation, OutboundQueue
from app.models.global_models import ConsentRecord
from app.models.lead import Lead
from app.modules.communication.delivery_engine.engine import DeliveryEngine
from app.modules.communication.provider_adapters.base_provider import DeliveryStatusEnum, ProviderResponse
from app.modules.global_.consent.withdrawal import suppress_contact


class SendFenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if not POSTGRES:
            raise RuntimeError('Run with --postgres; SQLite is not concurrency evidence')
        self.f = TenantFixture(transactional=False)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.lead = Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            email='synthetic@example.invalid', phone='+19995550131', source='v6', status='active')
        self.conv = OmnichannelConversation(organization_id=str(self.f.org_a), lead_id=str(self.lead.id))
        self.f.db.add_all([self.lead, self.conv])
        await self.f.db.flush()
        self.f.db.add(ConsentRecord(organization_id=self.f.org_a, lead_id=self.lead.id, channel='EMAIL',
            purpose='marketing', status='GRANTED', source='EXPLICIT'))
        await self.f.db.commit()
        self.provider = AsyncMock()
        self.provider.provider_name = 'synthetic_transport'
        self.provider.send.return_value = ProviderResponse(success=True, provider_message_id='synthetic-accepted',
            delivery_status=DeliveryStatusEnum.ACCEPTED)
        self.engine = DeliveryEngine(Mock(get_provider=Mock(return_value=self.provider)))
        self.msg = await self.engine.enqueue(self.conv, 'Synthetic', 'email', self.lead.email, self.f.db,
            sent_by_agent_id=str(self.f.a))
        await self.f.db.commit()
        self.queue = await self.f.db.scalar(select(OutboundQueue).where(OutboundQueue.message_id == self.msg.id))

    async def test_current_consented_contact_can_reach_fake_transport_without_claiming_delivery(self):
        with patch('app.modules.communication.channels.ensure_channel_sendable', new=AsyncMock()):
            response = await self.engine.process_queue_item(self.queue, self.f.db)
        await self.f.db.commit()
        self.assertTrue(response.success)
        self.provider.send.assert_awaited_once()
        await self.f.db.refresh(self.msg)
        self.assertEqual(self.msg.delivery_status, 'accepted')
        self.assertIsNone(self.msg.sent_at)
        self.assertIsNone(self.msg.delivered_at)

    async def test_stop_committed_after_claim_prevents_transport_call(self):
        original_commit = self.f.db.commit
        claims = []

        async def commit_then_stop():
            await original_commit()
            if not claims:
                claims.append(True)
                async with async_sessionmaker(self.f.engine, expire_on_commit=False)() as other:
                    await suppress_contact(other, self.lead.id, self.f.org_a)
                    await other.commit()

        with patch.object(self.f.db, 'commit', new=commit_then_stop), \
             patch('app.modules.communication.channels.ensure_channel_sendable', new=AsyncMock()):
            response = await self.engine.process_queue_item(self.queue, self.f.db)
        self.assertFalse(response.success)
        self.provider.send.assert_not_awaited()
        await original_commit()
        async with async_sessionmaker(self.f.engine)() as verification:
            persisted = await verification.get(ChannelMessage, self.msg.id)
            self.assertIsNone(persisted.sent_at)
            self.assertIn(persisted.delivery_status, ['blocked', 'failed'])

    async def test_listing_sold_after_queue_prevents_worker_transport(self):
        from app.models.property_models import PropertyListing
        listing = PropertyListing(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            title='Synthetic queued inventory', description='Synthetic snapshot', price=100, currency_code='INR',
            area_value=800, status='available')
        self.f.db.add(listing)
        await self.f.db.commit()
        message = await self.engine.enqueue(self.conv, 'Synthetic listing message', 'email', self.lead.email,
            self.f.db, sent_by_agent_id=str(self.f.a), content_structured={'contact_action':'SEND_PROPERTY_DETAILS',
                'listing_snapshots':[{'property_id':str(listing.id),'price':100,'currency':'INR'}]})
        await self.f.db.commit()
        queue = await self.f.db.scalar(select(OutboundQueue).where(OutboundQueue.message_id == message.id))
        listing.status = 'sold'
        await self.f.db.commit()
        with patch('app.modules.communication.channels.ensure_channel_sendable', new=AsyncMock()):
            result = await self.engine.process_queue_item(queue, self.f.db)
        self.assertFalse(result.success)
        self.provider.send.assert_not_awaited()

    async def test_process_interruption_after_durable_intent_cannot_repeat_contact(self):
        from app.models.broker import Broker
        from app.modules.communication.delivery_engine.real_delivery_engine import RealDeliveryEngine
        from app.modules.sales_action.dto import SalesActionDecisionDTO
        from app.modules.sales_action.taxonomies import CommunicationChannel, SalesActionStatus, SalesActionType
        from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard
        decision = SalesActionDecisionDTO(lead_id=str(self.lead.id), organization_id=str(self.f.org_a),
            action_type=SalesActionType.ASK_QUALIFICATION, status=SalesActionStatus.APPROVED,
            recommended_channel=CommunicationChannel.EMAIL, reason='Synthetic approved contact',
            draft_message_body='Synthetic only')
        self.provider.send.side_effect = asyncio.CancelledError('Synthetic process interruption')
        decision = await approve_decision(self.f.db, decision, self.f.a)
        broker = await self.f.db.get(Broker, self.f.a)
        engine = RealDeliveryEngine(self.f.db, self.engine._channel_manager)
        with patch.object(QuietHoursGuard, 'evaluate_timing', return_value=(True, datetime.now(UTC), 'UTC', None)):
            with self.assertRaises(asyncio.CancelledError):
                await engine.execute_sales_action_delivery(decision, self.lead, broker)
        self.provider.send.assert_awaited_once()
        lead_id = self.lead.id
        await self.f.db.rollback()
        fresh = AsyncMock()
        fresh.provider_name = 'synthetic_transport'
        async with async_sessionmaker(self.f.engine, expire_on_commit=False)() as restart:
            lead = await restart.get(Lead, lead_id)
            broker = await restart.get(Broker, self.f.a)
            result = await RealDeliveryEngine(restart, Mock(get_provider=Mock(return_value=fresh))).execute_sales_action_delivery(
                decision, lead, broker)
        self.assertEqual(result.status, SalesActionStatus.HUMAN_REVIEW)
        fresh.send.assert_not_awaited()
