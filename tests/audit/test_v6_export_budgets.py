"""Actual PostgreSQL/JWT/HTTP export budget handoffs; no provider calls."""
import asyncio
import unittest
import uuid
from datetime import UTC,datetime,timedelta
from unittest.mock import AsyncMock,patch

from sqlalchemy import func,select
from sqlalchemy.ext.asyncio import async_sessionmaker
from v6_fixtures import POSTGRES,TenantFixture
from app.database import get_db
from app.main import app
from app.models.audit_log import AuditLog
from app.models.billing_models import EntitlementGrant,EntitlementConsumption,EntitlementReservation
from app.models.lead import Lead
from app.models.organization import OrganizationMember


@unittest.skipUnless(POSTGRES,'Export handoff budgets require the durable PostgreSQL runtime')
class ExportBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.factory=async_sessionmaker(self.f.engine,expire_on_commit=False,autoflush=False)
        async def request_db():
            async with self.factory() as db:
                try:yield db
                finally:await db.rollback()
        app.dependency_overrides[get_db]=request_db
        today=datetime.now(UTC).date()
        self.params={'start':today.isoformat(),'end':today.isoformat()}
        self.key=str(uuid.uuid4())

    async def grant(self,limit=1):
        now=datetime.now(UTC)
        row=EntitlementGrant(organization_id=self.f.org_a,entitlement_key='exports',limit_value=limit,
            valid_from=now-timedelta(minutes=1),valid_to=now+timedelta(hours=1),source='SYNTHETIC_EXPORT_TEST')
        self.f.db.add(row);await self.f.db.commit()

    async def export(self,key=None,params=None):
        return await self.f.client.get('/api/v1/recovery/results.csv',params=params or self.params,
            headers={'Idempotency-Key':key or self.key})

    async def usage(self):
        return await self.f.db.scalar(select(func.coalesce(func.sum(EntitlementConsumption.quantity),0)).where(
            EntitlementConsumption.organization_id==self.f.org_a,EntitlementConsumption.entitlement_key=='exports'))

    async def test_absent_finite_export_grant_denies_before_materialization(self):
        response=await self.export()
        self.assertEqual(response.status_code,429,response.text)
        self.assertEqual(await self.usage(),0)
        count=await self.f.db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.organization_id==self.f.org_a,AuditLog.action=='recovery.cohort_export'))
        self.assertEqual(count,0)

    async def test_one_export_consumes_one_generated_artifact_and_next_key_is_denied(self):
        await self.grant()
        response=await self.export();self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(await self.usage(),1)
        denied=await self.export(key=str(uuid.uuid4()))
        self.assertEqual(denied.status_code,429,denied.text)
        self.assertEqual(await self.usage(),1)

    async def test_exact_retry_returns_original_bytes_after_cohort_changes_without_new_usage(self):
        await self.grant()
        first=await self.export();self.assertEqual(first.status_code,200,first.text)
        self.f.db.add(Lead(organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic later contact',phone='+19995550819'))
        await self.f.db.commit()
        replay=await self.export()
        self.assertEqual(replay.status_code,200,replay.text)
        self.assertEqual(replay.content,first.content)
        self.assertEqual(replay.headers.get('Idempotency-Replayed'),'true')
        self.assertEqual(await self.usage(),1)

    async def test_changed_window_cannot_reuse_export_key(self):
        await self.grant(2)
        first=await self.export();self.assertEqual(first.status_code,200,first.text)
        changed=dict(self.params,start=(datetime.now(UTC).date()-timedelta(days=1)).isoformat())
        response=await self.export(params=changed)
        self.assertEqual(response.status_code,409,response.text)
        self.assertEqual(await self.usage(),1)

    async def test_two_http_requests_for_last_unit_have_one_export_and_one_quota_denial(self):
        await self.grant()
        responses=await asyncio.gather(self.export(str(uuid.uuid4())),self.export(str(uuid.uuid4())))
        self.assertCountEqual([r.status_code for r in responses],[200,429])
        self.assertEqual(await self.usage(),1)

    async def test_current_viewer_cannot_replay_previous_owner_export(self):
        await self.grant()
        first=await self.export();self.assertEqual(first.status_code,200,first.text)
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        member.role='viewer';await self.f.db.commit()
        response=await self.export();self.assertEqual(response.status_code,403,response.text)
        self.assertEqual(await self.usage(),1)

    async def test_same_key_concurrent_requests_persist_and_charge_one_artifact(self):
        await self.grant()
        from app.modules.follow_up.recovery_router import cohort_results
        async def slow(*args,**kwargs):
            result=await cohort_results(*args,**kwargs)
            await asyncio.sleep(.15)
            return result
        with patch('app.modules.follow_up.recovery_router.cohort_results',new=slow):
            responses=await asyncio.gather(self.export(),self.export())
        self.assertIn(200,[r.status_code for r in responses])
        self.assertTrue(all(r.status_code in {200,409} for r in responses))
        replay=await self.export();self.assertEqual(replay.status_code,200,replay.text)
        self.assertEqual(await self.usage(),1)
        count=await self.f.db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.organization_id==self.f.org_a,AuditLog.action=='recovery.cohort_export'))
        self.assertEqual(count,1)

    async def test_missing_key_and_invalid_cohort_do_not_reserve_or_consume(self):
        await self.grant()
        response=await self.f.client.get('/api/v1/recovery/results.csv',params=self.params)
        self.assertEqual(response.status_code,422,response.text)
        invalid=dict(self.params,end=(datetime.now(UTC).date()-timedelta(days=1)).isoformat())
        response=await self.export(params=invalid);self.assertEqual(response.status_code,422,response.text)
        self.assertEqual(await self.usage(),0)
        count=await self.f.db.scalar(select(func.count()).select_from(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a))
        self.assertEqual(count,0)

    async def test_known_generation_failure_releases_only_unsubmitted_hold(self):
        await self.grant()
        with patch('app.modules.follow_up.recovery_router.cohort_results',
            new=AsyncMock(side_effect=RuntimeError('Synthetic export generation failure'))):
            with self.assertRaisesRegex(RuntimeError,'Synthetic export generation failure'):await self.export()
        row=await self.f.db.scalar(select(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a,EntitlementReservation.entitlement_key=='exports'))
        self.assertIsNotNone(row)
        self.assertEqual(row.status,'RELEASED')
        self.assertEqual(await self.usage(),0)

    async def test_settlement_failure_preserves_hold_and_existing_artifact_reconciles_once(self):
        await self.grant()
        with patch('app.modules.billing.services.entitlement_service.EntitlementService.commit_reservation',
            new=AsyncMock(side_effect=RuntimeError('Synthetic settlement unavailable'))):
            with self.assertRaisesRegex(RuntimeError,'Synthetic settlement unavailable'):await self.export()
        row=await self.f.db.scalar(select(EntitlementReservation).where(
            EntitlementReservation.organization_id==self.f.org_a,EntitlementReservation.entitlement_key=='exports'))
        self.assertIsNotNone(row)
        self.assertIn(row.status,{'SUBMITTED','UNKNOWN'})
        self.assertEqual(await self.usage(),0)
        replay=await self.export()
        self.assertEqual(replay.status_code,200,replay.text)
        self.assertEqual(replay.headers.get('Idempotency-Replayed'),'true')
        self.assertEqual(await self.usage(),1)
