"""Default-off gate at the actual external transport boundary."""
from app.config import settings
from app.modules.communication.provider_adapters.base_provider import DeliveryStatusEnum, ProviderResponse


def blocked_live_action(channel=None):
    if not settings.LIVE_EXTERNAL_ACTIONS_ENABLED:
        return ProviderResponse(success=False, status="blocked", delivery_status=DeliveryStatusEnum.BLOCKED,
            error_code="LIVE_EXTERNAL_ACTIONS_DISABLED", error_message="Live external actions are disabled.",
            retryable=False)
    if channel and not getattr(settings, str(channel).upper()+'_ENABLED', False):
        return ProviderResponse(success=False, status='blocked', delivery_status=DeliveryStatusEnum.BLOCKED,
            error_code='CHANNEL_DISABLED', error_message='This channel is disabled.', retryable=False)
    return None
