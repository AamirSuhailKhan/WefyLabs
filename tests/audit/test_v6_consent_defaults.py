"""Actual PG decisions: an omitted consent status must not mint permission."""
import unittest
import uuid

from v6_fixtures import TenantFixture
from app.models.follow_up_models import CommunicationConsent
from app.models.global_models import ConsentRecord
from app.models.lead import Lead
from app.modules.sales_action.guards.consent_guard import ConsentGuard


class ConsentDefaultTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.lead = Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
                         phone='+12025550184', source='SYNTHETIC_CONSENT_DEFAULT_TEST')
        self.f.db.add(self.lead)
        await self.f.db.commit()

    def record(self, channel='EMAIL', **decision):
        return CommunicationConsent(lead_id=str(self.lead.id), organization_id=str(self.f.org_a),
                                    channel=channel, **decision)

    async def evaluate(self, channel='EMAIL', org=None):
        return await ConsentGuard(self.f.db).evaluate_consent(str(self.lead.id), str(org or self.f.org_a), channel)

    async def test_omitted_decision_stays_pending_and_blocks_external_channels(self):
        channels = ['EMAIL', 'WHATSAPP', 'SMS', 'TELEGRAM', 'VOICE']
        rows = [self.record(channel) for channel in channels]
        self.f.db.add_all(rows)
        await self.f.db.commit()
        for channel, row in zip(channels, rows):
            with self.subTest(channel=channel):
                await self.f.db.refresh(row)
                self.assertEqual(row.status, 'PENDING')
                allowed, status, _ = await self.evaluate(channel)
                self.assertFalse(allowed)
                self.assertEqual(status.value, 'UNKNOWN')

    async def test_explicit_opt_in_keeps_its_channel_and_workspace_scope(self):
        self.f.db.add(self.record(status='OPTED_IN', source='SYNTHETIC_EXPLICIT_TEST_ASSERTION'))
        await self.f.db.commit()
        self.assertTrue((await self.evaluate())[0])
        self.assertFalse((await self.evaluate('WHATSAPP'))[0])
        self.assertFalse((await self.evaluate(org=self.f.org_b))[0])

    async def test_explicit_opt_out_keeps_blocking_first_party_and_external_contact(self):
        self.f.db.add(self.record(channel='ALL', purpose='ALL', status='OPTED_OUT', source='SYNTHETIC_EXPLICIT_TEST_ASSERTION'))
        await self.f.db.commit()
        for channel in ['EMAIL', 'WHATSAPP', 'WEB']:
            with self.subTest(channel=channel):
                self.assertFalse((await self.evaluate(channel))[0])

    async def test_pending_record_cannot_erase_a_global_withdrawal(self):
        self.f.db.add_all([self.record(), ConsentRecord(lead_id=self.lead.id, organization_id=self.f.org_a,
            channel='EMAIL', purpose='marketing', status='WITHDRAWN', source='EXPLICIT')])
        await self.f.db.commit()
        for channel in ['EMAIL', 'WEB']:
            with self.subTest(channel=channel):
                allowed, status, _ = await self.evaluate(channel)
                self.assertFalse(allowed)
                self.assertEqual(status.value, 'REVOKED')

    async def test_omitted_legacy_decision_does_not_join_another_store_into_a_grant(self):
        self.f.db.add_all([self.record(), ConsentRecord(lead_id=self.lead.id, organization_id=self.f.org_a,
            channel='EMAIL', purpose='marketing', status='GRANTED', source='EXPLICIT')])
        await self.f.db.commit()
        allowed, status, _ = await self.evaluate()
        self.assertFalse(allowed)
        self.assertEqual(status.value, 'UNKNOWN')
