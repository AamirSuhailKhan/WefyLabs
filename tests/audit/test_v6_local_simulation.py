"""Real PG demo membership and explicit simulation flags; no external adapter calls."""
import unittest
from unittest.mock import patch

from sqlalchemy.ext.asyncio import async_sessionmaker
from v6_fixtures import TenantFixture
from app.config import settings
from app.models.organization import Organization
from app.modules.communication.channel_manager.manager import ChannelManager
from app.modules.communication.provider_adapters.local_simulation_provider import LocalSimulationProvider
from app.modules.communication.provider_adapters.base_provider import DeliveryStatusEnum, OutboundMessageDTO


class LocalSimulationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.org=await self.f.db.get(Organization,self.f.org_a);self.org.is_demo=True;await self.f.db.commit()
        self.provider=LocalSimulationProvider(async_sessionmaker(self.f.engine,expire_on_commit=False))
        for name,value in [('LOCAL_SIMULATION_ENABLED',True),('LOCAL_SIMULATION_ORGANIZATION_ID',str(self.f.org_a))]:
            item=patch.object(settings,name,value);item.start();self.addCleanup(item.stop)
        self.message=OutboundMessageDTO(message_id='synthetic',organization_id=str(self.f.org_a),channel='email',
            recipient_identifier='synthetic@example.invalid',content='Synthetic only',idempotency_key='synthetic-key')

    async def test_explicit_demo_acceptance_is_idempotent_and_never_delivery(self):
        a=await self.provider.send(self.message);b=await self.provider.send(self.message)
        self.assertTrue(a.success)
        self.assertEqual(a.delivery_status,DeliveryStatusEnum.ACCEPTED)
        self.assertTrue(a.provider_message_id.startswith('SIM-'))
        self.assertEqual(a.provider_message_id,b.provider_message_id)
        self.assertEqual(a.raw_response['external_network_calls'],0)

    async def test_real_recipient_foreign_tenant_and_non_demo_organization_are_blocked(self):
        for changes in [{'recipient_identifier':'synthetic@example.com'}, {'organization_id':str(self.f.org_b)}]:
            original={key:getattr(self.message,key) for key in changes}
            for key,value in changes.items():setattr(self.message,key,value)
            result=await self.provider.send(self.message);self.assertFalse(result.success)
            for key,value in original.items():setattr(self.message,key,value)
        self.org.is_demo=False;await self.f.db.commit()
        self.assertFalse((await self.provider.send(self.message)).success)

    async def test_flag_off_or_production_cannot_simulate_a_live_outcome(self):
        for name,value in [('LOCAL_SIMULATION_ENABLED',False),('ENV','production')]:
            with patch.object(settings,name,value):
                result=await self.provider.send(self.message)
                self.assertFalse(result.success)

    def test_explicit_unknown_provider_never_falls_back_to_simulation(self):
        manager=ChannelManager();manager.register(self.provider)
        with self.assertRaises(ValueError):manager.get_provider('email','missing-live-provider')

    async def test_readiness_describes_selected_default_provider_instead_of_first_registered(self):
        from app.modules.communication.provider_adapters.email_smtp_provider import EmailSMTPProvider
        from app.modules.communication.channels import Channel,ChannelStatusService,ChannelEnablementState
        manager=ChannelManager();manager.register(EmailSMTPProvider())
        manager.register(self.provider)
        with patch.object(settings,'LIVE_EXTERNAL_ACTIONS_ENABLED',False):
            status=await ChannelStatusService(manager).get_status(Channel.EMAIL)
        self.assertEqual(status.provider_name,'local_simulation')
        self.assertEqual(status.state,ChannelEnablementState.ENABLED)
