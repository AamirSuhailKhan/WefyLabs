"""Actual PostgreSQL/JWT/HTTP visit responses; no provider or authentication doubles."""
import asyncio
import hashlib
import unittest
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from v6_fixtures import TenantFixture, app, get_db
from app.models.calendar_models import SchedulingMeeting, VisitEvidence, VisitResponseLink
from app.models.lead import Lead
from app.models.organization import OrganizationMember


class VisitEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.lead=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic visit recipient',phone='+19995550551',source='v6',status='active')
        self.f.db.add(self.lead);await self.f.db.flush()
        self.visit=SchedulingMeeting(id=str(uuid.uuid4()),organization_id=str(self.f.org_a),broker_id=self.f.a,
            lead_id=self.lead.id,title='Synthetic private visit',status='CONFIRMED',start_utc=datetime.now(UTC)+timedelta(days=1),
            end_utc=datetime.now(UTC)+timedelta(days=1,hours=1),customer_timezone='UTC',broker_timezone='UTC',
            calendar_sync_status='SIMULATED')
        self.f.db.add(self.visit);await self.f.db.commit()
        self.base=f'/api/v1/calendar/bookings/{self.visit.id}'

    async def link(self,purpose='CONFIRM_VISIT'):
        response=await self.f.client.post(self.base+'/response-links',json={'purpose':purpose})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['delivery_status'],'NOT_SENT')
        return response.json()['response_path'].split('#')[1]

    async def buyer(self,token,answer='YES'):
        return await self.f.client.post('/api/v1/visit-response',json={'token':token,'answer':answer},
            headers={'Authorization':''})

    async def past_visit(self):
        self.visit.start_utc=datetime.now(UTC)-timedelta(hours=2)
        self.visit.end_utc=datetime.now(UTC)-timedelta(hours=1)
        await self.f.db.commit()

    async def test_guest_confirmation_is_hashed_one_use_and_never_independent_attendance(self):
        token=await self.link()
        stored=await self.f.db.get(VisitResponseLink,hashlib.sha256(token.encode()).hexdigest())
        self.assertIsNotNone(stored)
        self.assertNotEqual(stored.token_hash,token)
        preview=await self.f.client.post('/api/v1/visit-response/preview',json={'token':token},headers={'Authorization':''})
        self.assertEqual(preview.status_code,200,preview.text)
        self.assertNotIn(self.lead.phone,preview.text)
        self.assertNotIn('Synthetic private visit',preview.text)
        response=await self.buyer(token)
        self.assertEqual(response.status_code,200,response.text)
        self.assertFalse(response.json()['independently_verified'])
        self.assertTrue(response.json()['is_simulated'])
        replay=await self.buyer(token)
        self.assertEqual(replay.status_code,404,replay.text)
        result=await self.f.client.get(self.base+'/evidence')
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()['buyer_confirmation_status'],'CONFIRMED_SELF_REPORT')
        self.assertEqual(result.json()['attendance_status'],'EVIDENCE_NOT_RECORDED')
        self.assertEqual(result.json()['evidence_count'],1)

    async def test_expired_link_and_rescheduled_appointment_are_rejected(self):
        token=await self.link()
        link=await self.f.db.get(VisitResponseLink,hashlib.sha256(token.encode()).hexdigest())
        link.expires_at=datetime.now(UTC)-timedelta(seconds=1);await self.f.db.commit()
        self.assertEqual((await self.buyer(token)).status_code,404)
        token=await self.link()
        self.visit.start_utc+=timedelta(hours=2);self.visit.end_utc+=timedelta(hours=2)
        await self.f.db.commit()
        self.assertEqual((await self.buyer(token)).status_code,404)

    async def test_revoked_issuer_and_foreign_workspace_cannot_use_or_issue_response_link(self):
        token=await self.link()
        await self.f.db.execute(delete(OrganizationMember).where(OrganizationMember.organization_id == self.f.org_a,
            OrganizationMember.broker_id == self.f.a));await self.f.db.commit()
        self.assertEqual((await self.buyer(token)).status_code,404)
        self.assertEqual((await self.f.client.post(self.base+'/response-links',json={'purpose':'CONFIRM_VISIT'})).status_code,403)

    async def test_agent_report_cannot_be_promoted_and_buyer_contradiction_is_disputed(self):
        await self.past_visit()
        response=await self.f.client.post(self.base+'/evidence',json={'kind':'AGENT_ATTENDED','note':'Synthetic agent report'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertFalse(response.json()['independently_verified'])
        token=await self.link('REPORT_ATTENDANCE')
        response=await self.buyer(token,'NO')
        self.assertEqual(response.status_code,200,response.text)
        result=await self.f.client.get(self.base+'/evidence')
        self.assertEqual(result.json()['attendance_status'],'DISPUTED')
        buyer_event=next(row for row in result.json()['items'] if row['kind']=='BUYER_NOT_ATTENDED')
        response=await self.f.client.post(self.base+'/evidence',json={'kind':'AGENT_ATTENDED','note':'Cannot rewrite a buyer report',
            'supersedes_id':buyer_event['id']})
        self.assertEqual(response.status_code,404,response.text)

    async def test_correction_preserves_history_and_reschedule_invalidates_prior_evidence(self):
        await self.past_visit()
        first=await self.f.client.post(self.base+'/evidence',json={'kind':'AGENT_ATTENDED','note':'Synthetic initial report'})
        corrected=await self.f.client.post(self.base+'/evidence',json={'kind':'AGENT_NOT_ATTENDED',
            'note':'Synthetic correction after checking actual evidence','supersedes_id':first.json()['id']})
        self.assertEqual(corrected.status_code,200,corrected.text)
        result=await self.f.client.get(self.base+'/evidence')
        self.assertEqual(len(result.json()['items']),2)
        self.assertEqual(result.json()['attendance_status'],'AGENT_REPORTED_NOT_ATTENDED')
        self.visit.start_utc+=timedelta(days=3);self.visit.end_utc+=timedelta(days=3);await self.f.db.commit()
        result=await self.f.client.get(self.base+'/evidence')
        self.assertEqual(result.json()['attendance_status'],'EVIDENCE_NOT_RECORDED')
        self.assertEqual(result.json()['stale_evidence_count'],2)

    async def test_attendance_cannot_be_reported_before_visit_starts(self):
        token=await self.link('REPORT_ATTENDANCE')
        self.assertEqual((await self.buyer(token)).status_code,409)
        response=await self.f.client.post(self.base+'/evidence',json={'kind':'AGENT_ATTENDED','note':'Synthetic future report'})
        self.assertEqual(response.status_code,409,response.text)

    async def test_simulated_responses_remain_visible_and_cannot_inflate_real_results(self):
        await self.past_visit()
        token=await self.link('REPORT_ATTENDANCE');self.assertEqual((await self.buyer(token)).status_code,200)
        response=await self.f.client.get('/api/v1/recovery/visits')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['items'][0]['attendance_status'],'BUYER_SELF_REPORTED_ATTENDED')
        today=datetime.now(UTC).date().isoformat()
        response=await self.f.client.get('/api/v1/recovery/results',params={'start':today,'end':today})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['buyer_self_reported_attended_visits'],0)
        self.assertEqual(response.json()['booked_visits'],0)
        self.assertEqual(response.json()['simulation']['booked_visits'],1)
        self.assertIsNone(response.json()['independently_verified_attendance'])


class VisitTokenRaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_real_postgres_transactions_consume_a_buyer_link_once(self):
        f=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(f.teardown);await f.setup()
        lead=Lead(id=uuid.uuid4(),organization_id=f.org_a,broker_id=f.a,phone='+19995550559',source='v6')
        f.db.add(lead);await f.db.flush()
        visit=SchedulingMeeting(id=str(uuid.uuid4()),organization_id=str(f.org_a),broker_id=f.a,lead_id=lead.id,
            title='Synthetic token race',status='CONFIRMED',start_utc=datetime.now(UTC)+timedelta(days=1),
            end_utc=datetime.now(UTC)+timedelta(days=1,hours=1),customer_timezone='UTC',broker_timezone='UTC',calendar_sync_status='SIMULATED')
        f.db.add(visit);await f.db.commit()
        issued=await f.client.post(f'/api/v1/calendar/bookings/{visit.id}/response-links',json={'purpose':'CONFIRM_VISIT'})
        self.assertEqual(issued.status_code,200,issued.text)
        token=issued.json()['response_path'].split('#')[1]
        factory=async_sessionmaker(f.engine,expire_on_commit=False)
        async def independent_db():
            async with factory() as db:
                yield db
        app.dependency_overrides[get_db]=independent_db
        async def respond():
            return await f.client.post('/api/v1/visit-response',json={'token':token,'answer':'YES'},headers={'Authorization':''})
        responses=await asyncio.gather(respond(),respond())
        self.assertEqual(sorted(row.status_code for row in responses),[200,404])
        await f.db.rollback()
        count=await f.db.scalar(select(func.count()).select_from(VisitEvidence).where(VisitEvidence.meeting_id == visit.id))
        self.assertEqual(count,1)
