"""Actual PG/JWT versioned import observations; assessment never reverses data."""
import unittest
import uuid
import copy
from datetime import UTC, datetime
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import event, func, select

from v6_fixtures import TenantFixture
from app.models.audit_log import AuditLog
from app.models.broker import Broker
from app.models.ingestion_models import LeadImportBatch
from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.models.outbox_models import OutboxEvent
from app.modules.follow_up.import_lineage import ImportLineageService


class ImportLineageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}

    async def imported(self):
        self.last_payload={
            'raw_csv':'name,phone,email,currency,budget_max\nSynthetic lineage contact,+12025550201,lineage@example.invalid,USD,300000\n',
            'authorized_source':True,'permission_note':'Synthetic source permission; no outreach or reversal authorization',
            'idempotency_key':str(uuid.uuid4())}
        response=await self.f.client.post('/api/v1/recovery/imports',headers=self.headers,json=self.last_payload)
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    async def audit(self,batch_id):
        return await self.f.db.scalar(select(AuditLog).where(AuditLog.organization_id==self.f.org_a,
            AuditLog.action=='recovery.permissioned_import',AuditLog.resource_id==batch_id))

    async def assess(self,batch_id):
        return await self.f.client.get('/api/v1/recovery/imports/'+batch_id+'/reversal-preview',headers=self.headers)

    async def test_new_import_captures_versioned_hashes_without_raw_contact_fields(self):
        receipt=await self.imported();audit=await self.audit(receipt['batch_id'])
        self.assertIn('lineage',audit.new_values)
        lineage=audit.new_values['lineage']
        self.assertEqual(lineage['version'],'recovery-import-postimage-v1')
        self.assertEqual(set(lineage['created_digests']),set(receipt['imported_ids']))
        self.assertTrue(all(len(value)==64 for value in lineage['created_digests'].values()))
        self.assertNotIn('lineage@example.invalid',str(lineage))
        self.assertNotIn('Synthetic lineage contact',str(lineage))

    async def test_owner_assessment_is_read_only_and_does_not_certify_reversal(self):
        receipt=await self.imported()
        before=await self.f.db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.organization_id==self.f.org_a))
        response=await self.assess(receipt['batch_id'])
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        self.assertEqual((response.json()['matched_rows'],response.json()['changed_rows'],response.json()['missing_rows']),(1,0,0))
        self.assertEqual(response.json()['reversal_status'],'UNAVAILABLE')
        self.assertEqual(response.json()['effect_review_status'],'NOT_EVALUATED')
        self.assertNotIn('lineage@example.invalid',response.text)
        after=await self.f.db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.organization_id==self.f.org_a))
        self.assertEqual(before,after)
        lead=await self.f.db.get(Lead,uuid.UUID(receipt['imported_ids'][0]));self.assertIsNone(lead.deleted_at)

    async def test_changed_rows_are_observed_without_rebasing_original_hash(self):
        receipt=await self.imported();audit=await self.audit(receipt['batch_id'])
        original=copy.deepcopy(audit.new_values.get('lineage',{}))
        lead=await self.f.db.get(Lead,uuid.UUID(receipt['imported_ids'][0]));lead.name='Operator changed this row'
        await self.f.db.commit()
        response=await self.assess(receipt['batch_id'])
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual((response.json()['matched_rows'],response.json()['changed_rows']),(0,1))
        await self.f.db.refresh(audit);self.assertEqual(audit.new_values['lineage'],original)
        await self.f.db.refresh(lead);self.assertEqual(lead.name,'Operator changed this row')

    async def test_deleted_rows_are_missing_from_assessment_without_recreation(self):
        receipt=await self.imported();lead=await self.f.db.get(Lead,uuid.UUID(receipt['imported_ids'][0]))
        lead.deleted_at=datetime.now(UTC);await self.f.db.commit()
        response=await self.assess(receipt['batch_id'])
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual((response.json()['matched_rows'],response.json()['missing_rows']),(0,1))
        await self.f.db.refresh(lead);self.assertIsNotNone(lead.deleted_at)

    async def test_historical_missing_lineage_is_unavailable_without_backfill(self):
        batch_id=str(uuid.uuid4())
        self.f.db.add(LeadImportBatch(id=batch_id,organization_id=str(self.f.org_a),user_id=str(self.f.a),
            filename='synthetic-legacy.csv',status='completed',processed_records=0,total_records=0))
        audit=AuditLog(organization_id=self.f.org_a,actor_id=self.f.a,action='recovery.permissioned_import',
            resource_type='lead_import_batch',resource_id=batch_id,
            new_values={'request_hash':'synthetic-legacy-unvalidated','result':{'batch_id':batch_id,'imported_ids':[],'imported_count':0}})
        self.f.db.add(audit);await self.f.db.commit()
        response=await self.assess(batch_id)
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        await self.f.db.refresh(audit);self.assertNotIn('lineage',audit.new_values)

    async def test_agent_cannot_read_workspace_import_assessment(self):
        receipt=await self.imported()
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        await self.f.db.commit()
        response=await self.assess(receipt['batch_id'])
        self.assertEqual(response.status_code,403,response.text)
        self.assertNotIn('Synthetic lineage contact',response.text)

    async def test_foreign_batch_id_is_not_adopted_into_selected_workspace(self):
        batch_id=str(uuid.uuid4())
        self.f.db.add(LeadImportBatch(id=batch_id,organization_id=str(self.f.org_b),user_id=str(self.f.b),
            filename='FOREIGN_PRIVATE_IMPORT.csv',status='completed',processed_records=0,total_records=0))
        await self.f.db.commit()
        response=await self.assess(batch_id)
        self.assertEqual(response.status_code,404,response.text)
        self.assertNotIn('FOREIGN_PRIVATE_IMPORT',response.text)

    async def test_replay_preserves_original_lineage_and_one_receipt(self):
        receipt=await self.imported();audit=await self.audit(receipt['batch_id'])
        original=copy.deepcopy(audit.new_values['lineage'])
        response=await self.f.client.post('/api/v1/recovery/imports',headers=self.headers,json=self.last_payload)
        self.assertEqual(response.status_code,200,response.text)
        self.assertTrue(response.json()['replayed'])
        self.assertEqual(response.json()['batch_id'],receipt['batch_id'])
        await self.f.db.refresh(audit);self.assertEqual(audit.new_values['lineage'],original)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.organization_id==self.f.org_a,AuditLog.action=='recovery.permissioned_import')),1)

    async def test_actorless_capture_and_assessment_deny_before_sql(self):
        statements=[]
        def before(*args):statements.append(True)
        event.listen(self.f.engine.sync_engine,'before_cursor_execute',before)
        try:
            service=ImportLineageService(self.f.db)
            for method,args in [(service.capture,(self.f.org_a,[])),(service.assess,(self.f.org_a,uuid.uuid4()))]:
                with self.subTest(method=method.__name__):
                    with self.assertRaises(HTTPException) as error:await method(*args)
                    self.assertEqual(error.exception.status_code,403)
        finally:event.remove(self.f.engine.sync_engine,'before_cursor_execute',before)
        self.assertEqual(statements,[])

    async def test_bound_assessment_rechecks_role_and_suspension(self):
        receipt=await self.imported();service=ImportLineageService(self.f.db,actor_id=self.f.a)
        self.assertEqual((await service.assess(self.f.org_a,receipt['batch_id']))['matched_rows'],1)
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        await self.f.db.commit()
        with self.subTest('role changed'):
            with self.assertRaises(HTTPException) as error:await service.assess(self.f.org_a,receipt['batch_id'])
            self.assertEqual(error.exception.status_code,403)
        member.role='owner';actor=await self.f.db.get(Broker,self.f.a);actor.onboarding_status='SUSPENDED'
        await self.f.db.commit()
        with self.subTest('suspended'):
            with self.assertRaises(HTTPException) as error:await service.assess(self.f.org_a,receipt['batch_id'])
            self.assertEqual(error.exception.status_code,403)

    async def test_controlled_capture_failure_rolls_back_staged_contacts_and_receipts(self):
        with patch('app.modules.follow_up.import_lineage.row_digest',side_effect=ValueError('Synthetic postimage capture unavailable')):
            response=await self.f.client.post('/api/v1/recovery/imports',headers=self.headers,json={
                'raw_csv':'name,phone,email\nSynthetic capture fault,+12025550202,fault@example.invalid\n',
                'authorized_source':True,'permission_note':'Synthetic controlled capture failure test',
                'idempotency_key':str(uuid.uuid4())})
        self.assertEqual(response.status_code,422,response.text)
        for model,column,value in [(Lead,Lead.organization_id,self.f.org_a),
                (LeadImportBatch,LeadImportBatch.organization_id,str(self.f.org_a)),
                (OutboxEvent,OutboxEvent.tenant_id,str(self.f.org_a))]:
            with self.subTest(model=model.__name__):
                self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(model).where(column==value)),0)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.organization_id==self.f.org_a,AuditLog.action=='recovery.permissioned_import')),0)

    async def test_bound_capture_cannot_hash_foreign_contact_rows(self):
        foreign=Lead(id=uuid.uuid4(),organization_id=self.f.org_b,broker_id=self.f.b,
            name='FOREIGN_PRIVATE_LINEAGE',phone='+12025550203',budget_max=900000)
        self.f.db.add(foreign);await self.f.db.commit()
        service=ImportLineageService(self.f.db,actor_id=self.f.a)
        with self.assertRaises(ValueError):await service.capture(self.f.org_a,[foreign.id])
        with self.assertRaises(HTTPException) as error:await service.capture(self.f.org_b,[])
        self.assertEqual(error.exception.status_code,403)
        await self.f.db.refresh(foreign);self.assertEqual(foreign.budget_max,900000)
