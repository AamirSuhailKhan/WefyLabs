"""Atomic multi-limit operation budgets; synthetic units are not vendor tariffs."""
import asyncio
import hashlib
import unittest
import uuid
from datetime import UTC,datetime,timedelta

from sqlalchemy import func,select
from sqlalchemy.ext.asyncio import async_sessionmaker
from v6_fixtures import POSTGRES,TenantFixture
from app.models.billing_models import EntitlementGrant,EntitlementReservation,EntitlementConsumption
from app.modules.billing.services.entitlement_service import EntitlementService,EntitlementExceededError

FP=hashlib.sha256(b'Synthetic operation; no provider request or price').hexdigest()


@unittest.skipUnless(POSTGRES,'Bundle concurrency requires actual PostgreSQL')
class QuotaBundleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.quantities={'synthetic_call_attempts':1,'synthetic_cost_units':10}
        now=datetime.now(UTC)
        for key,limit in self.quantities.items():
            self.f.db.add(EntitlementGrant(organization_id=self.f.org_a,entitlement_key=key,limit_value=limit,
                valid_from=now-timedelta(minutes=1),valid_to=now+timedelta(hours=1),source='SYNTHETIC_BUNDLE_TEST'))
        await self.f.db.commit()
        self.service=EntitlementService(self.f.db)
        self.reference='synthetic-operation-'+uuid.uuid4().hex

    def kwargs(self,**changes):
        values={'quantities':self.quantities,'action_reference':self.reference,'request_fingerprint':FP}
        values.update(changes);return values

    async def reserve(self,**changes):
        return await self.service.reserve_bundle(self.f.org_a,**self.kwargs(**changes))

    async def claim(self,**changes):
        return await self.service.claim_bundle(self.f.org_a,**self.kwargs(**changes))

    async def test_bundle_reserve_replay_and_changed_manifest_are_bound(self):
        first=await self.reserve();again=await self.reserve()
        self.assertEqual(set(first),set(self.quantities))
        for key in first:
            self.assertEqual(first[key].id,again[key].id)
            self.assertEqual(first[key].expires_at,again[key].expires_at)
        with self.assertRaises(ValueError):
            await self.reserve(quantities=dict(self.quantities,synthetic_cost_units=5))

    async def test_missing_second_allowance_rolls_back_first_hold(self):
        grant=await self.f.db.scalar(select(EntitlementGrant).where(
            EntitlementGrant.organization_id==self.f.org_a,EntitlementGrant.entitlement_key=='synthetic_cost_units'))
        grant.valid_to=datetime.now(UTC)-timedelta(seconds=1);await self.f.db.commit()
        with self.assertRaises((ValueError,EntitlementExceededError)):await self.reserve()
        count=await self.f.db.scalar(select(func.count()).select_from(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a))
        self.assertEqual(count,0)

    async def test_two_connections_reserve_all_limits_for_exactly_one_operation(self):
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async def attempt(index):
            async with factory() as db:
                try:
                    result=await EntitlementService(db).reserve_bundle(self.f.org_a,
                        **self.kwargs(action_reference=self.reference+str(index)))
                    self.assertEqual(len(result),2);return 'RESERVED'
                except EntitlementExceededError:return 'DENIED'
        self.assertCountEqual(await asyncio.gather(attempt(1),attempt(2)),['RESERVED','DENIED'])
        count=await self.f.db.scalar(select(func.count()).select_from(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a))
        self.assertEqual(count,2)

    async def test_one_bundle_handoff_winner_and_omitted_limit_is_denied(self):
        await self.reserve()
        with self.assertRaises(ValueError):await self.claim(quantities={'synthetic_call_attempts':1})
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async def claim():
            async with factory() as db:
                rows=await EntitlementService(db).claim_bundle(self.f.org_a,**self.kwargs())
                flags={row.newly_submitted for row in rows.values()}
                self.assertEqual(len(flags),1)
                return flags.pop()
        self.assertCountEqual(await asyncio.gather(claim(),claim()),[True,False])

    async def test_known_attempt_and_unknown_cost_settle_without_refunding_cost_hold(self):
        await self.reserve();await self.claim()
        result=await self.service.settle_bundle(self.f.org_a,**self.kwargs(),
            actual_quantities={'synthetic_call_attempts':1,'synthetic_cost_units':None})
        self.assertEqual(result['synthetic_call_attempts'].status,'COMMITTED')
        self.assertEqual(result['synthetic_cost_units'].status,'UNKNOWN')
        cost=await self.service.check_entitlement(self.f.org_a,'synthetic_cost_units',1)
        self.assertEqual(cost.reserved_usage,10)
        self.assertFalse(cost.allowed)
        await self.service.settle_bundle(self.f.org_a,**self.kwargs(),
            actual_quantities={'synthetic_call_attempts':1,'synthetic_cost_units':7})
        await self.service.settle_bundle(self.f.org_a,**self.kwargs(),
            actual_quantities={'synthetic_call_attempts':1,'synthetic_cost_units':7})
        count=await self.f.db.scalar(select(func.count()).select_from(EntitlementConsumption).where(
            EntitlementConsumption.organization_id==self.f.org_a))
        self.assertEqual(count,2)

    async def test_over_bound_settlement_rolls_back_all_known_usage(self):
        await self.reserve();await self.claim()
        with self.assertRaises(ValueError):
            await self.service.settle_bundle(self.f.org_a,**self.kwargs(),
                actual_quantities={'synthetic_call_attempts':1,'synthetic_cost_units':11})
        count=await self.f.db.scalar(select(func.count()).select_from(EntitlementConsumption).where(
            EntitlementConsumption.organization_id==self.f.org_a))
        self.assertEqual(count,0)
        rows=(await self.f.db.scalars(select(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a))).all()
        self.assertEqual({row.status for row in rows},{'SUBMITTED'})

    async def test_release_only_unused_bundle_and_foreign_workspace_cannot_claim(self):
        await self.reserve()
        with self.assertRaises(ValueError):await self.service.claim_bundle(self.f.org_b,**self.kwargs())
        result=await self.service.release_bundle(self.f.org_a,**self.kwargs(),reason='KNOWN_UNUSED_LOCAL_OPERATION')
        self.assertEqual({row.status for row in result.values()},{'RELEASED'})
        with self.assertRaises(ValueError):await self.claim()
        await self.reserve(action_reference=self.reference+'-second')
        await self.claim(action_reference=self.reference+'-second')
        with self.assertRaises(ValueError):
            await self.service.release_bundle(self.f.org_a,**self.kwargs(action_reference=self.reference+'-second'),
                reason='CANNOT_REFUND_A_SUBMITTED_OPERATION')

    async def test_invalid_quantities_or_missing_manifest_never_create_partial_holds(self):
        for quantities in ({},{'synthetic_call_attempts':True},{'synthetic_call_attempts':-1}):
            with self.subTest(quantities=quantities),self.assertRaises(ValueError):
                await self.reserve(quantities=quantities)
        count=await self.f.db.scalar(select(func.count()).select_from(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a))
        self.assertEqual(count,0)

    async def test_one_expired_component_prevents_every_handoff(self):
        await self.reserve()
        row=await self.f.db.scalar(select(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a,
            EntitlementReservation.entitlement_key=='synthetic_call_attempts'))
        now=datetime.now(UTC);row.created_at=now-timedelta(minutes=10);row.expires_at=now-timedelta(seconds=1)
        await self.f.db.commit()
        with self.assertRaises(ValueError):await self.claim()
        rows=(await self.f.db.scalars(select(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a))).all()
        self.assertTrue(all(row.submitted_at is None for row in rows))

    async def test_revoked_second_limit_prevents_all_claims(self):
        await self.reserve()
        grant=await self.f.db.scalar(select(EntitlementGrant).where(
            EntitlementGrant.organization_id==self.f.org_a,
            EntitlementGrant.entitlement_key=='synthetic_cost_units'))
        grant.valid_to=datetime.now(UTC)-timedelta(seconds=1);await self.f.db.commit()
        with self.assertRaises(EntitlementExceededError):await self.claim()
        rows=(await self.f.db.scalars(select(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a))).all()
        self.assertEqual({row.status for row in rows},{'RESERVED'})

    async def test_partial_or_boolean_settlement_cannot_release_a_limit(self):
        await self.reserve();await self.claim()
        for actual in ({'synthetic_call_attempts':1},
            {'synthetic_call_attempts':True,'synthetic_cost_units':0}):
            with self.subTest(actual=actual),self.assertRaises(ValueError):
                await self.service.settle_bundle(self.f.org_a,**self.kwargs(),actual_quantities=actual)
        rows=(await self.f.db.scalars(select(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a))).all()
        self.assertEqual({row.status for row in rows},{'SUBMITTED'})
