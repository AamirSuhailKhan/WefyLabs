"""Persisted conflicting consent stores and canonical sends; fake transport only."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from v6_fixtures import TenantFixture

from app.models.communication_models import OmnichannelConversation
from app.models.follow_up_models import CommunicationConsent
from app.models.global_models import ConsentRecord
from app.models.lead import Lead
from app.modules.communication.canonical_service import CanonicalCommunicationService
from app.modules.communication.channels import Channel
from app.modules.communication.provider_adapters.base_provider import ProviderResponse
from app.modules.global_.consent.consent_service import ConsentService
from app.modules.sales_action.guards.consent_guard import ConsentGuard


class EffectiveConsentTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture()
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.lead = Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
                         phone='+19995550190', email='synthetic@example.invalid', source='v6', status='active')
        self.f.db.add(self.lead)
        await self.f.db.commit()

    async def test_global_withdrawal_overrides_legacy_grant_including_first_party(self):
        self.f.db.add(CommunicationConsent(lead_id=str(self.lead.id), organization_id=str(self.f.org_a),
                                           channel='WHATSAPP', status='OPTED_IN'))
        self.f.db.add(ConsentRecord(lead_id=self.lead.id, organization_id=self.f.org_a,
                                   channel='WHATSAPP', purpose='marketing', status='WITHDRAWN', source='EXPLICIT'))
        await self.f.db.commit()
        for channel in (Channel.WHATSAPP, Channel.WEB):
            with self.subTest(channel=channel):
                allowed, _, _ = await ConsentGuard(self.f.db).evaluate_consent(
                    str(self.lead.id), str(self.f.org_a), channel)
                self.assertFalse(allowed)

    async def test_legacy_stop_overrides_global_grant(self):
        self.f.db.add(ConsentRecord(lead_id=self.lead.id, organization_id=self.f.org_a,
                                   channel='EMAIL', purpose='marketing', status='GRANTED', source='EXPLICIT'))
        self.f.db.add(CommunicationConsent(lead_id=str(self.lead.id), organization_id=str(self.f.org_a),
                                           channel='ALL', purpose='ALL', status='OPTED_OUT'))
        await self.f.db.commit()
        self.assertFalse(await ConsentService(self.f.db).has_consent(
            str(self.lead.id), str(self.f.org_a), 'EMAIL'))

    async def test_expired_global_record_never_authorizes_outreach(self):
        self.f.db.add(ConsentRecord(lead_id=self.lead.id, organization_id=self.f.org_a, channel='EMAIL',
                                   purpose='marketing', status='GRANTED', source='EXPLICIT',
                                   expires_at=datetime.now(UTC)-timedelta(seconds=1)))
        await self.f.db.commit()
        allowed, _, _ = await ConsentGuard(self.f.db).evaluate_consent(
            str(self.lead.id), str(self.f.org_a), Channel.EMAIL)
        self.assertFalse(allowed)

    async def test_manual_canonical_send_cannot_bypass_stop(self):
        conv = OmnichannelConversation(organization_id=str(self.f.org_a), lead_id=str(self.lead.id))
        self.f.db.add_all([conv, CommunicationConsent(lead_id=str(self.lead.id),
            organization_id=str(self.f.org_a), channel='ALL', purpose='ALL', status='OPTED_OUT')])
        await self.f.db.commit()
        service = CanonicalCommunicationService()
        fake = AsyncMock()
        fake.provider_name = 'synthetic_transport'
        fake.send.return_value = ProviderResponse(success=True, provider_message_id='synthetic-only')
        with patch.object(service._channel_manager, 'get_provider', return_value=fake):
            with self.assertRaises(HTTPException) as caught:
                await service.send_outbound_message(self.f.db, str(self.f.org_a), conv.id, 'Synthetic only',
                    channel='email', recipient_identifier='synthetic@example.invalid', sender_type='HUMAN_AGENT')
            self.assertEqual(caught.exception.status_code, 403)
        fake.send.assert_not_awaited()

    async def test_queued_human_message_is_blocked_after_persisted_withdrawal(self):
        from app.modules.communication.delivery_engine.engine import DeliveryEngine
        from app.modules.global_.consent.withdrawal import suppress_contact
        from app.models.communication_models import OutboundQueue
        from sqlalchemy import select
        conv = OmnichannelConversation(organization_id=str(self.f.org_a), lead_id=str(self.lead.id))
        self.f.db.add_all([conv, ConsentRecord(lead_id=self.lead.id, organization_id=self.f.org_a,
            channel='EMAIL', purpose='marketing', status='GRANTED', source='EXPLICIT')])
        await self.f.db.commit()
        manager = AsyncMock()
        fake = AsyncMock()
        fake.provider_name = 'synthetic_transport'
        from unittest.mock import Mock
        manager.get_provider = Mock(return_value=fake)
        engine = DeliveryEngine(manager)
        msg = await engine.enqueue(conv, 'Synthetic only', 'email', self.lead.email, self.f.db,
                                   sent_by_agent_id=str(self.f.a))
        await self.f.db.commit()
        queue = await self.f.db.scalar(select(OutboundQueue).where(OutboundQueue.message_id == msg.id))
        await suppress_contact(self.f.db, self.lead.id, self.f.org_a)
        await self.f.db.commit()
        result = await engine.process_queue_item(queue, self.f.db)
        self.assertFalse(result.success)
        fake.send.assert_not_awaited()
        await self.f.db.refresh(queue)
        self.assertEqual(queue.status, 'failed')

    async def test_transport_defaults_block_even_with_synthetic_credentials(self):
        from app.config import settings
        from app.modules.communication.provider_adapters.sms_provider import SMSGatewayProvider
        from app.modules.communication.provider_adapters.base_provider import OutboundMessageDTO
        client = AsyncMock()
        provider = SMSGatewayProvider(account_sid='synthetic-account', auth_token='synthetic-token',
                                      from_number='+19995550999', http_client=client)
        with patch.object(settings, 'LIVE_EXTERNAL_ACTIONS_ENABLED', False):
            result = await provider.send(OutboundMessageDTO(recipient_identifier=self.lead.phone))
        self.assertFalse(result.success)
        self.assertEqual(result.error_code, 'LIVE_EXTERNAL_ACTIONS_DISABLED')
        client.post.assert_not_awaited()

    async def test_signed_stop_persists_before_any_intelligence_and_replay_is_harmless(self):
        import hashlib
        import hmac
        import json
        from app.config import settings
        from app.models.global_models import ProviderConfiguration
        phone_id = 'synthetic-'+uuid.uuid4().hex
        self.f.db.add(ProviderConfiguration(organization_id=self.f.org_a, provider_type='WHATSAPP',
            provider_code='meta_direct', config_json={'phone_number_id': phone_id}, is_active=True))
        await self.f.db.commit()
        payload = {'entry': [{'changes': [{'value': {'metadata': {'phone_number_id':phone_id},
            'messages':[{'id':'synthetic-'+uuid.uuid4().hex,'from':self.lead.phone,
                         'type':'text','text':{'body':'STOP!'}}]}}]}]}
        raw = json.dumps(payload).encode()
        secret = 'synthetic-webhook-secret-not-live'
        signature = 'sha256='+hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        service = CanonicalCommunicationService()
        with patch.object(settings, 'WHATSAPP_APP_SECRET', secret):
            result = await service.ingest_inbound_webhook(self.f.db, 'whatsapp_cloud', raw,
                {'X-Hub-Signature-256':signature}, payload)
            self.assertEqual(result['action'], 'message_persisted')
            replay = await service.ingest_inbound_webhook(self.f.db, 'whatsapp_cloud', raw,
                {'X-Hub-Signature-256':signature}, payload)
            self.assertEqual(replay['action'], 'duplicate_suppressed')
        await self.f.db.refresh(self.lead)
        self.assertEqual(self.lead.pipeline_stage, 'do_not_contact')
        allowed, _, _ = await ConsentGuard(self.f.db).evaluate_consent(
            str(self.lead.id), str(self.f.org_a), Channel.EMAIL)
        self.assertFalse(allowed)
