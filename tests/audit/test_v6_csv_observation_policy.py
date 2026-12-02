"""Actual PG import effects and default subscriber dispatch with queue spies."""
import unittest
import uuid
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy import func, select

from v6_fixtures import TenantFixture
from app.infrastructure.events.event_bus import ActorContext, DomainEvent, event_bus
from app.infrastructure.events.subscribers import register_default_subscribers
from app.infrastructure.outbox.domain_events import TransactionalEventPublisher, dispatch_domain_events
from app.infrastructure.security.lead_read_access import organization_filter
from app.models.audit_log import AuditLog
from app.models.crm_models import Activity, Notification, Task
from app.models.follow_up import FollowUp
from app.models.infrastructure_models import EventHistory
from app.models.outbox_models import OutboxEvent


class CsvObservationPolicyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}

    async def imported(self,consent='false'):
        self.last_payload={
            'raw_csv':f'name,phone,email,currency,consent\nSynthetic data import,+12025550301,csv-policy@example.invalid,USD,{consent}\n',
            'authorized_source':True,'permission_note':'Synthetic import permission only; no outreach authorization',
            'idempotency_key':str(uuid.uuid4())}
        response=await self.f.client.post('/api/v1/recovery/imports',headers=self.headers,json=self.last_payload)
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    async def assert_no_followups(self,receipt):
        ids=[uuid.UUID(value) for value in receipt['imported_ids']]
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(FollowUp).where(
            FollowUp.lead_id.in_(ids))),0)

    async def test_import_permission_does_not_schedule_outbound_followups(self):
        receipt=await self.imported()
        self.assertEqual(receipt['outreach_consent'],'NOT_GRANTED_BY_IMPORT')
        await self.assert_no_followups(receipt)

    async def test_csv_consent_cell_cannot_enable_automatic_followup_enrollment(self):
        receipt=await self.imported('true')
        self.assertEqual(receipt['outreach_consent'],'NOT_GRANTED_BY_IMPORT')
        await self.assert_no_followups(receipt)

    async def test_csv_domain_fact_and_receipt_policy_are_observational(self):
        receipt=await self.imported()
        rows=(await self.f.db.scalars(select(OutboxEvent).where(OutboxEvent.tenant_id==str(self.f.org_a),
            OutboxEvent.event_type=='domain_event.dispatch'))).all()
        types=[row.payload['event_type'] for row in rows]
        with self.subTest('import fact'):self.assertIn('LeadImported',types)
        with self.subTest('actionable creation'):self.assertNotIn('LeadCreated',types)
        audit=await self.f.db.scalar(select(AuditLog).where(AuditLog.organization_id==self.f.org_a,
            AuditLog.action=='recovery.permissioned_import',AuditLog.resource_id==receipt['batch_id']))
        self.assertEqual(audit.new_values.get('import_policy_version'),'csv-observations-only-v2')

    async def test_real_default_dispatch_records_history_without_qualification_or_sales_loop_queue(self):
        await self.default_dispatch()

    async def test_legacy_pending_csv_creation_cannot_activate_default_subscribers(self):
        await self.default_dispatch(legacy=True)

    async def default_dispatch(self,legacy=False):
        from app.modules.lead_qualification.tasks import auto_qualify_new_lead_task
        from app.modules.autonomous_loop.workers.loop_tasks import process_sales_loop_event_task
        from app.tasks.queue_workers import process_analytics_event
        with ExitStack() as stack:
            stack.enter_context(patch.object(event_bus,'_handlers',{}))
            stack.enter_context(patch.object(event_bus,'_wildcard_handlers',[]))
            qualification=stack.enter_context(patch.object(auto_qualify_new_lead_task,'apply_async'))
            sales_loop=stack.enter_context(patch.object(process_sales_loop_event_task,'apply_async'))
            history_queue=stack.enter_context(patch.object(process_analytics_event,'apply_async'))
            register_default_subscribers()
            receipt=await self.imported()
            if legacy:
                await TransactionalEventPublisher(self.f.db,str(self.f.org_a)).publish(DomainEvent(
                    event_type='LeadCreated',organization_id=str(self.f.org_a),
                    actor=ActorContext(user_id=str(self.f.a),actor_type='user'),
                    payload={'lead_id':receipt['imported_ids'][0],'source':'CSV','is_new':True}))
                await self.f.db.commit()
            result=await dispatch_domain_events(self.f.db,organization_id=str(self.f.org_a))
            self.assertGreater(result['processed'],0)
            self.assertEqual(result['failed'],0)
            with self.subTest('qualification'):qualification.assert_not_called()
            with self.subTest('sales loop'):sales_loop.assert_not_called()
            history_queue.assert_not_called()
        self.assertGreater(await self.f.db.scalar(select(func.count()).select_from(EventHistory).where(
            organization_filter(EventHistory,self.f.org_a))),0)

    async def test_replay_does_not_schedule_or_publish_a_second_import_fact(self):
        receipt=await self.imported()
        response=await self.f.client.post('/api/v1/recovery/imports',headers=self.headers,json=self.last_payload)
        self.assertEqual(response.status_code,200,response.text)
        self.assertTrue(response.json()['replayed'])
        await self.assert_no_followups(receipt)
        rows=(await self.f.db.scalars(select(OutboxEvent).where(OutboxEvent.tenant_id==str(self.f.org_a),
            OutboxEvent.event_type=='domain_event.dispatch'))).all()
        self.assertEqual(sum(row.payload['event_type']=='LeadImported' for row in rows),1)

    async def direct_intake(self,source,phone,budget):
        from app.modules.lead_acquisition.dto.acquisition_dto import CanonicalLeadIntakeDTO
        from app.modules.lead_acquisition.services.universal_intake_service import UniversalIntakeService
        from app.modules.property_recommendation.service import PropertyRecommendationService
        with ExitStack() as stack:
            matching=stack.enter_context(patch.object(PropertyRecommendationService,'generate_recommendations',
                new=AsyncMock(return_value=SimpleNamespace(recommendations=[]))))
            followup=stack.enter_context(patch('app.services.followup_service.schedule_followup_sequence',
                new=AsyncMock(return_value=[])))
            revenue=stack.enter_context(patch('app.modules.revenue_autopilot.engine.RevenueAutopilotEngine',autospec=True))
            result=await UniversalIntakeService(self.f.db,
                domain_publisher=TransactionalEventPublisher(self.f.db,str(self.f.org_a))).ingest_lead(
                    str(self.f.org_a),CanonicalLeadIntakeDTO(source_type=source,external_source='synthetic-policy-test',
                        phone=phone,name='Synthetic direct intake',currency='USD',budget_max=budget),actor_id=str(self.f.a))
        return result,matching,followup,revenue

    async def test_direct_csv_records_not_started_instead_of_optional_evaluation(self):
        result,matching,followup,revenue=await self.direct_intake('CSV','+12025550302',10000000)
        for method in [matching,followup]:method.assert_not_awaited()
        revenue.assert_not_called()
        for key in ['ai_extraction','qualification','matching','follow_up','revenue_autopilot']:
            with self.subTest(activation=key):self.assertEqual(result.activations[key],'NOT_STARTED_CSV_IMPORT')

    async def test_non_csv_creation_retains_its_event_topic_with_optional_hooks_controlled(self):
        result,_,_,_=await self.direct_intake('WEBSITE','+12025550303',300000)
        rows=(await self.f.db.scalars(select(OutboxEvent).where(OutboxEvent.tenant_id==str(self.f.org_a),
            OutboxEvent.event_type=='domain_event.dispatch'))).all()
        types=[row.payload['event_type'] for row in rows
            if row.payload.get('payload',{}).get('lead_id')==result.lead_id]
        self.assertIn('LeadCreated',types)
        self.assertNotIn('LeadImported',types)


    async def test_csv_import_does_not_create_contact_sla_work_even_with_consent_cell(self):
        receipt=await self.imported('true')
        ids=[uuid.UUID(value) for value in receipt['imported_ids']]
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Task).where(
            Task.organization_id==str(self.f.org_a),Task.lead_id.in_(ids))),0)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Activity).where(
            Activity.organization_id==str(self.f.org_a),Activity.lead_id.in_(ids))),1)

    async def test_csv_notice_describes_import_without_response_sla_and_replay_is_unchanged(self):
        await self.imported()
        rows=(await self.f.db.scalars(select(Notification).where(
            Notification.organization_id==str(self.f.org_a)))).all()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0].title,'Contact imported')
        self.assertIn('does not authorize outreach',rows[0].body)
        self.assertNotIn('15 minutes',rows[0].body)
        original=(rows[0].id,rows[0].title,rows[0].body,rows[0].created_at)
        response=await self.f.client.post('/api/v1/recovery/imports',headers=self.headers,json=self.last_payload)
        self.assertEqual(response.status_code,200,response.text)
        self.assertTrue(response.json()['replayed'])
        rows=(await self.f.db.scalars(select(Notification).where(
            Notification.organization_id==str(self.f.org_a)))).all()
        self.assertEqual([(row.id,row.title,row.body,row.created_at) for row in rows],[original])

    async def test_direct_csv_suppresses_sla_work_and_reports_policy_state(self):
        result,_,_,_=await self.direct_intake(' csv ','+12025550304',300000)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Task).where(
            Task.organization_id==str(self.f.org_a),Task.lead_id==uuid.UUID(result.lead_id))),0)
        self.assertEqual(result.activations.get('first_response_sla'),'NOT_STARTED_CSV_IMPORT')

    async def test_non_csv_sla_work_is_preserved_under_controlled_optional_hooks(self):
        result,_,_,_=await self.direct_intake('WEBSITE','+12025550305',300000)
        tasks=(await self.f.db.scalars(select(Task).where(Task.organization_id==str(self.f.org_a),
            Task.lead_id==uuid.UUID(result.lead_id)))).all()
        self.assertEqual(len(tasks),1)
        self.assertEqual(tasks[0].status,'pending')
        self.assertIsNotNone(tasks[0].due_at)
        notices=(await self.f.db.scalars(select(Notification).where(
            Notification.organization_id==str(self.f.org_a)))).all()
        self.assertEqual(len(notices),1)
        self.assertIn('SLA response: 15 minutes',notices[0].body)


    async def test_replay_does_not_reclassify_old_policy_or_remove_recorded_work(self):
        receipt=await self.imported()
        audit=await self.f.db.scalar(select(AuditLog).where(AuditLog.organization_id==self.f.org_a,
            AuditLog.action=='recovery.permissioned_import',AuditLog.resource_id==receipt['batch_id']))
        audit.new_values={**audit.new_values,'import_policy_version':'csv-observations-only-v1'}
        historical=Task(broker_id=self.f.a,organization_id=str(self.f.org_a),
            lead_id=uuid.UUID(receipt['imported_ids'][0]),title='Synthetic historical recorded task',status='pending')
        self.f.db.add(historical);await self.f.db.commit()
        response=await self.f.client.post('/api/v1/recovery/imports',headers=self.headers,json=self.last_payload)
        self.assertEqual(response.status_code,200,response.text)
        self.assertTrue(response.json()['replayed'])
        await self.f.db.refresh(audit);await self.f.db.refresh(historical)
        self.assertEqual(audit.new_values['import_policy_version'],'csv-observations-only-v1')
        self.assertEqual(historical.status,'pending')
