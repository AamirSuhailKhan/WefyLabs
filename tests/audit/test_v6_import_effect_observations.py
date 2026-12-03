"""Actual PG/JWT named-table observations; no reversal or effect eligibility."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import event, select

from v6_fixtures import TenantFixture
from app.models.communication_models import ChannelMessage, OmnichannelConversation
from app.models.crm_models import Activity, Task
from app.models.memory_models import MemoryRecord
from app.models.follow_up import FollowUp
from app.models.follow_up_models import FollowUpExecution
from app.models.identity_models import IdentityLink
from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.models.outbox_models import OutboxEvent


class ImportEffectObservationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}

    async def imported(self):
        response=await self.f.client.post('/api/v1/recovery/imports',headers=self.headers,json={
            'raw_csv':'name,phone,email,currency\nSynthetic effect contact,+12025550401,effects@example.invalid,USD\n',
            'authorized_source':True,'permission_note':'Synthetic source permission without outreach or reversal authority',
            'idempotency_key':str(uuid.uuid4())})
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    async def assess(self,receipt):
        response=await self.f.client.get('/api/v1/recovery/imports/'+receipt['batch_id']+'/reversal-preview',
            headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        data=response.json()
        self.assertEqual(data['reversal_status'],'UNAVAILABLE')
        self.assertEqual(data['effect_review_status'],'NOT_EVALUATED')
        self.assertIn('related_record_observations',data)
        return data,data['related_record_observations']

    async def test_new_import_counts_known_records_without_certifying_compensation(self):
        receipt=await self.imported();_,observed=await self.assess(receipt)
        self.assertEqual(observed['coverage'],'PARTIAL_NAMED_TABLES')
        self.assertEqual(observed['scope'],'ACTIVE_IMPORTED_LEADS_IN_SELECTED_WORKSPACE')
        counts=observed['counts']
        self.assertEqual(counts['activities'],1)
        self.assertEqual(counts['tasks'],0)
        self.assertEqual(counts['legacy_followups'],0)
        self.assertEqual(counts['identity_links'],1)
        self.assertEqual(counts['linked_identities'],1)
        self.assertGreaterEqual(counts['outbox_events'],1)
        self.assertIn('PREEXISTING_ROW_MUTATIONS',observed['unassessed'])
        self.assertIn('IN_FLIGHT_PROVIDER_WORK',observed['unassessed'])
        self.assertNotIn('effects@example.invalid',str(observed))
        self.assertNotIn('Synthetic effect contact',str(observed))

    async def test_post_import_related_work_is_visible_even_when_contact_hash_matches(self):
        receipt=await self.imported();lead_id=uuid.UUID(receipt['imported_ids'][0])
        task=Task(broker_id=self.f.a,organization_id=str(self.f.org_a),lead_id=lead_id,
            title='Synthetic manual task',status='pending')
        followup=FollowUp(lead_id=lead_id,sequence_number=1,scheduled_at=datetime.now(UTC)+timedelta(days=1),
            message='Synthetic recorded work',status='scheduled')
        self.f.db.add_all([task,followup,Activity(organization_id=str(self.f.org_a),lead_id=lead_id,
            activity_type='note_added',title='Synthetic later activity')]);await self.f.db.commit()
        data,observed=await self.assess(receipt)
        self.assertEqual(data['matched_rows'],1)
        self.assertEqual(observed['counts']['tasks'],1)
        self.assertEqual(observed['counts']['legacy_followups'],1)
        self.assertEqual(observed['counts']['activities'],2)
        await self.f.db.refresh(task);await self.f.db.refresh(followup)
        self.assertEqual(task.status,'pending');self.assertEqual(followup.status,'scheduled')

    async def test_foreign_and_unrelated_associations_are_not_counted(self):
        receipt=await self.imported();lead_id=uuid.UUID(receipt['imported_ids'][0])
        other=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            phone='+12025550402',name='Synthetic unrelated contact')
        self.f.db.add(other);await self.f.db.flush()
        self.f.db.add_all([
            Task(broker_id=self.f.b,organization_id=str(self.f.org_b),lead_id=lead_id,title='FOREIGN_PRIVATE_TASK'),
            Task(broker_id=self.f.a,organization_id=str(self.f.org_a),lead_id=other.id,title='UNRELATED_PRIVATE_TASK'),
            Activity(organization_id=str(self.f.org_b),lead_id=lead_id,activity_type='note_added',title='FOREIGN_PRIVATE_ACTIVITY'),
            FollowUpExecution(organization_id=str(self.f.org_b),lead_id=str(lead_id),broker_id=str(self.f.b),
                scheduled_for_utc=datetime.now(UTC),recipient_identifier='synthetic',message_body='FOREIGN_PRIVATE_BODY'),
            OutboxEvent(tenant_id=str(self.f.org_b),aggregate_id=str(lead_id),aggregate_type='Lead',
                event_type='synthetic.private',payload={'private':'FOREIGN_PRIVATE_PAYLOAD'})])
        await self.f.db.commit()
        _,observed=await self.assess(receipt)
        self.assertEqual(observed['counts']['tasks'],0)
        self.assertEqual(observed['counts']['activities'],1)
        self.assertEqual(observed['counts']['followup_executions'],0)
        own_count=len((await self.f.db.scalars(select(OutboxEvent).where(OutboxEvent.tenant_id==str(self.f.org_a),
            OutboxEvent.aggregate_id==str(lead_id)))).all())
        self.assertEqual(observed['counts']['outbox_events'],own_count)
        self.assertNotIn('PRIVATE',str(observed))

    async def test_identity_shared_with_another_active_contact_is_observed(self):
        receipt=await self.imported();lead_id=receipt['imported_ids'][0]
        link=await self.f.db.scalar(select(IdentityLink).where(IdentityLink.organization_id==str(self.f.org_a),
            IdentityLink.lead_id==lead_id))
        other=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic shared identity contact',phone='+12025550403')
        self.f.db.add(other);await self.f.db.flush()
        self.f.db.add(IdentityLink(identity_id=link.identity_id,lead_id=str(other.id),organization_id=str(self.f.org_a),link_method='manual_review'))
        await self.f.db.commit()
        _,observed=await self.assess(receipt)
        self.assertEqual(observed['counts']['linked_identities'],1)
        self.assertEqual(observed['counts']['linked_identities_with_other_active_leads'],1)
        self.assertNotIn(link.identity_id,str(observed))

    async def test_missing_active_rows_do_not_make_zero_counts_reversal_permission(self):
        receipt=await self.imported();lead=await self.f.db.get(Lead,uuid.UUID(receipt['imported_ids'][0]))
        lead.deleted_at=datetime.now(UTC);await self.f.db.commit()
        data,observed=await self.assess(receipt)
        self.assertEqual(data['missing_rows'],1)
        self.assertTrue(all(value==0 for value in observed['counts'].values()))
        self.assertIn('OTHER_TABLES_RETENTION_AND_COMPENSATION',observed['unassessed'])
        await self.f.db.refresh(lead);self.assertIsNotNone(lead.deleted_at)

    async def test_duplicate_only_batch_has_its_own_empty_record_scope(self):
        await self.imported();receipt=await self.imported()
        self.assertEqual(receipt['imported_count'],0)
        self.assertEqual(receipt['duplicate_count'],1)
        _,observed=await self.assess(receipt)
        self.assertTrue(all(value==0 for value in observed['counts'].values()))

    async def test_assessment_issues_no_insert_update_or_delete(self):
        receipt=await self.imported();statements=[]
        def before(connection,cursor,statement,*args):statements.append(statement)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:await self.assess(receipt)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertFalse({statement.strip().split()[0].upper() for statement in statements}&{'INSERT','UPDATE','DELETE'})
        self.assertEqual(sum('import_active_leads AS' in statement for statement in statements),1)

    async def test_current_role_denies_before_exposing_related_counts(self):
        receipt=await self.imported()
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        await self.f.db.commit()
        response=await self.f.client.get('/api/v1/recovery/imports/'+receipt['batch_id']+'/reversal-preview',
            headers=self.headers)
        self.assertEqual(response.status_code,403,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        self.assertNotIn('related_record_observations',response.text)


    async def test_message_memory_and_unfinished_envelopes_are_counts_without_payloads(self):
        receipt=await self.imported();lead_id=receipt['imported_ids'][0]
        _,before=await self.assess(receipt)
        conversation=OmnichannelConversation(organization_id=str(self.f.org_a),lead_id=lead_id,
            control_mode='human',preferred_channel='web')
        self.f.db.add(conversation);await self.f.db.flush()
        self.f.db.add_all([
            ChannelMessage(organization_id=str(self.f.org_a),lead_id=lead_id,conversation_id=conversation.id,
                channel='web',direction='inbound',sender_identifier='synthetic',content='PRIVATE_SYNTHETIC_MESSAGE'),
            MemoryRecord(organization_id=str(self.f.org_a),lead_id=lead_id,memory_type='PREFERENCE',
                key='synthetic',value_text='PRIVATE_SYNTHETIC_MEMORY'),
            FollowUpExecution(organization_id=str(self.f.org_a),lead_id=lead_id,broker_id=str(self.f.a),
                scheduled_for_utc=datetime.now(UTC),recipient_identifier='synthetic',message_body='PRIVATE_SYNTHETIC_EXECUTION'),
            OutboxEvent(tenant_id=str(self.f.org_a),aggregate_id=lead_id,aggregate_type='Lead',
                event_type='synthetic.observation',status='PROCESSED',payload={'private':'PRIVATE_SYNTHETIC_PROCESSED'}),
            OutboxEvent(tenant_id=str(self.f.org_a),aggregate_id=lead_id,aggregate_type='Lead',
                event_type='synthetic.observation',status='SYNTHETIC_UNKNOWN',payload={'private':'PRIVATE_SYNTHETIC_UNKNOWN'})])
        await self.f.db.commit()
        _,after=await self.assess(receipt)
        for name,added in [('channel_messages',1),('memory_records',1),('followup_executions',1),
                ('outbox_events',2),('outbox_unfinished_events',1)]:
            with self.subTest(category=name):self.assertEqual(after['counts'][name],before['counts'][name]+added)
        self.assertNotIn('PRIVATE_SYNTHETIC',str(after))
        self.assertEqual(after['causality'],'ASSOCIATIONS_ONLY; NOT_PROOF_CREATED_BY_IMPORT')

    async def test_shared_identity_excludes_foreign_contacts_and_inactive_links(self):
        receipt=await self.imported();lead_id=receipt['imported_ids'][0]
        link=await self.f.db.scalar(select(IdentityLink).where(IdentityLink.organization_id==str(self.f.org_a),
            IdentityLink.lead_id==lead_id))
        own=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Synthetic inactive association',phone='+12025550404')
        foreign=Lead(id=uuid.uuid4(),organization_id=self.f.org_b,broker_id=self.f.b,
            name='Synthetic foreign association',phone='+12025550405')
        self.f.db.add_all([own,foreign]);await self.f.db.flush()
        self.f.db.add_all([
            IdentityLink(identity_id=link.identity_id,lead_id=str(own.id),organization_id=str(self.f.org_a),
                link_method='manual_review',is_active=False),
            IdentityLink(identity_id=link.identity_id,lead_id=str(foreign.id),organization_id=str(self.f.org_a),
                link_method='synthetic_inconsistent_scope',is_active=True)])
        await self.f.db.commit()
        _,observed=await self.assess(receipt)
        self.assertEqual(observed['counts']['linked_identities_with_other_active_leads'],0)
