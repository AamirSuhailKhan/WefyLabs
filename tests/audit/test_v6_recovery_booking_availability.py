"""Preview booking must stop after current contact authority, before providers."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from sqlalchemy import delete, func, select

from v6_fixtures import TenantFixture
from app.config import settings
from app.models.calendar_models import SchedulingMeeting, MeetingHold
from app.models.lead import Lead
from app.models.organization import OrganizationMember


class RecoveryBookingAvailabilityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.own = Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
                        phone='+12025550181', name='Synthetic own booking contact')
        self.other = Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.b,
                          phone='+12025550182', name='PRIVATE_OTHER_BOOKING_CONTACT')
        self.foreign = Lead(id=uuid.uuid4(), organization_id=self.f.org_b, broker_id=self.f.b,
                            phone='+12025550183', name='PRIVATE_FOREIGN_BOOKING_CONTACT')
        self.f.db.add_all([self.own, self.other, self.foreign])
        await self.f.db.commit()

    async def invoke(self, lead_id, expected):
        before = [await self.f.db.scalar(select(func.count()).select_from(model))
                  for model in (SchedulingMeeting, MeetingHold)]
        with patch.object(settings, 'APPLICATION_PROFILE', 'recovery_preview'), \
             patch('app.modules.calendar.router.SchedulingOrchestratorService') as factory:
            response = await self.f.client.post('/api/v1/calendar/book', json={
                'lead_id': str(lead_id), 'slot_start_utc': (datetime.now(UTC)+timedelta(days=2)).isoformat()})
            self.assertEqual(response.status_code, expected, response.text)
            factory.assert_not_called()
        self.assertEqual(response.headers.get('cache-control'), 'no-store')
        self.assertNotIn('PRIVATE_', response.text)
        after = [await self.f.db.scalar(select(func.count()).select_from(model))
                 for model in (SchedulingMeeting, MeetingHold)]
        self.assertEqual(before, after)
        return response

    async def test_owner_receives_explicit_unavailable_without_provider_or_writes(self):
        response = await self.invoke(self.own.id, 503)
        self.assertEqual(response.json()['detail']['code'], 'RECOVERY_BOOKING_UNAVAILABLE')

    async def test_foreign_and_missing_contacts_deny_before_unavailable(self):
        for lead_id in [self.foreign.id, uuid.uuid4()]:
            with self.subTest(lead_id=lead_id):
                await self.invoke(lead_id, 404)

    async def test_agent_assignment_is_checked_from_current_membership(self):
        member = await self.f.db.get(OrganizationMember, (self.f.org_a, self.f.a))
        member.role = 'agent'
        await self.f.db.commit()
        await self.invoke(self.other.id, 403)
        await self.invoke(self.own.id, 503)

    async def test_revoked_member_does_not_inherit_token_authority(self):
        await self.f.db.execute(delete(OrganizationMember).where(
            OrganizationMember.organization_id == self.f.org_a, OrganizationMember.broker_id == self.f.a))
        await self.f.db.commit()
        await self.invoke(self.own.id, 403)

    async def test_deleted_contact_is_unavailable(self):
        self.own.deleted_at = datetime.now(UTC)
        await self.f.db.commit()
        await self.invoke(self.own.id, 404)
