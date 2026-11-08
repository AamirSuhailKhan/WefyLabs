"""Mock HTTP only: provider IDs, acknowledgement semantics, ambiguous outcomes."""
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from v6_fixtures import DB_URL  # noqa: F401 -- validates isolation before importing app.
from app.config import settings
from app.modules.communication.provider_adapters.base_provider import DeliveryStatusEnum, OutboundMessageDTO
from app.modules.communication.provider_adapters.sms_provider import SMSGatewayProvider
from app.modules.communication.provider_adapters.whatsapp_provider import WhatsAppCloudProvider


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
