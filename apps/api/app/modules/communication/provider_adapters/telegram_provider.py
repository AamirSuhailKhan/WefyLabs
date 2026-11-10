"""
Telegram Bot API Provider Adapter
====================================
Implements CommunicationProvider for Telegram Bot API.
Handles text, photo, video, audio, document, location, sticker messages.

Credentials required (from ProviderCredential, encrypted):
  - bot_token
  - webhook_secret_token (for X-Telegram-Bot-Api-Secret-Token verification)
"""
from __future__ import annotations

import hashlib
import hmac
from typing import Any, Dict, List

from app.modules.communication.provider_adapters.base_provider import (
    CommunicationProvider, InboundMessageDTO, OutboundMessageDTO,
    ProviderResponse, ProviderDeliveryStatus, ProviderStatusEnum, DeliveryStatusEnum
)

_TG_API_BASE = "https://api.telegram.org/bot"

_SUPPORTED_TYPES = ["text", "image", "video", "audio", "voice_note", "document", "location", "sticker"]


class TelegramProvider(CommunicationProvider):
    """Telegram Bot API adapter."""

    def __init__(self, bot_token: str, webhook_secret_token: str = ""):
        self._bot_token = bot_token
        self._webhook_secret = webhook_secret_token
        self._connected = False

    @property
    def provider_name(self) -> str:
        return "telegram"

    @property
    def channel(self) -> str:
        return "telegram"

    @property
    def supported_message_types(self) -> List[str]:
        return []  # Inbound parsing exists; outbound transport is unavailable.

    @property
    def supports_typing_indicator(self) -> bool:
        return False

    @property
    def supports_media(self) -> bool:
        return False

    @property
    def supports_read_receipts(self) -> bool:
        return False  # Telegram bots can't get read receipts

    def is_configured(self) -> bool:
        return bool(self._bot_token and self._bot_token not in ("mock_bot_token", "placeholder", ""))

    async def verify_configuration(self) -> ProviderStatusEnum:
        if not self._bot_token or self._bot_token in ("mock_bot_token", "placeholder", ""):
            return ProviderStatusEnum.CONFIGURATION_REQUIRED
        return ProviderStatusEnum.DISABLED

    async def connect(self) -> None:
        if not self._bot_token:
            raise ValueError("TelegramProvider: bot_token required")
        self._connected = True

    async def disconnect(self) -> None:
        self._connected = False

    async def verify_webhook_signature(self, raw_body: bytes,
                                       headers: Dict[str, str]) -> bool:
        """Verify X-Telegram-Bot-Api-Secret-Token header."""
        if not self._webhook_secret:
            return False
        token = headers.get("x-telegram-bot-api-secret-token", "") or \
                headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        return hmac.compare_digest(token.encode("utf-8"), self._webhook_secret.encode("utf-8"))

    async def receive(self, payload: Dict[str, Any]) -> InboundMessageDTO:
        """Parse Telegram webhook update → InboundMessageDTO."""
        message = payload.get("message") or payload.get("edited_message") or {}

        chat = message.get("chat", {})
        from_user = message.get("from", {})
        msg_id = str(message.get("message_id", ""))
        chat_id = str(chat.get("id", ""))
        sender_name = " ".join(filter(None, [
            from_user.get("first_name", ""),
            from_user.get("last_name", ""),
        ])) or from_user.get("username", chat_id)

        content = ""
        msg_type = "text"
        attachments = []
        content_structured = None

        if "text" in message:
            content = message["text"]
            msg_type = "text"
        elif "photo" in message:
            photos = message["photo"]
            best = photos[-1]  # Highest resolution
            attachments = [{"provider_media_id": best["file_id"], "mime_type": "image/jpeg",
                             "file_name": "photo.jpg", "file_type": "image"}]
            content = message.get("caption", "[PHOTO]")
            msg_type = "image"
        elif "video" in message:
            vid = message["video"]
            attachments = [{"provider_media_id": vid["file_id"], "mime_type": vid.get("mime_type", "video/mp4"),
                             "file_name": vid.get("file_name", "video.mp4"), "file_type": "video"}]
            content = message.get("caption", "[VIDEO]")
            msg_type = "video"
        elif "audio" in message:
            aud = message["audio"]
            attachments = [{"provider_media_id": aud["file_id"], "mime_type": aud.get("mime_type", "audio/mpeg"),
                             "file_name": aud.get("file_name", "audio.mp3"), "file_type": "audio"}]
            content = "[AUDIO]"
            msg_type = "audio"
        elif "voice" in message:
            voice = message["voice"]
            attachments = [{"provider_media_id": voice["file_id"], "mime_type": "audio/ogg",
                             "file_name": "voice.ogg", "file_type": "voice_note"}]
            content = "[VOICE NOTE]"
            msg_type = "voice_note"
        elif "document" in message:
            doc = message["document"]
            attachments = [{"provider_media_id": doc["file_id"], "mime_type": doc.get("mime_type", "application/octet-stream"),
                             "file_name": doc.get("file_name", "document"), "file_type": "document"}]
            content = message.get("caption", "[DOCUMENT]")
            msg_type = "document"
        elif "location" in message:
            loc = message["location"]
            content = f"📍 Location: {loc['latitude']}, {loc['longitude']}"
            content_structured = loc
            msg_type = "location"
        elif "sticker" in message:
            sticker = message["sticker"]
            content = f"[STICKER: {sticker.get('emoji', '🙂')}]"
            msg_type = "sticker"
        else:
            content = "[UNSUPPORTED MESSAGE TYPE]"

        idempotency_key = hashlib.sha256(f"tg:{chat_id}:{msg_id}".encode()).hexdigest()[:64]

        return InboundMessageDTO(
            provider_name=self.provider_name,
            channel=self.channel,
            provider_message_id=msg_id,
            idempotency_key=idempotency_key,
            sender_identifier=chat_id,
            sender_name=sender_name,
            content=content,
            message_type=msg_type,
            content_structured=content_structured,
            attachments=attachments,
            raw_payload=payload,
        )

    async def send(self, message: OutboundMessageDTO) -> ProviderResponse:
        """Send message via Telegram sendMessage API."""
        from app.modules.communication.provider_adapters.live_gate import blocked_live_action
        blocked = blocked_live_action('telegram')
        if blocked is not None:
            return blocked
        return ProviderResponse(success=False, status="provider_unavailable",
                                delivery_status=DeliveryStatusEnum.PROVIDER_UNAVAILABLE,
                                error_code="PROVIDER_NOT_IMPLEMENTED", retryable=False,
                                error_message="Telegram outbound transport is not implemented.")

    async def upload_media(self, file_bytes: bytes, mime_type: str, file_name: str) -> str:
        raise NotImplementedError("Telegram media upload is not implemented")

    async def download_media(self, provider_media_id: str) -> bytes:
        raise NotImplementedError("Telegram media download is not implemented")

    async def mark_read(self, provider_message_id: str) -> None:
        pass  # Telegram bots cannot mark messages as read

    async def send_typing(self, recipient_identifier: str) -> None:
        """Send 'typing' chat action to recipient."""
        # Production: POST /sendChatAction { chat_id: ..., action: "typing" }
        pass

    async def get_delivery_status(self, provider_message_id: str) -> ProviderDeliveryStatus:
        return ProviderDeliveryStatus(provider_message_id=provider_message_id, status="unknown",
            delivery_status=DeliveryStatusEnum.UNKNOWN, error_code="DELIVERY_POLLING_UNAVAILABLE")
