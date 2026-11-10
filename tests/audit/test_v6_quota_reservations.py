"""Durable bounded holds, one handoff, settlement and uncertain-outcome capacity."""
import asyncio
import hashlib
import unittest
import uuid
from datetime import datetime,timedelta,timezone
from decimal import Decimal

from sqlalchemy import func,select
from sqlalchemy.ext.asyncio import async_sessionmaker
from v6_fixtures import POSTGRES,TenantFixture
from app.models.billing_models import EntitlementConsumption,EntitlementGrant
from app.modules.billing.services.entitlement_service import EntitlementService,EntitlementExceededError

FINGERPRINT=hashlib.sha256(b'Synthetic quota operation; no provider call').hexdigest()


class QuotaReservationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.key='synthetic_reserved_units'
        self.grant=EntitlementGrant(organization_id=self.f.org_a,entitlement_key=self.key,limit_value=2,
            valid_from=datetime.now(timezone.utc)-timedelta(minutes=1),
            valid_to=datetime.now(timezone.utc)+timedelta(hours=1),source='SYNTHETIC_LOCAL_TEST')
        self.f.db.add(self.grant);await self.f.db.commit()
        self.service=EntitlementService(self.f.db)

    async def reserve(self,reference='synthetic-action',quantity=1,**overrides):
        values={'action_reference':reference,'request_fingerprint':FINGERPRINT,'ttl_seconds':300}
        values.update(overrides)
        return await self.service.reserve_entitlement(self.f.org_a,self.key,quantity,**values)

    async def usage(self):
        return await self.f.db.scalar(select(func.coalesce(func.sum(EntitlementConsumption.quantity),0)).where(
            EntitlementConsumption.organization_id==self.f.org_a,EntitlementConsumption.entitlement_key==self.key))

    async def subscription_window(self):
        from app.models.billing_models import BillingAccount,BillingPeriod,CanonicalSubscription,Plan,PlanVersion
        now=datetime.now(timezone.utc)
        account=BillingAccount(organization_id=self.f.org_a,billing_email='synthetic@example.invalid',provider='local_simulation')
        plan=Plan(code='reservation-'+uuid.uuid4().hex,name='Synthetic reservation period')
        self.f.db.add_all([account,plan]);await self.f.db.flush()
        version=PlanVersion(plan_id=plan.id,price=Decimal('1.00'),currency='INR')
        self.f.db.add(version);await self.f.db.flush()
        sub=CanonicalSubscription(organization_id=self.f.org_a,billing_account_id=account.id,plan_version_id=version.id,
            status='ACTIVE',current_period_start=now-timedelta(days=1),current_period_end=now+timedelta(days=1))
        self.f.db.add(sub);await self.f.db.flush()
        period=BillingPeriod(organization_id=self.f.org_a,subscription_id=sub.id,
            period_start=sub.current_period_start,period_end=sub.current_period_end,status='OPEN')
        self.f.db.add(period);await self.f.db.commit();return sub,period

    async def renew(self,sub,period):
        from app.models.billing_models import BillingPeriod
        period.status='CLOSED';sub.current_period_start=datetime.now(timezone.utc)-timedelta(seconds=1)
        sub.current_period_end=datetime.now(timezone.utc)+timedelta(days=30)
        new=BillingPeriod(organization_id=self.f.org_a,subscription_id=sub.id,
            period_start=sub.current_period_start,period_end=sub.current_period_end,status='OPEN')
        self.f.db.add(new);await self.f.db.commit();return new

    async def test_reserved_capacity_blocks_both_new_holds_and_direct_consumption(self):
        hold=await self.reserve(quantity=2)
        self.assertEqual(hold.status,'RESERVED');self.assertEqual(await self.usage(),0)
        check=await self.service.check_entitlement(self.f.org_a,self.key,0)
        self.assertEqual((check.current_usage,check.reserved_usage,check.remaining),(0,2,0))
        for operation in [lambda:self.reserve('second-action'),
                          lambda:self.service.consume_entitlement(self.f.org_a,self.key,1,action_reference='direct-bypass')]:
            with self.assertRaises(EntitlementExceededError):await operation()
            await self.f.db.rollback()
        self.assertEqual(await self.usage(),0)

    async def test_unused_hold_can_be_released_once_without_creating_usage(self):
        hold=await self.reserve(quantity=2)
        for _ in range(2):
            result=await self.service.release_reservation(self.f.org_a,hold.id,reason='Synthetic pre-handoff cancellation')
            self.assertEqual(result.status,'RELEASED')
        self.assertEqual(await self.usage(),0)
        self.assertEqual((await self.reserve('replacement',2)).status,'RESERVED')

    async def test_replay_is_bound_to_quantity_and_request_fingerprint(self):
        first=await self.reserve()
        again=await self.reserve()
        self.assertEqual(first.id,again.id);self.assertTrue(again.replayed)
        for changes in [{'quantity':2},{'request_fingerprint':'f'*64}]:
            with self.assertRaisesRegex(ValueError,'bound'):await self.reserve(**changes)

    async def test_handoff_and_actual_settlement_are_idempotent(self):
        hold=await self.reserve(quantity=2)
        first=await self.service.claim_reservation(self.f.org_a,hold.id)
        again=await self.service.claim_reservation(self.f.org_a,hold.id)
        self.assertTrue(first.newly_submitted);self.assertFalse(again.newly_submitted)
        for _ in range(2):
            result=await self.service.commit_reservation(self.f.org_a,hold.id,actual_quantity=1)
            self.assertEqual((result.status,result.actual_quantity),('COMMITTED',1))
        self.assertEqual(await self.usage(),1)
        with self.assertRaisesRegex(ValueError,'bound'):
            await self.service.commit_reservation(self.f.org_a,hold.id,actual_quantity=2)
        check=await self.service.check_entitlement(self.f.org_a,self.key,0)
        self.assertEqual((check.current_usage,check.reserved_usage,check.remaining),(1,0,1))

    async def test_unknown_submitted_outcome_cannot_expire_release_or_restart_handoff(self):
        from app.models.billing_models import EntitlementReservation
        hold=await self.reserve(quantity=2)
        await self.service.claim_reservation(self.f.org_a,hold.id)
        await self.service.mark_reservation_unknown(self.f.org_a,hold.id,reason='Synthetic lost acknowledgement')
        row=await self.f.db.get(EntitlementReservation,hold.id)
        row.expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)
        row.created_at=row.expires_at-timedelta(minutes=1);await self.f.db.commit()
        replay=await self.service.claim_reservation(self.f.org_a,hold.id)
        self.assertFalse(replay.newly_submitted);self.assertEqual(replay.status,'UNKNOWN')
        with self.assertRaises(ValueError):
            await self.service.release_reservation(self.f.org_a,hold.id,reason='No confirmed outcome')
        with self.assertRaises(EntitlementExceededError):await self.reserve('unsafe-retry')
        self.assertEqual(await self.usage(),0)

    async def test_only_unsubmitted_expired_hold_frees_capacity(self):
        from app.models.billing_models import EntitlementReservation
        hold=await self.reserve(quantity=2)
        row=await self.f.db.get(EntitlementReservation,hold.id)
        row.expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)
        row.created_at=row.expires_at-timedelta(minutes=1);await self.f.db.commit()
        self.assertEqual((await self.reserve('after-expiry',2)).status,'RESERVED')
        with self.assertRaisesRegex(ValueError,'expired'):
            await self.service.claim_reservation(self.f.org_a,hold.id)
        self.assertEqual(await self.usage(),0)

    async def test_foreign_identifiers_and_invalid_quantities_cannot_reserve_or_claim(self):
        for value in [-1,0,True,1.5,2**31]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):await self.reserve(quantity=value)
        with self.assertRaises(ValueError):await self.reserve(request_fingerprint='unverified')
        hold=await self.reserve()
        with self.assertRaisesRegex(ValueError,'unavailable'):
            await self.service.claim_reservation(self.f.org_b,hold.id)

    async def test_revoked_grant_cannot_activate_an_unsubmitted_hold(self):
        hold=await self.reserve()
        self.grant.is_active=False;await self.f.db.commit()
        with self.assertRaises(EntitlementExceededError):
            await self.service.claim_reservation(self.f.org_a,hold.id)
        self.assertEqual(await self.usage(),0)
        self.assertEqual((await self.service.release_reservation(self.f.org_a,hold.id,reason='Grant revoked before handoff')).status,'RELEASED')

    async def test_database_rejects_invalid_capacity_and_handoff_states(self):
        from app.models.billing_models import EntitlementReservation
        from sqlalchemy.exc import IntegrityError
        for changes in [{'quantity':0},{'status':'COMMITTED','actual_quantity':0},
                        {'status':'UNKNOWN','submitted_at':None}]:
            with self.subTest(changes=changes):
                now=datetime.now(timezone.utc)
                values={'id':uuid.uuid4(),'organization_id':self.f.org_a,'entitlement_key':self.key,
                    'action_reference':uuid.uuid4().hex,'request_fingerprint':FINGERPRINT,'quantity':1,
                    'status':'RESERVED','created_at':now,'expires_at':now+timedelta(minutes=1)}
                values.update(changes)
                with self.assertRaises(IntegrityError):
                    async with self.f.db.begin_nested():
                        self.f.db.add(EntitlementReservation(**values));await self.f.db.flush()
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a)),0)

    async def test_unbounded_allowance_cannot_replace_a_finite_external_budget(self):
        self.grant.limit_value=None;await self.f.db.commit()
        with self.assertRaisesRegex(ValueError,'finite'):await self.reserve()
        self.assertEqual(await self.usage(),0)

    async def test_settlement_cannot_exceed_reserved_bound_or_create_negative_credit(self):
        hold=await self.reserve(quantity=2);await self.service.claim_reservation(self.f.org_a,hold.id)
        for quantity in [-1,True,3]:
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValueError):
                    await self.service.commit_reservation(self.f.org_a,hold.id,actual_quantity=quantity)
        self.assertEqual(await self.usage(),0)
        check=await self.service.check_entitlement(self.f.org_a,self.key,0)
        self.assertEqual((check.reserved_usage,check.remaining),(2,0))
        await self.service.commit_reservation(self.f.org_a,hold.id,actual_quantity=0)
        self.assertEqual(await self.usage(),0)

    async def test_settlement_stays_in_original_billing_window_after_renewal(self):
        sub,period=await self.subscription_window();original_id=period.id
        hold=await self.reserve();await self.service.claim_reservation(self.f.org_a,hold.id)
        await self.renew(sub,period)
        await self.service.commit_reservation(self.f.org_a,hold.id,actual_quantity=1)
        consumption=await self.f.db.scalar(select(EntitlementConsumption).where(
            EntitlementConsumption.organization_id==self.f.org_a,EntitlementConsumption.action_reference=='synthetic-action'))
        self.assertEqual(consumption.billing_period_id,original_id)
        self.assertEqual((await self.service.check_entitlement(self.f.org_a,self.key,0)).current_usage,0)

    async def test_unsubmitted_hold_cannot_migrate_into_a_new_allowance_window(self):
        sub,period=await self.subscription_window();hold=await self.reserve()
        await self.renew(sub,period)
        with self.assertRaisesRegex(ValueError,'previous billing window'):
            await self.service.claim_reservation(self.f.org_a,hold.id)
        self.assertEqual(await self.usage(),0)

    @unittest.skipUnless(POSTGRES,'Isolation guard requires PostgreSQL')
    async def test_repeatable_read_cannot_use_a_stale_snapshot_for_capacity_writes(self):
        from sqlalchemy.ext.asyncio import AsyncSession
        async with self.f.engine.connect() as connection:
            await connection.execution_options(isolation_level='REPEATABLE READ')
            async with AsyncSession(bind=connection,expire_on_commit=False) as db:
                with self.assertRaisesRegex(ValueError,'READ COMMITTED'):
                    await EntitlementService(db).reserve_entitlement(self.f.org_a,self.key,1,
                        action_reference='stale-snapshot',request_fingerprint=FINGERPRINT)

    @unittest.skipUnless(POSTGRES,'Independent session freshness requires PostgreSQL')
    async def test_waiting_caller_refreshes_a_previously_cached_grant(self):
        self.assertTrue((await self.service.check_entitlement(self.f.org_a,self.key,1)).allowed)
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async with factory() as db:
            grant=await db.get(EntitlementGrant,self.grant.id)
            grant.limit_value=0;await db.commit()
        with self.assertRaises(EntitlementExceededError):await self.reserve()

    @unittest.skipUnless(POSTGRES,'Independent transaction locking requires PostgreSQL')
    async def test_two_connections_reserving_last_unit_have_one_winner(self):
        self.grant.limit_value=1;await self.f.db.commit()
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async def reserve(index):
            async with factory() as db:
                try:
                    await EntitlementService(db).reserve_entitlement(self.f.org_a,self.key,1,
                        action_reference='race-'+str(index),request_fingerprint=FINGERPRINT)
                    return 'RESERVED'
                except EntitlementExceededError:
                    await db.rollback();return 'BLOCKED'
        self.assertCountEqual(await asyncio.gather(reserve(1),reserve(2)),['RESERVED','BLOCKED'])

    @unittest.skipUnless(POSTGRES,'Independent transaction locking requires PostgreSQL')
    async def test_two_connections_claim_a_single_external_handoff(self):
        hold=await self.reserve();factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async def claim():
            async with factory() as db:
                return (await EntitlementService(db).claim_reservation(self.f.org_a,hold.id)).newly_submitted
        self.assertCountEqual(await asyncio.gather(claim(),claim()),[True,False])
