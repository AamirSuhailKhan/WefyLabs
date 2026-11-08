"""Real PostgreSQL hold races; Microsoft contracts use no credentials or mocked HTTP."""
import asyncio
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker
from v6_fixtures import POSTGRES, TenantFixture

from app.models.lead import Lead
from app.modules.calendar.booking_lock.lock_manager import BookingLockManager
from app.modules.calendar.exceptions import CalendarError, CalendarNotConnected
from app.modules.calendar.providers.microsoft_provider import MicrosoftGraphCalendarProvider
from app.modules.calendar.providers.google_provider import GoogleCalendarProvider
from app.config import settings


class CalendarRaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_real_postgres_connections_cannot_hold_overlapping_slot(self):
        if not POSTGRES:
            raise RuntimeError('This race requires --postgres; SQLite is not evidence')
        fixture=TenantFixture(transactional=False);self.addAsyncCleanup(fixture.teardown)
        await fixture.setup()
        leads=[uuid.uuid4(),uuid.uuid4()]
        fixture.db.add_all([Lead(id=pid,organization_id=fixture.a,broker_id=fixture.a,
                                phone=f'+1999{i:07}',source='v6',status='active') for i,pid in enumerate(leads)])
        await fixture.db.commit()
        factory=async_sessionmaker(fixture.engine,expire_on_commit=False)
        start=datetime.now(UTC)+timedelta(days=1);end=start+timedelta(hours=1)

        async def acquire(lead):
            async with factory() as db:
                execute=db.execute
                async def delayed(statement,*args,**kwargs):
                    result=await execute(statement,*args,**kwargs)
                    # Exercise the actual read/check/write race without faking query results.
                    if str(statement).startswith('SELECT') and 'meeting_holds' in str(statement):
                        await asyncio.sleep(.1)
                    return result
                db.execute=delayed
                return await BookingLockManager(db).acquire_hold(str(fixture.a),str(lead),start,end)
        results=await asyncio.gather(*(acquire(lead) for lead in leads))
        self.assertEqual(sum(value is not None for value in results),1)


class MicrosoftTruthTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_token_never_claims_free_or_confirmed_or_cancelled(self):
        provider=MicrosoftGraphCalendarProvider();start=datetime.now(UTC);end=start+timedelta(hours=1)
        calls=[lambda:provider.get_availability('synthetic@example.invalid',start,end),
               lambda:provider.create_event('synthetic@example.invalid','Synthetic',start,end),
               lambda:provider.update_event('synthetic@example.invalid','synthetic',start,end),
               lambda:provider.cancel_event('synthetic@example.invalid','synthetic')]
        for index,call in enumerate(calls):
            with self.subTest(operation=index),self.assertRaises(CalendarNotConnected):
                await call()

    async def test_http_failure_or_missing_event_id_never_fabricates_success(self):
        provider=MicrosoftGraphCalendarProvider();start=datetime.now(UTC);end=start+timedelta(hours=1)
        for response in [httpx.Response(503,json={'error':'synthetic outage'}),httpx.Response(201,json={})]:
            client=AsyncMock();client.post.return_value=response
            context=AsyncMock();context.__aenter__.return_value=client
            with self.subTest(status=response.status_code),patch.object(settings, 'LIVE_EXTERNAL_ACTIONS_ENABLED', True),patch('app.modules.calendar.providers.microsoft_provider.httpx.AsyncClient',return_value=context):
                with self.assertRaises(CalendarError):
                    await provider.create_event('synthetic@example.invalid','Synthetic',start,end,access_token='synthetic-not-a-provider-token')

    async def test_default_off_prevents_google_and_microsoft_calendar_writes(self):
        start=datetime.now(UTC);end=start+timedelta(hours=1)
        for provider in [GoogleCalendarProvider(),MicrosoftGraphCalendarProvider()]:
            calls=[lambda:provider.create_event('synthetic@example.invalid','Synthetic',start,end,access_token='synthetic'),
                   lambda:provider.update_event('synthetic@example.invalid','synthetic',start,end,access_token='synthetic'),
                   lambda:provider.cancel_event('synthetic@example.invalid','synthetic',access_token='synthetic')]
            with patch.object(settings, 'LIVE_EXTERNAL_ACTIONS_ENABLED', False),patch('httpx.AsyncClient') as client:
                for call in calls:
                    with self.assertRaises(CalendarError):
                        await call()
                client.assert_not_called()
