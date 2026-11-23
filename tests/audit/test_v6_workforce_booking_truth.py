"""Legacy workforce suggestions never manufacture booking or confirmation proof."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy import func, select

from v6_fixtures import TenantFixture
from app.models.calendar_models import Meeting, MeetingHold
from app.modules.ai_agent.tool_executor.executor import ToolResult, _handle_book_viewing
from app.modules.ai_agent.tool_executor.services import CRMService
from app.modules.ai_agent.workforce.enums import HandoffStatus
from app.modules.ai_agent.workforce.specialists.appointment_assistant import AppointmentAssistantSpecialist


class WorkforceBookingObservationTests(unittest.IsolatedAsyncioTestCase):
    async def test_legacy_confirmation_does_not_dispatch_any_tool(self):
        executor = SimpleNamespace(run=AsyncMock(side_effect=AssertionError('must not dispatch')))
        result = await AppointmentAssistantSpecialist(executor).execute(None, {
            'organization_id': 'foreign-or-malformed', 'confirmed_action': True,
            'property_id': 'unknown', 'preferred_date': 'tomorrow',
        })
        executor.run.assert_not_awaited()
        self.assertEqual(result.status, HandoffStatus.FAILED)
        self.assertEqual(result.data['status'], 'NOT_IMPLEMENTED')
        self.assertFalse(result.data['records_changed'])
        self.assertFalse(result.data['provider_attempted'])
        self.assertIsNone(result.receipt)
        self.assertEqual(result.tool_results, [])
        self.assertNotIn('successfully', result.summary)

    async def test_missing_date_and_property_are_not_filled_with_invented_defaults(self):
        executor = SimpleNamespace(run=AsyncMock(return_value=ToolResult(
            'get_available_slots', True, result={'slots': [], 'source_verified': True})))
        result = await AppointmentAssistantSpecialist(executor).execute(None, {'organization_id': 'synthetic-org'})
        self.assertIsNone(result.data['property_id'])
        self.assertIsNone(result.data['proposed_date'])
        self.assertNotIn('property_id', executor.run.await_args.kwargs['arguments'])
        self.assertEqual(result.data['availability_status'], 'SUGGESTED_UNVERIFIED')
        self.assertEqual(result.data['buyer_confirmation_status'], 'NOT_RECORDED')
        self.assertEqual(result.data['booking_status'], 'NOT_IMPLEMENTED')
        self.assertIsNone(result.confirmation_action)
        self.assertIsNone(result.receipt)

    async def test_slot_failure_never_claims_verified_availability_or_confirmation(self):
        for success, payload in [(False, None), (True, {'error': 'private provider detail'}),
                                 (False, {'slots': [{'date': 'invented'}]}),
                                 (True, None), (True, []), (True, {'slots': 'bad shape'})]:
            with self.subTest(success=success, payload=payload):
                executor = SimpleNamespace(run=AsyncMock(return_value=ToolResult(
                    'get_available_slots', success, result=payload)))
                result = await AppointmentAssistantSpecialist(executor).execute(None, {'organization_id': 'synthetic-org'})
                self.assertEqual(result.status, HandoffStatus.FAILED)
                self.assertEqual(result.data['available_slots'], [])
                self.assertEqual(result.data['availability_status'], 'UNAVAILABLE')
                self.assertFalse(result.confirmation_required)
                self.assertIsNone(result.receipt)
                self.assertNotIn('private provider detail', result.summary)

    async def test_truthy_model_flag_does_not_trigger_booking(self):
        executor = SimpleNamespace(run=AsyncMock(return_value=ToolResult(
            'get_available_slots', True, result={'slots': []})))
        result = await AppointmentAssistantSpecialist(executor).execute(None, {
            'organization_id': 'synthetic-org', 'confirmed_action': 'true'})
        self.assertEqual(executor.run.await_args.kwargs['tool_name'], 'get_available_slots')
        self.assertEqual(executor.run.await_count, 1)
        self.assertIsNone(result.receipt)

    async def test_direct_adapter_does_not_query_database_or_call_canonical_booking(self):
        db = SimpleNamespace(execute=AsyncMock(side_effect=AssertionError('must not query')))
        with patch('app.modules.calendar.booking.booking_service.BookingService.book_appointment',
                   new_callable=AsyncMock) as book:
            for date in ['', 'tomorrow', '2020-01-01', '2028-01-01T12:00:00Z']:
                result = await CRMService(db).create_meeting('lead', 'property', date, organization_id=None)
                self.assertEqual(result['status'], 'NOT_IMPLEMENTED')
                self.assertIsNone(result['booking_id'])
                self.assertFalse(result['source_verified'])
            db.execute.assert_not_awaited()
            book.assert_not_awaited()

    async def test_tool_handler_preserves_unavailable_status(self):
        result = await _handle_book_viewing({'property_id': 'x', 'preferred_date': 'tomorrow'}, {'db': None})
        self.assertFalse(result.success)
        self.assertFalse(result.source_verified)
        self.assertEqual(result.status, 'unavailable')
        self.assertEqual(result.result['status'], 'NOT_IMPLEMENTED')


class WorkforceBookingDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_unavailable_legacy_write_leaves_meetings_and_holds_unchanged(self):
        fixture = TenantFixture()
        self.addAsyncCleanup(fixture.teardown)
        await fixture.setup()
        before = [await fixture.db.scalar(select(func.count()).select_from(model))
                  for model in (Meeting, MeetingHold)]
        result = await CRMService(fixture.db).create_meeting(
            str(fixture.a), str(fixture.b), 'tomorrow', organization_id=str(fixture.a))
        await fixture.db.commit()
        after = [await fixture.db.scalar(select(func.count()).select_from(model))
                 for model in (Meeting, MeetingHold)]
        self.assertEqual(before, after)
        self.assertFalse(result['records_changed'])
        self.assertFalse(result['provider_attempted'])
