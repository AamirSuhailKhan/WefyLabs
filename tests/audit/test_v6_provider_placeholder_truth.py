"""Offline placeholder health and actual synthetic PG registry selection."""
import unittest
import uuid

from sqlalchemy import func, select

from v6_fixtures import TenantFixture
from app.models.global_models import ProviderConfiguration, ProviderHealth
from app.modules.global_.providers.provider_registry import (
    PAYMENT_ADAPTERS, WHATSAPP_ADAPTERS, ProviderRegistry,
)


class PlaceholderHealthTests(unittest.IsolatedAsyncioTestCase):
    def adapters(self):
        classes=[*PAYMENT_ADAPTERS.values(),*WHATSAPP_ADAPTERS.values()]
        self.assertEqual(len(classes),5)
        return [cls({'fixture':'SYNTHETIC_CONFIG_PRIVATE_SENTINEL'},
            'SYNTHETIC_SECRET_REFERENCE_ONLY') for cls in classes]

    async def test_unimplemented_adapters_cannot_claim_provider_health(self):
        for adapter in self.adapters():
            health=await adapter.health_check()
            with self.subTest(provider=adapter.provider_code,field='is_healthy'):
                self.assertFalse(health.is_healthy)
            with self.subTest(provider=adapter.provider_code,field='status'):
                self.assertEqual(health.status,'UNKNOWN')
            self.assertIsNone(health.latency_ms)

    async def test_health_does_not_echo_configuration_or_secret_reference(self):
        for adapter in self.adapters():
            health=await adapter.health_check()
            with self.subTest(provider=adapter.provider_code):
                self.assertNotIn('SYNTHETIC_CONFIG_PRIVATE_SENTINEL',str(health))
                self.assertNotIn('SYNTHETIC_SECRET_REFERENCE_ONLY',str(health))


class PlaceholderRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        for org in [self.f.org_a,self.f.org_b]:
            for kind,mapping in [('PAYMENT',PAYMENT_ADAPTERS),('WHATSAPP',WHATSAPP_ADAPTERS)]:
                for priority,code in enumerate(mapping,1):
                    self.f.db.add(ProviderConfiguration(id=uuid.uuid4(),organization_id=org,
                        provider_type=kind,provider_code=code,priority=priority,is_active=True,
                        config_json={'fixture':True},secret_ref='SYNTHETIC_REFERENCE_ONLY'))
        await self.f.db.commit()

    async def unchanged(self):
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(ProviderConfiguration)),10)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(ProviderHealth)),0)
        rows=(await self.f.db.scalars(select(ProviderConfiguration))).all()
        self.assertTrue(all(row.is_active and row.config_json=={'fixture':True}
            and row.secret_ref=='SYNTHETIC_REFERENCE_ONLY' for row in rows))

    async def test_active_payment_configuration_cannot_activate_placeholder_transport(self):
        adapter=await ProviderRegistry(self.f.db).get_payment_adapter(str(self.f.org_a))
        self.assertIsNone(adapter)
        await self.unchanged()

    async def test_active_whatsapp_configuration_cannot_activate_placeholder_transport(self):
        adapter=await ProviderRegistry(self.f.db).get_whatsapp_adapter(str(self.f.org_a))
        self.assertIsNone(adapter)
        await self.unchanged()
