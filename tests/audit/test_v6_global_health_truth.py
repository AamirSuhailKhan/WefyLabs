"""Actual PG/HTTP probe scope plus explicit controlled-failure/redaction checks."""
import asyncio
import unittest
from unittest.mock import patch

from sqlalchemy import event

from v6_fixtures import TenantFixture
from app.modules.global_.monitoring.market_health_service import MarketHealthService
from app.modules.global_.monitoring import market_health_service


class ControlledFailureDB:
    async def execute(self, statement):
        raise RuntimeError('SYNTHETIC_PRIVATE_CONNECTION_DETAIL_DO_NOT_DISCLOSE')


class ControlledScalarDB:
    def __init__(self, value):self.value=value

    async def execute(self, statement):
        value=self.value
        class Result:
            def scalar_one(self):return value
        return Result()


class ControlledCancelledDB:
    async def execute(self, statement):raise asyncio.CancelledError()


class GlobalHealthTruthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()

    def assert_unprobed_unknown(self, report):
        others=[row for row in report['services'] if not row['service_name'].startswith('Database')]
        self.assertEqual(len(others),5)
        for row in others:
            with self.subTest(service=row['service_name']):
                self.assertEqual(row['status'],'UNKNOWN')
                self.assertIsNone(row['latency_ms'])
                self.assertIsNone(row['last_checked_utc'])

    async def test_real_database_probe_does_not_certify_other_subsystems(self):
        # Establish fixture transaction/savepoint before measuring probe SQL.
        await self.f.db.connection()
        queries=[]
        def before(conn,cursor,statement,*args):queries.append(statement)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:report=await MarketHealthService(self.f.db).get_platform_health()
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual([query.strip().upper() for query in queries],['SELECT 1'])
        with self.subTest('overall'):self.assertEqual(report['overall_status'],'UNKNOWN')
        row=next(row for row in report['services'] if row['service_name'].startswith('Database'))
        with self.subTest('database'):self.assertEqual(row['status'],'REACHABLE')
        with self.subTest('backend'):self.assertEqual(row.get('metadata',{}).get('backend'),self.f.engine.dialect.name)
        self.assertIsInstance(row['latency_ms'],int)
        self.assertGreaterEqual(row['latency_ms'],0)
        self.assertIsNotNone(row['last_checked_utc'])
        self.assert_unprobed_unknown(report)

    async def test_actual_http_health_is_noncacheable_and_scope_is_explicit(self):
        response=await self.f.client.get('/api/v1/global/health')
        self.assertEqual(response.status_code,200,response.text)
        with self.subTest('cache'):self.assertEqual(response.headers.get('cache-control'),'no-store')
        report=response.json()
        with self.subTest('scope'):self.assertEqual(report.get('probe_scope'),'DATABASE_SELECT_1_ONLY')
        with self.subTest('provider'):self.assertEqual(report.get('provider_acceptance'),'NOT_VERIFIED')
        self.assert_unprobed_unknown(report)

    async def test_market_labels_cannot_upgrade_unchecked_subsystems(self):
        report=await MarketHealthService(self.f.db).get_platform_health(
            market_id='unregistered-synthetic-market',country_code='ZZ')
        with self.subTest('overall'):self.assertEqual(report['overall_status'],'UNKNOWN')
        self.assert_unprobed_unknown(report)

    async def test_controlled_database_failure_does_not_disclose_exception_details(self):
        report=await MarketHealthService(ControlledFailureDB()).get_platform_health()
        self.assertEqual(report['overall_status'],'BLOCKED')
        with self.subTest('redaction'):
            self.assertNotIn('SYNTHETIC_PRIVATE_CONNECTION_DETAIL_DO_NOT_DISCLOSE',str(report))
        self.assert_unprobed_unknown(report)

    async def test_controlled_wrong_scalar_results_cannot_be_healthy(self):
        for value in [None,0,True]:
            with self.subTest(value=value):
                report=await MarketHealthService(ControlledScalarDB(value)).get_platform_health()
                self.assertEqual(report['overall_status'],'BLOCKED')

    async def test_caller_cancellation_is_not_swallowed_as_health_success(self):
        with self.assertRaises(asyncio.CancelledError):
            await MarketHealthService(ControlledCancelledDB()).get_platform_health()

    async def test_controlled_timeout_cancels_the_cooperative_pending_probe(self):
        stopped=asyncio.Event()
        class PendingDB:
            async def execute(self,statement):
                try:await asyncio.Future()
                finally:stopped.set()
        with patch.object(market_health_service,'DATABASE_PROBE_TIMEOUT_SECONDS',0.02):
            report=await MarketHealthService(PendingDB()).get_platform_health()
        self.assertTrue(stopped.is_set())
        self.assertEqual(report['overall_status'],'BLOCKED')
        self.assert_unprobed_unknown(report)

    async def test_caller_cancellation_settles_the_cooperative_pending_probe(self):
        started=asyncio.Event();stopped=asyncio.Event()
        class PendingDB:
            async def execute(self,statement):
                started.set()
                try:await asyncio.Future()
                finally:stopped.set()
        task=asyncio.create_task(MarketHealthService(PendingDB()).get_platform_health())
        async def cleanup():
            if not task.done():task.cancel()
            try:await task
            except asyncio.CancelledError:pass
        self.addAsyncCleanup(cleanup)
        await asyncio.wait_for(started.wait(),1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):await task
        self.assertTrue(stopped.is_set())
