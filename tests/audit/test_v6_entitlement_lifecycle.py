"""Actual PostgreSQL subscription states; no gateway, catalog mutation or payments."""
import unittest
import uuid
from datetime import UTC,datetime,timedelta
from decimal import Decimal

from v6_fixtures import TenantFixture
from app.models.billing_models import BillingAccount,BillingPeriod,CanonicalSubscription,Plan,PlanVersion,PlanEntitlement
from app.modules.billing.services.entitlement_service import EntitlementService


class SubscriptionLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        now=datetime.now(UTC)
        account=BillingAccount(organization_id=self.f.org_a,billing_email='synthetic-billing@example.invalid',provider='local_simulation')
        plan=Plan(code='synthetic-'+uuid.uuid4().hex,name='Synthetic entitlement fixture')
        self.f.db.add_all([account,plan]);await self.f.db.flush()
        version=PlanVersion(plan_id=plan.id,price=Decimal('1.00'),currency='INR')
        self.f.db.add(version);await self.f.db.flush()
        self.f.db.add(PlanEntitlement(plan_version_id=version.id,entitlement_key='synthetic_meter',
            entitlement_type='INTEGER_LIMIT',limit_value=1,enforcement_policy='HARD_LIMIT'))
        self.subscription=CanonicalSubscription(organization_id=self.f.org_a,billing_account_id=account.id,
            plan_version_id=version.id,status='ACTIVE',current_period_start=now-timedelta(days=1),current_period_end=now+timedelta(days=1))
        self.f.db.add(self.subscription);await self.f.db.flush()
        self.period=BillingPeriod(organization_id=self.f.org_a,subscription_id=self.subscription.id,
            period_start=self.subscription.current_period_start,period_end=self.subscription.current_period_end,status='OPEN')
        self.f.db.add(self.period)
        await self.f.db.commit()

    async def check(self):
        return await EntitlementService(self.f.db).check_entitlement(self.f.org_a,'synthetic_meter')

    async def test_active_plan_and_explicit_past_due_grace_are_positive_controls(self):
        self.assertTrue((await self.check()).allowed)
        self.subscription.status='PAST_DUE';self.subscription.grace_ends_at=datetime.now(UTC)+timedelta(hours=1)
        await self.f.db.commit();self.assertTrue((await self.check()).allowed)

    async def test_paused_subscription_cannot_authorize_paid_work(self):
        self.subscription.status='PAUSED';await self.f.db.commit()
        self.assertFalse((await self.check()).allowed)

    async def test_expired_active_period_cannot_authorize_paid_work(self):
        self.subscription.current_period_end=datetime.now(UTC)-timedelta(seconds=1);await self.f.db.commit()
        self.assertFalse((await self.check()).allowed)

    async def test_expired_trial_cannot_authorize_paid_work(self):
        self.subscription.status='TRIALING';self.subscription.trial_ends_at=datetime.now(UTC)-timedelta(seconds=1)
        await self.f.db.commit();self.assertFalse((await self.check()).allowed)

    async def test_future_subscription_period_is_not_yet_entitled(self):
        self.subscription.current_period_start=datetime.now(UTC)+timedelta(minutes=1);await self.f.db.commit()
        self.assertFalse((await self.check()).allowed)

    async def test_unknown_subscription_lifecycle_fails_closed(self):
        self.subscription.status='UNKNOWN_SYNTHETIC_STATE';await self.f.db.commit()
        self.assertFalse((await self.check()).allowed)

    async def test_closed_billing_period_cannot_authorize_new_consumption(self):
        self.period.status='CLOSED';await self.f.db.commit()
        service=EntitlementService(self.f.db)
        self.assertIsNone(await service.get_current_billing_period(self.f.org_a,self.subscription.id))
        self.assertFalse((await self.check()).allowed)

    async def test_stale_open_period_is_not_a_fallback_for_a_current_window(self):
        self.period.period_end=datetime.now(UTC)-timedelta(days=1)
        self.period.period_start=datetime.now(UTC)-timedelta(days=2)
        await self.f.db.commit()
        service=EntitlementService(self.f.db)
        self.assertIsNone(await service.get_current_billing_period(self.f.org_a,self.subscription.id))
        self.assertFalse((await self.check()).allowed)
