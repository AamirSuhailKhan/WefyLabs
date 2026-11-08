"""Receipt updates cannot cross provider or organization boundaries."""
import unittest
import uuid

from v6_fixtures import TenantFixture
from app.models.communication_models import ChannelMessage, OmnichannelConversation
from app.modules.communication.canonical_service import CanonicalCommunicationService


class ReceiptTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture()
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        conv = OmnichannelConversation(organization_id=str(self.f.org_a), lead_id=str(uuid.uuid4()))
        self.f.db.add(conv)
        await self.f.db.flush()
        self.msg = ChannelMessage(organization_id=str(self.f.org_a), conversation_id=conv.id,
            lead_id=conv.lead_id, channel='whatsapp', provider_name='whatsapp_cloud',
            provider_message_id='synthetic-'+uuid.uuid4().hex, direction='outbound',
            content='Synthetic', sender_identifier='system', delivery_status='sent',
            idempotency_key='synthetic-'+uuid.uuid4().hex)
        self.f.db.add(self.msg)
        await self.f.db.commit()

    async def test_receipt_requires_matching_provider_and_tenant(self):
        service = CanonicalCommunicationService()
        for org, provider in [(None,'whatsapp_cloud'), (str(self.f.org_b),'whatsapp_cloud'),
                              (str(self.f.org_a),'smtp_email')]:
            with self.subTest(org=org, provider=provider):
                await service.record_delivery_receipt(self.f.db, self.msg.provider_message_id,
                    'delivered', provider, organization_id=org)
                await self.f.db.refresh(self.msg)
                self.assertEqual(self.msg.delivery_status, 'sent')
        good = await service.record_delivery_receipt(self.f.db, self.msg.provider_message_id,
            'delivered', 'whatsapp_cloud', organization_id=str(self.f.org_a))
        self.assertEqual(good['status'], 'updated')
        duplicate = await service.record_delivery_receipt(self.f.db, self.msg.provider_message_id,
            'delivered', 'whatsapp_cloud', organization_id=str(self.f.org_a))
        self.assertIn(duplicate['status'], ['ignored', 'rejected'])
