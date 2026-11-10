"""Mock HTTP only: provider IDs, acknowledgement semantics, ambiguous outcomes."""
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx
from v6_fixtures import DB_URL  # noqa: F401 -- validates isolation before importing app.
from app.config import settings
from app.modules.communication.provider_adapters.base_provider import DeliveryStatusEnum, OutboundMessageDTO
from app.modules.communication.provider_adapters.sms_provider import SMSGatewayProvider
from app.modules.communication.provider_adapters.whatsapp_provider import WhatsAppCloudProvider
from app.modules.communication.provider_adapters.email_smtp_provider import EmailSMTPProvider
from app.modules.communication.provider_adapters.telegram_provider import TelegramProvider
from app.modules.communication.provider_adapters.base_provider import ProviderResponse


class ProviderOutcomeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # HTTP clients are explicit mocks. Enable their channel flags only here.
        for name in ['WHATSAPP_ENABLED','SMS_ENABLED']:
            enabled=patch.object(settings,name,True)
            enabled.start();self.addCleanup(enabled.stop)

    async def test_runtime_channel_kill_switch_wins_over_constructed_adapter(self):
        for provider, flag in zip(self.providers(AsyncMock()), ['WHATSAPP_ENABLED','SMS_ENABLED']):
            with patch.object(settings, 'LIVE_EXTERNAL_ACTIONS_ENABLED', True),patch.object(settings,flag,False):
                response = await provider.send(OutboundMessageDTO(message_id='synthetic',content='Synthetic only'))
            self.assertFalse(response.success)
            self.assertEqual(response.error_code, 'CHANNEL_DISABLED')
            provider._http_client.post.assert_not_awaited()

    async def test_legacy_unscoped_helpers_cannot_contact_or_fabricate_ids(self):
        from app.services.whatsapp_service import send_message
        from app.infrastructure.channels.channel_adapters import WhatsAppAdapter, EmailAdapter, SMSAdapter, VoiceCallAdapter
        with patch('app.modules.communication.channel_manager.manager.get_channel_manager') as manager:
            self.assertFalse(await send_message('+19995550311', 'Synthetic only'))
            manager.assert_not_called()
        for adapter in [WhatsAppAdapter(), EmailAdapter(), SMSAdapter(), VoiceCallAdapter()]:
            result = await adapter.send_message('synthetic@example.invalid', 'Synthetic only')
            self.assertEqual(result['status'], 'unavailable')
            self.assertIsNone(result['message_id'])
            self.assertFalse(result['provider_called'])

    async def test_generic_notifications_cannot_bypass_contact_policy(self):
        from app.modules.notifications.channels.notification_channels import (
            EmailChannelAdapter, WhatsAppChannelAdapter, SMSChannelAdapter, TelegramChannelAdapter, NotificationPayload,
        )
        from unittest.mock import Mock
        from app.modules.communication.provider_adapters.base_provider import ProviderResponse
        provider = Mock(is_configured=Mock(return_value=True), provider_name='synthetic')
        provider.send = AsyncMock(return_value=ProviderResponse(success=True, provider_message_id='synthetic-only'))
        with patch('app.modules.communication.channel_manager.manager.get_channel_manager',
                   return_value=Mock(get_provider=Mock(return_value=provider))):
            for adapter in [EmailChannelAdapter(), WhatsAppChannelAdapter(), SMSChannelAdapter(), TelegramChannelAdapter()]:
                with self.subTest(channel=adapter.channel_name):
                    result = await adapter.send(NotificationPayload('synthetic@example.invalid', 'Synthetic'))
                    self.assertFalse(result)
        provider.send.assert_not_awaited()

    def providers(self, client):
        return [WhatsAppCloudProvider(access_token='synthetic-token', phone_number_id='synthetic-id',
            enabled=True, http_client=client), SMSGatewayProvider(account_sid='synthetic-account',
            auth_token='synthetic-token', from_number='+19995550031', http_client=client)]

    async def test_success_without_provider_id_is_unknown_and_not_retried(self):
        for provider in self.providers(AsyncMock()):
            with self.subTest(provider=provider.provider_name):
                provider._http_client.post.return_value = httpx.Response(200, json={},
                    request=httpx.Request('POST', 'https://synthetic.invalid/messages'))
                with patch.object(settings, 'LIVE_EXTERNAL_ACTIONS_ENABLED', True):
                    response = await provider.send(OutboundMessageDTO(message_id='synthetic', content='Synthetic'))
                self.assertFalse(response.success)
                self.assertIsNone(response.provider_message_id)
                self.assertEqual(response.delivery_status, DeliveryStatusEnum.UNKNOWN)
                self.assertFalse(response.retryable)

    async def test_read_timeout_is_unknown_not_a_retryable_failure(self):
        for provider in self.providers(AsyncMock()):
            with self.subTest(provider=provider.provider_name):
                provider._http_client.post.side_effect = httpx.ReadTimeout('Synthetic lost acknowledgement')
                with patch.object(settings, 'LIVE_EXTERNAL_ACTIONS_ENABLED', True):
                    response = await provider.send(OutboundMessageDTO(message_id='synthetic', content='Synthetic'))
                self.assertEqual(response.delivery_status, DeliveryStatusEnum.UNKNOWN)
                self.assertFalse(response.retryable)

    async def test_http_acknowledgements_do_not_claim_delivery(self):
        for provider in self.providers(AsyncMock()):
            with self.subTest(provider=provider.provider_name):
                provider._http_client.post.return_value = httpx.Response(200,
                    json={'messages':[{'id':'synthetic-wa'}], 'sid':'synthetic-sms', 'status':'queued'},
                    request=httpx.Request('POST', 'https://synthetic.invalid/messages'))
                with patch.object(settings, 'LIVE_EXTERNAL_ACTIONS_ENABLED', True):
                    response = await provider.send(OutboundMessageDTO(message_id='synthetic', content='Synthetic'))
                self.assertTrue(response.success)
                self.assertIn(response.delivery_status, [DeliveryStatusEnum.ACCEPTED, DeliveryStatusEnum.QUEUED])

    async def test_unimplemented_external_polling_never_invents_a_sent_receipt(self):
        for provider in [*self.providers(AsyncMock()),EmailSMTPProvider(),TelegramProvider('synthetic-not-a-provider-token')]:
            with self.subTest(provider=provider.provider_name):
                result=await provider.get_delivery_status('synthetic-unverified-message-id')
                self.assertEqual(result.delivery_status,DeliveryStatusEnum.UNKNOWN)
                self.assertEqual(result.status,'unknown')

    async def test_provider_status_text_matches_acknowledgement_and_cannot_claim_sent_on_failure(self):
        for state in [DeliveryStatusEnum.ACCEPTED,DeliveryStatusEnum.QUEUED,DeliveryStatusEnum.DELIVERED,DeliveryStatusEnum.UNKNOWN]:
            with self.subTest(state=state):
                result=ProviderResponse(success=True,provider_message_id='synthetic-ack',delivery_status=state)
                self.assertEqual(result.status,state.value.lower())
        result=ProviderResponse(success=False,retryable=True)
        self.assertEqual(result.delivery_status,DeliveryStatusEnum.UNKNOWN)
        self.assertFalse(result.retryable)

    async def test_smtp_does_not_advertise_or_fake_media_and_unsigned_webhooks(self):
        provider=EmailSMTPProvider(webhook_signing_key='synthetic-not-a-real-signing-key')
        self.assertFalse(provider.supports_media)
        self.assertFalse(provider.capabilities().supports_media)
        self.assertFalse(provider.capabilities().supports_webhooks)
        self.assertFalse(await provider.verify_webhook_signature(b'{}',{}))
        with self.assertRaises(NotImplementedError):await provider.upload_media(b'synthetic','application/pdf','synthetic.pdf')
        with self.assertRaises(NotImplementedError):await provider.download_media('synthetic-not-stored-id')

    async def test_smtp_attachment_request_is_rejected_before_transport(self):
        provider=EmailSMTPProvider(smtp_host='smtp.synthetic.invalid',smtp_user='synthetic',
            smtp_password='synthetic-never-real-password',from_email='sender@synthetic.invalid')
        message=OutboundMessageDTO(message_id='synthetic',recipient_identifier='recipient@synthetic.invalid',
            content='Synthetic attachment',message_type='document',attachment_url='https://synthetic.invalid/file.pdf')
        with patch.object(settings,'LIVE_EXTERNAL_ACTIONS_ENABLED',True),patch.object(settings,'EMAIL_ENABLED',True),patch(
            'app.modules.communication.provider_adapters.email_smtp_provider.smtplib.SMTP') as transport:
            result=await provider.send(message)
        self.assertFalse(result.success)
        self.assertEqual(result.error_code,'SMTP_MEDIA_UNSUPPORTED')
        transport.assert_not_called()

    async def test_unimplemented_media_helpers_never_invent_ids_or_empty_downloads(self):
        for provider in [self.providers(AsyncMock())[0], TelegramProvider('synthetic-only')]:
            with self.subTest(provider=provider.provider_name):
                with self.assertRaises(NotImplementedError):
                    await provider.upload_media(b'synthetic','application/pdf','synthetic.pdf')
                with self.assertRaises(NotImplementedError):
                    await provider.download_media('synthetic-unverified-media-id')

    async def test_telegram_unsigned_or_wrong_secret_webhook_is_rejected(self):
        self.assertFalse(await TelegramProvider('synthetic-only').verify_webhook_signature(b'{}',{}))
        provider=TelegramProvider('synthetic-only',webhook_secret_token='synthetic-secret')
        self.assertFalse(await provider.verify_webhook_signature(b'{}',{}))
        self.assertFalse(await provider.verify_webhook_signature(b'{}',{'X-Telegram-Bot-Api-Secret-Token':'wrong'}))
        self.assertTrue(await provider.verify_webhook_signature(b'{}',{'X-Telegram-Bot-Api-Secret-Token':'synthetic-secret'}))

    async def test_configured_sms_credentials_are_not_webhook_authentication(self):
        provider=self.providers(AsyncMock())[1]
        self.assertTrue(provider.is_configured())
        self.assertFalse(provider.capabilities().supports_webhooks)
        self.assertFalse(await provider.verify_webhook_signature(b'{"Body":"STOP"}',{}))

    async def test_external_server_error_does_not_authorize_blind_retry(self):
        for provider in self.providers(AsyncMock()):
            with self.subTest(provider=provider.provider_name):
                provider._http_client.post.return_value=httpx.Response(503,json={'error':{'code':503},'code':503},
                    request=httpx.Request('POST','https://synthetic.invalid/messages'))
                with patch.object(settings,'LIVE_EXTERNAL_ACTIONS_ENABLED',True):
                    response=await provider.send(OutboundMessageDTO(message_id='synthetic',content='Synthetic'))
                self.assertEqual(response.delivery_status,DeliveryStatusEnum.UNKNOWN)
                self.assertFalse(response.retryable)
