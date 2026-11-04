from unittest.mock import AsyncMock
import pytest
from app.modules.communication.provider_adapters.webchat_provider import WebChatProvider
from app.modules.communication.provider_adapters.base_provider import OutboundMessageDTO, DeliveryStatusEnum


def message(org="org-a"):
    return OutboundMessageDTO(message_id="local-transport-verification", conversation_id="same-session",
        organization_id=org, channel="webchat", provider_name="webchat", recipient_identifier="same-session", content="Synthetic message")


@pytest.mark.asyncio
async def test_webchat_send_requires_a_real_connection_in_the_same_tenant():
    provider = WebChatProvider()
    a, b = AsyncMock(), AsyncMock()
    provider.register_session("same-session", a, "org-a")
    provider.register_session("same-session", b, "org-b")
    try:
        result = await provider.send(message())
        assert result.success
        a.send_json.assert_awaited_once()
        b.send_json.assert_not_awaited()
        assert (await provider.get_delivery_status(result.provider_message_id)).delivery_status == DeliveryStatusEnum.SENT
        assert (await provider.get_delivery_status("unobserved-message")).delivery_status == DeliveryStatusEnum.UNKNOWN
    finally:
        provider.unregister_session("same-session", "org-a", a)
        provider.unregister_session("same-session", "org-b", b)


@pytest.mark.asyncio
async def test_offline_or_failed_connection_never_reports_sent():
    provider = WebChatProvider()
    offline = await provider.send(message("not-connected"))
    assert not offline.success and offline.provider_message_id is None
    broken = AsyncMock()
    broken.send_json.side_effect = ConnectionError("Disconnected")
    provider.register_session("same-session", broken, "org-a")
    try:
        failed = await provider.send(message())
        assert not failed.success
        assert failed.delivery_status == DeliveryStatusEnum.PROVIDER_UNAVAILABLE
        assert failed.provider_message_id is None
    finally:
        provider.unregister_session("same-session", "org-a", broken)


@pytest.mark.asyncio
async def test_unsigned_public_webchat_webhook_fails_closed():
    assert not await WebChatProvider().verify_webhook_signature(b'{"organization_id":"forged"}', {})
    provider = WebChatProvider(widget_secret="synthetic-server-secret")
    assert not await provider.verify_webhook_signature(b"{}", {"x-widget-secret": "wrong"})
    assert await provider.verify_webhook_signature(b"{}", {"x-widget-secret": "synthetic-server-secret"})
