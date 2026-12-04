"""Recorded generic message time does not establish a buyer reply."""
import unittest
import uuid
from datetime import UTC, datetime

from sqlalchemy import event, func, select

from v6_fixtures import TenantFixture
from app.models.communication_models import ChannelMessage
from app.models.lead import Lead


class RecoveryMessageTimeTruthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.old_time = datetime(2023, 4, 5, 12, 30, tzinfo=UTC)
        self.new_time = datetime(2024, 5, 6, 13, 40, tzinfo=UTC)
        self.rows = [Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
                          name=name, phone='+12025550890', last_message_at=recorded)
                     for name, recorded in [('Unknown message time', None), ('Old recorded message', self.old_time),
                                            ('Recent recorded message', self.new_time)]]
        self.f.db.add_all(self.rows)
        await self.f.db.commit()
        self.f.client.headers['X-WefyLabs-Organization-Id'] = str(self.f.org_a)
        self.dml = []
        def record_dml(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().split(None, 1)[0].upper() in {'INSERT', 'UPDATE', 'DELETE'}:
                self.dml.append(True)
        event.listen(self.f.engine.sync_engine, 'before_cursor_execute', record_dml)
        self.addCleanup(event.remove, self.f.engine.sync_engine, 'before_cursor_execute', record_dml)

    def assert_time_projection(self, value, recorded):
        with self.subTest('no buyer reply inferred'):
            self.assertIsNone(value.get('last_buyer_reply_at'))
        with self.subTest('recorded time preserved'):
            actual = value.get('last_recorded_message_at')
            self.assertEqual(datetime.fromisoformat(actual.replace('Z', '+00:00')) if actual else None, recorded)
        with self.subTest('provenance explicit'):
            self.assertEqual(value.get('buyer_reply_evidence'), 'NOT_EVALUATED')
            self.assertEqual(value.get('priority_basis'), 'RECORDED_MESSAGE_TIME_ASC_NULLS_FIRST')

    async def test_queue_preserves_generic_times_and_order_without_claiming_replies(self):
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(ChannelMessage).where(
            ChannelMessage.organization_id == str(self.f.org_a))), 0)
        response = await self.f.client.get('/api/v1/recovery/queue')
        self.assertEqual(response.status_code, 200, response.text)
        items = response.json()['items']
        self.assertEqual([item['id'] for item in items], [str(row.id) for row in self.rows])
        for item, recorded in zip(items, [None, self.old_time, self.new_time]):
            self.assert_time_projection(item, recorded)
        self.assertEqual(self.dml, [])
        self.assertEqual(response.headers.get('cache-control'), 'no-store')

    async def test_detail_preserves_recorded_time_without_inventing_buyer_evidence(self):
        response = await self.f.client.get('/api/v1/recovery/leads/' + str(self.rows[1].id))
        self.assertEqual(response.status_code, 200, response.text)
        self.assert_time_projection(response.json()['lead'], self.old_time)
        self.assertEqual(response.json()['messages'], [])
        await self.f.db.refresh(self.rows[1])
        self.assertEqual(self.rows[1].last_message_at, self.old_time)
        self.assertEqual(self.dml, [])

    async def test_missing_time_stays_unknown_instead_of_using_creation_time(self):
        response = await self.f.client.get('/api/v1/recovery/leads/' + str(self.rows[0].id))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsNotNone(response.json()['lead']['created_at'])
        self.assert_time_projection(response.json()['lead'], None)
        self.assertEqual(self.dml, [])
