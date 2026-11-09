"""Real PostgreSQL quota consumption: independent connections, no payment calls."""
import asyncio
import unittest
from datetime import UTC,datetime,timedelta
from unittest.mock import patch

from sqlalchemy import func,select
from sqlalchemy.ext.asyncio import async_sessionmaker

from v6_fixtures import POSTGRES,TenantFixture
from app.models.billing_models import EntitlementConsumption,EntitlementGrant
from app.modules.billing.services.entitlement_service import EntitlementService,EntitlementExceededError


class EntitlementBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.key='synthetic_quota'
        self.grant=EntitlementGrant(organization_id=self.f.org_a,entitlement_key=self.key,limit_value=2,
            valid_from=datetime.now(UTC)-timedelta(minutes=1),valid_to=datetime.now(UTC)+timedelta(hours=1),
            source='SYNTHETIC_LOCAL_TEST')
        self.f.db.add(self.grant);await self.f.db.commit()

    async def usage(self):
        return await self.f.db.scalar(select(func.coalesce(func.sum(EntitlementConsumption.quantity),0)).where(
            EntitlementConsumption.organization_id == self.f.org_a,EntitlementConsumption.entitlement_key == self.key))

    async def test_repeated_action_reference_consumes_once_and_changed_quantity_is_rejected(self):
        service=EntitlementService(self.f.db)
        for _ in range(2):
            await service.consume_entitlement(self.f.org_a,self.key,1,action_reference='synthetic-same-action')
        self.assertEqual(await self.usage(),1)
        with self.assertRaises(ValueError):
            await service.consume_entitlement(self.f.org_a,self.key,2,action_reference='synthetic-same-action')
        self.assertEqual(await self.usage(),1)

    async def test_negative_zero_and_boolean_consumption_cannot_create_quota_credit(self):
        for quantity in [-1,0,True]:
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValueError):
                    await EntitlementService(self.f.db).consume_entitlement(self.f.org_a,self.key,quantity)
        self.assertEqual(await self.usage(),0)

    async def test_foreign_and_expired_grants_cannot_authorize_consumption(self):
        with self.assertRaises(EntitlementExceededError):
            await EntitlementService(self.f.db).consume_entitlement(self.f.org_b,self.key,1)
        self.grant.valid_to=datetime.now(UTC)-timedelta(seconds=1);await self.f.db.commit()
        with self.assertRaises(EntitlementExceededError):
            await EntitlementService(self.f.db).consume_entitlement(self.f.org_a,self.key,1)
        self.assertEqual(await self.usage(),0)

    @unittest.skipUnless(POSTGRES,'Independent connection locking requires real PostgreSQL')
    async def test_two_connections_competing_for_last_quota_have_one_winner(self):
        self.grant.limit_value=1;await self.f.db.commit()
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        original=EntitlementService.check_entitlement
        async def widen_check_to_write_gap(service,*args,**kwargs):
            result=await original(service,*args,**kwargs)
            if result.allowed:await asyncio.sleep(.15)
            return result
        async def consume(index):
            async with factory() as db:
                try:
                    await EntitlementService(db).consume_entitlement(self.f.org_a,self.key,1,action_reference=f'synthetic-race-{index}')
                    return 'consumed'
                except EntitlementExceededError:
                    await db.rollback();return 'blocked'
        with patch.object(EntitlementService,'check_entitlement',new=widen_check_to_write_gap):
            results=await asyncio.gather(consume(1),consume(2))
        self.assertCountEqual(results,['consumed','blocked'])
        self.assertEqual(await self.usage(),1)
