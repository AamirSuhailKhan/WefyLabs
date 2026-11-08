from abc import ABC, abstractmethod
from typing import Optional, Dict, Any


class NotificationPayload:
    def __init__(
        self,
        recipient_id: str,
        title: str,
        body: Optional[str] = None,
        channel: str = "in_app",
        category: str = "system",
        action_url: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.recipient_id = recipient_id
        self.title = title
        self.body = body
        self.channel = channel
        self.category = category
        self.action_url = action_url
        self.metadata = metadata or {}


class INotificationChannel(ABC):
    """
    Abstract base for all notification delivery channels.
    Each channel (Email, WhatsApp, In-App, Telegram, SMS) implements this interface.
    """
    channel_name: str = "base"

    @abstractmethod
    async def send(self, payload: NotificationPayload) -> bool:
        """Send a notification. Returns True on success, False on failure."""
        pass


class InAppChannelAdapter(INotificationChannel):
    """In-App notification stored in DB and served via polling/WebSocket."""
    channel_name = "in_app"

    def __init__(self, db=None):
        self.db = db

    async def send(self, payload: NotificationPayload) -> bool:
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"[NOTIFY: in_app] → {payload.recipient_id}: {payload.title}")
        # Actual DB write handled by NotificationService.create_in_app()
        return True


class EmailChannelAdapter(INotificationChannel):
    """Email notification dispatch via SMTP or transactional email provider."""
    channel_name = "email"

    async def send(self, payload: NotificationPayload) -> bool:
        # This generic notification interface has no persisted contact, tenant
        # actor, consent or approval context. External dispatch is unavailable;
        # customer outreach uses CommunicationHub and account security its own queue.
        return False


class WhatsAppChannelAdapter(INotificationChannel):
    """WhatsApp Cloud API notification dispatch."""
    channel_name = "whatsapp"

    async def send(self, payload: NotificationPayload) -> bool:
        # This generic notification interface has no persisted contact, tenant
        # actor, consent or approval context. External dispatch is unavailable;
        # customer outreach uses CommunicationHub and account security its own queue.
        return False


class TelegramChannelAdapter(INotificationChannel):
    """Telegram Bot API notification dispatch."""
    channel_name = "telegram"

    async def send(self, payload: NotificationPayload) -> bool:
        # This generic notification interface has no persisted contact, tenant
        # actor, consent or approval context. External dispatch is unavailable;
        # customer outreach uses CommunicationHub and account security its own queue.
        return False


class SMSChannelAdapter(INotificationChannel):
    """SMS notification via Twilio or custom provider."""
    channel_name = "sms"

    async def send(self, payload: NotificationPayload) -> bool:
        # This generic notification interface has no persisted contact, tenant
        # actor, consent or approval context. External dispatch is unavailable;
        # customer outreach uses CommunicationHub and account security its own queue.
        return False
