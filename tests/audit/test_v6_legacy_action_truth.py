"""Actual JWT/PG actions distinguish no effect, simulation and persisted effects."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy import func, select
from v6_fixtures import TenantFixture
from app.infrastructure.ai_gateway.action_auth import AIActionAuthorizer
from app.models.calendar_models import Meeting, MeetingHold
from app.models.lead import Lead
from app.modules.ai_agent.action_executor import GovernedActionExecutor
from app.modules.ai_agent.action_policy import NextBestActionType


class LegacyActionTruthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.lead=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            phone='+19995550443',source='v6',status='active')
        self.f.db.add(self.lead);await self.f.db.commit()

    async def request(self, action, **extra):
        params={'lead_id':str(self.lead.id),'resource_type':'lead','resource_id':str(self.lead.id),**extra}
        row=await AIActionAuthorizer(self.f.db).create_authorization(
            organization_id=self.f.org_a,actor_id=str(self.f.a),action_type=action,
            resource_type='lead',resource_id=str(self.lead.id),parameters=params,
            ttl_seconds=300,idempotency_key='synthetic-'+uuid.uuid4().hex)
        await self.f.db.commit()
        response=await self.f.client.post('/api/v1/ai-agent/v1/agent/execute-action',
            headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)},json={
                'actor_id':str(self.f.a),'action_type':action,'parameters':params,'authorization_token':str(row.id)})
        self.assertEqual(response.status_code,200,response.text)
        await self.f.db.refresh(row)
        return response.json(),row

    async def assert_unconsumed(self,row):
        self.assertEqual(row.status,'authorized');self.assertIsNone(row.consumed_at)

    async def test_missing_send_inputs_never_claim_execution_or_consume_approval(self):
        for action in ['FOLLOW_UP','SEND_PROPERTY','ASK_QUALIFICATION']:
            with self.subTest(action=action):
                result,row=await self.request(action)
                self.assertEqual(result['status'],'INVALID_INPUT')
                self.assertFalse(result['success']);self.assertIsNone(result['side_effect_id'])
                self.assertIsNone(result['executed_at']);self.assertIsNotNone(result['recorded_at'])
                await self.assert_unconsumed(row)

    async def test_appointment_intent_without_time_is_not_a_booking(self):
        for action in ['SCHEDULE_APPOINTMENT','CONFIRM_APPOINTMENT']:
            with self.subTest(action=action):
                result,row=await self.request(action)
                self.assertEqual(result['status'],'INVALID_INPUT');await self.assert_unconsumed(row)

    async def test_ambiguous_and_past_dates_do_not_fall_back_to_now_or_create_rows(self):
        before=[await self.f.db.scalar(select(func.count()).select_from(m)) for m in [Meeting,MeetingHold]]
        for value in ['tomorrow','2027-01-01','2027-01-01T11:00:00',(datetime.now(UTC)-timedelta(days=1)).isoformat()]:
            with self.subTest(value=value):
                result,row=await self.request('SCHEDULE_APPOINTMENT',start_time=value)
                self.assertEqual(result['status'],'INVALID_INPUT');await self.assert_unconsumed(row)
        self.assertEqual([await self.f.db.scalar(select(func.count()).select_from(m)) for m in [Meeting,MeetingHold]],before)

    async def test_missing_conversation_is_not_a_human_handoff(self):
        result,row=await self.request('HANDOFF_HUMAN')
        self.assertEqual(result['status'],'INVALID_INPUT');await self.assert_unconsumed(row)

    async def test_wait_and_no_action_are_noops_without_consuming_approval(self):
        for action in ['WAIT','NO_ACTION']:
            with self.subTest(action=action):
                result,row=await self.request(action)
                self.assertEqual(result['status'],'NOOP');self.assertIsNone(result['side_effect_id'])
                await self.assert_unconsumed(row)

    async def test_unsupported_draft_actions_do_not_claim_effects(self):
        for action in ['ANSWER_QUESTION','HANDLE_OBJECTION']:
            with self.subTest(action=action):
                result,row=await self.request(action)
                self.assertEqual(result['status'],'NOT_IMPLEMENTED');self.assertFalse(result['success'])
                await self.assert_unconsumed(row)

    async def test_actual_simulated_calendar_result_preserves_its_persisted_identifier_and_basis(self):
        result,row=await self.request('SCHEDULE_APPOINTMENT',start_time=(datetime.now(UTC)+timedelta(days=2)).isoformat())
        self.assertEqual(result['status'],'SIMULATED')
        self.assertIsNone(result['executed_at'])
        self.assertIsNotNone(result['side_effect_id'])
        meeting=await self.f.db.get(Meeting,result['side_effect_id'])
        self.assertIsNotNone(meeting);self.assertEqual(meeting.calendar_sync_status,'SIMULATED')
        self.assertEqual(result['details']['booking']['buyer_confirmation_status'],'NOT_RECORDED')
        self.assertEqual(row.status,'consumed')

    async def test_calendar_http_rejects_past_naive_and_nonpositive_duration_before_hold(self):
        before=await self.f.db.scalar(select(func.count()).select_from(MeetingHold))
        for change in [{'slot_start_utc':(datetime.now(UTC)-timedelta(days=1)).isoformat()},
            {'slot_start_utc':'2027-01-01T11:00:00'},{'duration_minutes':-45},{'duration_minutes':True}]:
            with self.subTest(change=change):
                payload={'lead_id':str(self.lead.id),'slot_start_utc':(datetime.now(UTC)+timedelta(days=3)).isoformat(),**change}
                response=await self.f.client.post('/api/v1/calendar/book',json=payload,
                    headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)})
                self.assertIn(response.status_code,{400,422},response.text)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(MeetingHold)),before)

    async def test_exact_calendar_replay_after_start_returns_original_without_new_effect(self):
        start=datetime.now(UTC)+timedelta(days=3)
        payload={'lead_id':str(self.lead.id),'slot_start_utc':start.isoformat(),
            'idempotency_key':'synthetic-'+uuid.uuid4().hex}
        headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        first=await self.f.client.post('/api/v1/calendar/book',json=payload,headers=headers)
        self.assertEqual(first.status_code,200,first.text)
        before=await self.f.db.scalar(select(func.count()).select_from(MeetingHold))
        with patch('app.modules.calendar.booking.booking_service.datetime') as clock:
            clock.now.return_value=start+timedelta(days=1)
            replay=await self.f.client.post('/api/v1/calendar/book',json=payload,headers=headers)
        self.assertEqual(replay.status_code,200,replay.text)
        self.assertEqual(replay.json()['id'],first.json()['id'])
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(MeetingHold)),before)

    async def test_uncertain_dispatch_is_redacted_and_same_approval_cannot_resubmit(self):
        from app.modules.communication.canonical_service import canonical_communication_service
        params={'conversation_id':'synthetic-conversation','recipient':'synthetic-recipient','content':'Synthetic text'}
        transport=AsyncMock(side_effect=RuntimeError('synthetic-private-provider-detail'))
        with patch.object(canonical_communication_service,'send_outbound_message',transport):
            result,row=await self.request('FOLLOW_UP',**params)
            self.assertEqual(result['status'],'UNKNOWN');self.assertFalse(result['success'])
            self.assertFalse(result['details']['retryable'])
            self.assertNotIn('synthetic-private-provider-detail',str(result))
            self.assertEqual(row.status,'consumed')
            await self.f.db.commit()
            exact={'lead_id':str(self.lead.id),'resource_type':'lead','resource_id':str(self.lead.id),**params}
            replay=await self.f.client.post('/api/v1/ai-agent/v1/agent/execute-action',
                headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)},json={
                    'actor_id':str(self.f.a),'action_type':'FOLLOW_UP','parameters':exact,'authorization_token':str(row.id)})
            self.assertEqual(replay.json()['status'],'REJECTED')
            transport.assert_awaited_once()
            self.assertEqual(transport.call_args.kwargs['sender_agent_id'],str(self.f.a))
            self.assertEqual(transport.call_args.kwargs['idempotency_key'],f'ai-action:{row.id}')

    async def test_explicit_recipient_and_conversation_never_supply_a_default_message(self):
        result,row=await self.request('FOLLOW_UP',conversation_id='synthetic-conversation',recipient='synthetic-recipient')
        self.assertEqual(result['status'],'INVALID_INPUT');await self.assert_unconsumed(row)


class LegacyDispatchObservationTests(unittest.IsolatedAsyncioTestCase):
    async def test_queued_message_is_not_reported_as_sent_or_delivered(self):
        from app.modules.communication.canonical_service import canonical_communication_service
        message=SimpleNamespace(id='synthetic-message',delivery_status='queued',failure_reason=None)
        with patch.object(canonical_communication_service,'send_outbound_message',AsyncMock(return_value=message)):
            result=await GovernedActionExecutor(None)._dispatch(org='synthetic-org',actor_id='synthetic-actor',
                action_type=NextBestActionType.FOLLOW_UP,params={'conversation_id':'synthetic-conversation',
                    'recipient':'synthetic-recipient','content':'Synthetic reviewed message'},
                exec_id='synthetic-execution',auth_id='synthetic-authorization',idempotency_key='synthetic-key')
        self.assertEqual(result.status,'QUEUED');self.assertEqual(result.side_effect_id,message.id)
