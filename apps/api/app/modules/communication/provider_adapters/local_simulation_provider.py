"""Explicit test-only, tenant-bound transport with zero external I/O.

Never a fallback for a failed live provider. Only a designated demo organization
and reserved synthetic recipients can receive simulated ACCEPTED outcomes.
"""
import hashlib
import uuid

from sqlalchemy import select
from app.config import settings
from app.models.organization import Organization
from app.modules.communication.provider_adapters.base_provider import (
    CommunicationProvider, CommunicationCapabilities, DeliveryStatusEnum, ProviderResponse, ProviderStatusEnum,
)


def local_simulation_enabled(organization_id=None):
    enabled=settings.ENV.lower() in {'testing','test'} and settings.LOCAL_SIMULATION_ENABLED
    configured=settings.LOCAL_SIMULATION_ORGANIZATION_ID
    try:
        selected=str(uuid.UUID(configured)) if configured else None
    except (ValueError,TypeError):
        return False
    return bool(enabled and selected and (organization_id is None or str(organization_id) == selected))


class LocalSimulationProvider(CommunicationProvider):
    provider_name='local_simulation'
    channel='email'
    supported_message_types=['text']
    supports_media=False

    def __init__(self,session_factory=None):
        self.session_factory=session_factory

    def capabilities(self):
        return CommunicationCapabilities(supports_text=True,supports_media=False,supports_templates=False,
            supports_webhooks=False,supports_read_receipts=False,supports_typing_indicator=False)

    async def verify_configuration(self):
        return ProviderStatusEnum.READY if local_simulation_enabled() else ProviderStatusEnum.DISABLED

    async def connect(self):
        return None

    async def disconnect(self):
        return None

    async def send(self,message):
        recipient=(message.recipient_identifier or '').lower()
        if not local_simulation_enabled(message.organization_id) or not recipient.endswith('.invalid') or \
           '@' not in recipient or message.template_id or message.channel != 'email':
            return ProviderResponse(success=False,delivery_status=DeliveryStatusEnum.BLOCKED,
                error_code='LOCAL_SIMULATION_SCOPE_REQUIRED',retryable=False)
        if self.session_factory is None:
            from app.database import AsyncSessionLocal
            factory=AsyncSessionLocal
        else:
            factory=self.session_factory
        async with factory() as db:
            demo=await db.scalar(select(Organization.is_demo).where(Organization.id == uuid.UUID(message.organization_id),
                Organization.deleted_at.is_(None)))
        if demo is not True:
            return ProviderResponse(success=False,delivery_status=DeliveryStatusEnum.BLOCKED,
                error_code='DEMO_ORGANIZATION_REQUIRED',retryable=False)
        key=message.idempotency_key
        if not key:
            return ProviderResponse(success=False,delivery_status=DeliveryStatusEnum.BLOCKED,error_code='IDEMPOTENCY_REQUIRED')
        return ProviderResponse(success=True,provider_message_id='SIM-'+hashlib.sha256(
            (message.organization_id+':'+key).encode()).hexdigest(),delivery_status=DeliveryStatusEnum.ACCEPTED,
            raw_response={'simulation':True,'external_network_calls':0,'delivery_confirmed':False})

    async def receive(self,payload):
        raise NotImplementedError('Simulation has no inbound webhook; synthetic replies require explicit local fixtures.')

    async def verify_webhook_signature(self,raw_body,headers):
        return False

    async def upload_media(self,*args,**kwargs):
        raise NotImplementedError('Simulation has no media transport.')

    async def download_media(self,*args,**kwargs):
        raise NotImplementedError('Simulation has no media transport.')

    async def mark_read(self,*args,**kwargs):
        raise NotImplementedError('Simulation cannot create read receipts.')

    async def send_typing(self,*args,**kwargs):
        raise NotImplementedError('Simulation has no recipient connection.')

    async def get_delivery_status(self,*args,**kwargs):
        raise NotImplementedError('Simulation does not establish sent or delivered status.')
