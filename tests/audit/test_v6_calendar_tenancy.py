"""Calendar request ownership, idempotency and uncalibrated-risk exposure."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta

from v6_fixtures import TenantFixture

from app.models.calendar_models import Meeting
from app.models.lead import Lead


class CalendarBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture();self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.lead=Lead(id=uuid.uuid4(),organization_id=self.f.a,broker_id=self.f.a,
                       phone='+19995550444',source='v6',status='active')
        self.f.db.add(self.lead);await self.f.db.commit()
        self.start=datetime.now(UTC)+timedelta(days=2)

    async def test_foreign_booking_idempotency_key_never_returns_foreign_meeting(self):
        foreign=Meeting(id=str(uuid.uuid4()),organization_id=str(self.f.b),broker_id=self.f.b,
                        title='PRIVATE B MEETING',status='CONFIRMED',start_utc=self.start,
                        end_utc=self.start+timedelta(hours=1),customer_timezone='Asia/Kolkata',broker_timezone='Asia/Kolkata',
                        idempotency_key='synthetic-collision-'+uuid.uuid4().hex)
        self.f.db.add(foreign);await self.f.db.commit()
        response=await self.f.client.post('/api/v1/calendar/book',json={
            'lead_id':str(self.lead.id),'slot_start_utc':self.start.isoformat(),'idempotency_key':foreign.idempotency_key})
        self.assertNotIn('PRIVATE B MEETING',response.text)
        self.assertNotIn(foreign.id,response.text)
        self.assertIn(response.status_code,[200,400,404,409],response.text)
        if response.status_code==200:
            self.assertEqual(response.json()['organization_id'],str(self.f.a))

    async def test_unvalidated_no_show_probability_is_not_shipped_by_default(self):
        own=Meeting(id=str(uuid.uuid4()),organization_id=str(self.f.a),broker_id=self.f.a,lead_id=self.lead.id,
                    title='Own synthetic',status='CONFIRMED',start_utc=self.start,end_utc=self.start+timedelta(hours=1),
                    customer_timezone='Asia/Kolkata',broker_timezone='Asia/Kolkata')
        self.f.db.add(own);await self.f.db.commit()
        response=await self.f.client.get(f'/api/v1/calendar/bookings/{own.id}/no-show')
        self.assertEqual(response.status_code,503,response.text)
        self.assertIn('UNVALIDATED_PREDICTION_DISABLED',response.text)

    async def test_initial_booking_and_replay_both_expose_persisted_simulation_state(self):
        payload={'lead_id':str(self.lead.id),'slot_start_utc':self.start.isoformat(),
            'idempotency_key':'synthetic-sync-'+uuid.uuid4().hex}
        for _ in range(2):
            response=await self.f.client.post('/api/v1/calendar/book',json=payload)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['calendar_sync_status'],'SIMULATED')
            self.assertEqual(response.json()['buyer_confirmation_status'],'NOT_RECORDED')
            stored=await self.f.db.get(Meeting,response.json()['id'])
            self.assertEqual(stored.calendar_sync_status,response.json()['calendar_sync_status'])
