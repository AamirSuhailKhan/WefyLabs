from typing import Dict, Any, Optional, List
from app.core.domain.communication.entities import ChannelType
from app.core.domain.communication.ports import IChannelAdapter

class WhatsAppAdapter(IChannelAdapter):
    """WhatsApp Messaging Adapter (Meta Cloud API & 360dialog)."""
    @property
    def channel_type(self) -> ChannelType:
        return ChannelType.WHATSAPP

    async def send_message(
        self,
        recipient_identifier: str,
        content: str,
        attachments: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        # Outbound WhatsApp payload
        return {"status": "unavailable", "error_code": "CANONICAL_CONTACT_REQUIRED",
                "message_id": None, "provider_called": False}

class EmailAdapter(IChannelAdapter):
    """Omnichannel Email Adapter (SMTP / SendGrid / AWS SES)."""
    @property
    def channel_type(self) -> ChannelType:
        return ChannelType.EMAIL

    async def send_message(
        self,
        recipient_identifier: str,
        content: str,
        attachments: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        return {"status": "unavailable", "error_code": "CANONICAL_CONTACT_REQUIRED",
                "message_id": None, "provider_called": False}

class SMSAdapter(IChannelAdapter):
    """SMS Messaging Adapter (Twilio / Infobip)."""
    @property
    def channel_type(self) -> ChannelType:
        return ChannelType.SMS

    async def send_message(
        self,
        recipient_identifier: str,
        content: str,
        attachments: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        return {"status": "unavailable", "error_code": "CANONICAL_CONTACT_REQUIRED",
                "message_id": None, "provider_called": False}

class VoiceCallAdapter(IChannelAdapter):
    """Twilio Voice / WebRTC Call Adapter."""
    @property
    def channel_type(self) -> ChannelType:
        return ChannelType.CALL

    async def send_message(
        self,
        recipient_identifier: str,
        content: str,
        attachments: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        return {"status": "unavailable", "error_code": "CANONICAL_CONTACT_REQUIRED",
                "message_id": None, "provider_called": False}

class ChannelAdapterFactory:
    """Factory resolving the target channel adapter dynamically."""
    _adapters: Dict[ChannelType, IChannelAdapter] = {
        ChannelType.WHATSAPP: WhatsAppAdapter(),
        ChannelType.EMAIL: EmailAdapter(),
        ChannelType.SMS: SMSAdapter(),
        ChannelType.CALL: VoiceCallAdapter(),
    }

    @classmethod
    def get_adapter(cls, channel: ChannelType) -> IChannelAdapter:
        return cls._adapters.get(channel, cls._adapters[ChannelType.WHATSAPP])
