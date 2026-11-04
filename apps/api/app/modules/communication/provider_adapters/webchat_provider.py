"""
Part 21.6 — WebChat / In-App Provider Adapter
===============================================
Implements CommunicationProvider for real-time web chat via WebSocket / In-App messaging.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
import uuid
from typing import Any, Dict, List, Optional, Set

from app.modules.communication.provider_adapters.base_provider import (
    CommunicationProvider,
    CommunicationCapabilities,
    DeliveryStatusEnum,
    InboundMessageDTO,
    OutboundMessageDTO,
    ProviderDeliveryStatus,
    ProviderResponse,
    ProviderStatusEnum,
)

_active_sessions: Dict[str, Any] = {}
_SUPPORTED_TYPES = ["text"]
_sent_message_ids: Set[str] = set()


class WebChatProvider(CommunicationProvider):
    """
    WebChat provider for in-browser chat widget / In-App messages.
    """

    def __init__(self, widget_secret: str = ""):
        self._widget_secret = widget_secret
        self._connected = False

    @property
    def provider_name(self) -> str:
        return "webchat"

    @property
    def channel(self) -> str:
        return "webchat"

    @property
    def supported_message_types(self) -> List[str]:
        return _SUPPORTED_TYPES

    @property
    def supports_typing_indicator(self) -> bool:
        return False

    @property
    def supports_read_receipts(self) -> bool:
        return False

    def capabilities(self) -> CommunicationCapabilities:
        return CommunicationCapabilities(
            supports_text=True,
            supports_templates=False,
            supports_media=False,
            supports_typing_indicator=False,
            supports_read_receipts=False,
            supports_webhooks=True,
            max_text_length=10000,
        )

    async def verify_configuration(self) -> ProviderStatusEnum:
        return ProviderStatusEnum.READY

    async def connect(self) -> None:
        self._connected = True

    async def disconnect(self) -> None:
        self._connected = False
        _active_sessions.clear()

    async def verify_webhook_signature(self, raw_body: bytes, headers: Dict[str, str]) -> bool:
        if not self._widget_secret:
            return False
        token = headers.get("x-widget-secret", "")
        return hmac.compare_digest(token, self._widget_secret)

    async def receive(self, payload: Dict[str, Any]) -> InboundMessageDTO:
        session_id = payload.get("session_id", str(uuid.uuid4()))
        sender_name = payload.get("sender_name", "Visitor")
        content = payload.get("content", "")
        msg_type = payload.get("message_type", "text")
        msg_id = payload.get("message_id", str(uuid.uuid4()))


        attachments = []
        if payload.get("attachment"):
            att = payload["attachment"]
            attachments = [{
                "provider_media_id": att.get("id", ""),
                "mime_type": att.get("mime_type", "application/octet-stream"),
                "file_name": att.get("file_name", "attachment"),
                "file_type": att.get("file_type", "document"),
            }]

        idempotency_key = hashlib.sha256(f"wc:{session_id}:{msg_id}".encode()).hexdigest()[:64]

        return InboundMessageDTO(
            provider_name=self.provider_name,
            channel=self.channel,
            provider_message_id=msg_id,
            idempotency_key=idempotency_key,
            sender_identifier=session_id,
            sender_name=sender_name,
            content=content,
            message_type=msg_type,
            attachments=attachments,
            raw_payload=payload,
            organization_id=payload.get("organization_id"),
        )

    async def send(self, message: OutboundMessageDTO) -> ProviderResponse:
        sessions = []
        for identifier in {message.conversation_id, message.recipient_identifier}:
            state = _active_sessions.get((str(message.organization_id), str(identifier)))
            if state:
                sessions.extend(state["connections"])
        sessions = list(set(sessions))
        if not sessions:
            return ProviderResponse(success=False, status="failed", delivery_status=DeliveryStatusEnum.PROVIDER_UNAVAILABLE,
                                    error_code="WEBCHAT_SESSION_OFFLINE", error_message="No connected session in this organization", retryable=True)
        message_id = "inapp_" + message.message_id
        payload = {"type": "message", "message_id": message_id, "conversation_id": message.conversation_id,
                   "content": message.content, "timestamp": time.time()}
        async def deliver(connection):
            try:
                await asyncio.wait_for(connection.send_json(payload), timeout=3)
                return True
            except Exception:
                return False
        delivered = await asyncio.gather(*(deliver(connection) for connection in sessions))
        if not any(delivered):
            return ProviderResponse(success=False, status="failed", delivery_status=DeliveryStatusEnum.PROVIDER_UNAVAILABLE,
                                    error_code="WEBCHAT_DELIVERY_FAILED", error_message="Connected sessions could not receive the message", retryable=True)
        if len(_sent_message_ids) >= 4096:
            _sent_message_ids.pop()
        _sent_message_ids.add(message_id)
        return ProviderResponse(success=True, provider_message_id=message_id, status="sent", delivery_status=DeliveryStatusEnum.SENT)

    async def upload_media(self, file_bytes: bytes, mime_type: str, file_name: str) -> str:
        raise ValueError("Web chat media requires authorized document storage")

    async def download_media(self, provider_media_id: str) -> bytes:
        raise ValueError("Use the authorized document download endpoint")

    async def mark_read(self, provider_message_id: str) -> None:
        raise NotImplementedError("Web chat read receipts are not supported")

    async def send_typing(self, recipient_identifier: str) -> None:
        raise NotImplementedError("Web chat typing notifications are not supported")

    async def get_delivery_status(self, provider_message_id: str) -> ProviderDeliveryStatus:
        state = DeliveryStatusEnum.SENT if provider_message_id in _sent_message_ids else DeliveryStatusEnum.UNKNOWN
        return ProviderDeliveryStatus(provider_message_id=provider_message_id, status=state.value.lower(), delivery_status=state)

    @classmethod
    def register_session(cls, session_id: str, connection: Any, organization_id: str) -> None:
        key = (str(organization_id), str(session_id))
        state = _active_sessions.setdefault(key, {"connections": set(), "connected_at": time.time()})
        state["connections"].add(connection)

    @classmethod
    def unregister_session(cls, session_id: str, organization_id: str, connection=None) -> None:
        key = (str(organization_id), str(session_id))
        state = _active_sessions.get(key)
        if state and connection is not None:
            state["connections"].discard(connection)
            if state["connections"]:
                return
        _active_sessions.pop(key, None)

    @classmethod
    def get_active_session_count(cls) -> int:
        return sum(len(state["connections"]) for state in _active_sessions.values())
