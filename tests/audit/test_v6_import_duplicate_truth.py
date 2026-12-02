"""Actual PG/JWT CSV duplicates must not hide edits behind skipped receipts."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from sqlalchemy import func, select

from v6_fixtures import TenantFixture
from app.models.lead import Lead
from app.models.ingestion_models import LeadImportBatch
from app.models.audit_log import AuditLog
from app.models.outbox_models import OutboxEvent


class ImportDuplicateTruthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        self.original_time=datetime.now(UTC)-timedelta(days=3)
        self.existing=Lead(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            name='Unnamed Lead',phone='+12025550140',email='existing@example.invalid',
            budget_max=100000,budget_currency='USD',updated_at=self.original_time)
        self.foreign=Lead(id=uuid.uuid4(),organization_id=self.f.org_b,broker_id=self.f.b,
            name='FOREIGN_PRIVATE_CONTACT',phone='+12025550142',email='foreign@example.invalid',
            budget_max=200000,budget_currency='USD',updated_at=self.original_time)
        self.f.db.add_all([self.existing,self.foreign]);await self.f.db.commit()

    async def unchanged(self):
        await self.f.db.refresh(self.existing)
        for field,expected in [('name','Unnamed Lead'),('phone','+12025550140'),
                ('email','existing@example.invalid'),('budget_max',100000),
                ('budget_currency','USD'),('updated_at',self.original_time)]:
            with self.subTest(field=field):self.assertEqual(getattr(self.existing,field),expected)

    async def import_csv(self, raw):
        return await self.f.client.post('/api/v1/recovery/imports',headers=self.headers,json={
            'raw_csv':raw,'authorized_source':True,'permission_note':'Synthetic source permission; no outreach authority',
            'idempotency_key':str(uuid.uuid4())})

    async def test_preview_counts_existing_email_match_without_mutation(self):
        raw='name,phone,email,currency,budget_max\nReplacement CSV name,+12025550141,existing@example.invalid,USD,900000\n'
        response=await self.f.client.post('/api/v1/onboarding/import/preview',headers={**self.headers,'Content-Type':'text/plain'},content=raw)
        self.assertEqual(response.status_code,200,response.text)
        with self.subTest('duplicate count'):self.assertEqual(response.json()['duplicate_rows_count'],1)
        with self.subTest('valid count'):self.assertEqual(response.json()['valid_rows_count'],0)
        await self.unchanged()

    async def test_permissioned_skipped_email_row_does_not_modify_existing_contact(self):
        response=await self.import_csv('name,phone,email,currency,budget_max\nReplacement CSV name,+12025550141,existing@example.invalid,USD,900000\n')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['imported_count'],0)
        self.assertEqual(response.json()['duplicate_count'],1)
        self.assertEqual(response.json()['imported_ids'],[])
        await self.unchanged()

    async def test_direct_commit_rechecks_existing_phone_before_canonical_merge(self):
        response=await self.f.client.post('/api/v1/onboarding/import/commit',headers=self.headers,json={'items':[
            {'name':'Replacement CSV name','phone':self.existing.phone,'email':'replacement@example.invalid',
             'currency':'USD','budget_max':900000}]})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['imported_count'],0)
        self.assertEqual(response.json()['skipped_count'],1)
        await self.unchanged()

    async def test_repeated_email_in_one_batch_keeps_first_row_without_reengagement(self):
        raw=('name,phone,email,currency,budget_max\n'
            'First CSV row,+12025550143,within@example.invalid,USD,300000\n'
            'Second CSV row,+12025550144,within@example.invalid,USD,900000\n')
        response=await self.import_csv(raw)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual((response.json()['imported_count'],response.json()['duplicate_count']),(1,1))
        lead=await self.f.db.get(Lead,uuid.UUID(response.json()['imported_ids'][0]))
        self.assertEqual(lead.budget_max,300000)
        self.assertEqual(lead.phone,'+12025550143')

    async def test_foreign_email_match_is_not_disclosed_or_adopted(self):
        response=await self.import_csv('name,phone,email,currency,budget_max\nOwn CSV row,+12025550145,foreign@example.invalid,USD,300000\n')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual((response.json()['imported_count'],response.json()['duplicate_count']),(1,0))
        self.assertNotIn('FOREIGN_PRIVATE_CONTACT',response.text)
        lead=await self.f.db.scalar(select(Lead).where(Lead.id==uuid.UUID(response.json()['imported_ids'][0])))
        self.assertEqual(lead.organization_id,self.f.org_a)
        await self.f.db.refresh(self.foreign)
        self.assertEqual((self.foreign.name,self.foreign.budget_max),('FOREIGN_PRIVATE_CONTACT',200000))

    async def test_email_matching_normalizes_case_and_surrounding_space(self):
        for email in ['EXISTING@EXAMPLE.INVALID',' existing@example.invalid ']:
            with self.subTest(email=email):
                raw=f'name,phone,email\nCSV row,+12025550146,{email}\n'
                response=await self.f.client.post('/api/v1/onboarding/import/preview',
                    headers={**self.headers,'Content-Type':'text/plain'},content=raw)
                self.assertEqual(response.status_code,200,response.text)
                self.assertEqual(response.json()['duplicate_rows_count'],1)
                self.assertEqual(response.json()['valid_rows_count'],0)
        await self.unchanged()

    async def test_malformed_direct_items_are_rejected_before_duplicate_skip(self):
        for extra in [{'email':{}},{'phone':{}}]:
            with self.subTest(extra=extra):
                response=await self.f.client.post('/api/v1/onboarding/import/commit',headers=self.headers,
                    json={'items':[{'name':'CSV row','phone':'+12025550140',**extra}]})
                self.assertEqual(response.status_code,400,response.text)
        await self.unchanged()

    async def test_controlled_late_duplicate_rolls_back_real_staged_rows_and_receipts(self):
        from app.modules.lead_acquisition.services.universal_intake_service import UniversalIntakeService
        real_ingest=UniversalIntakeService.ingest_lead
        async def late_duplicate(service,*args,**kwargs):
            result=await real_ingest(service,*args,**kwargs)
            return result.model_copy(update={'is_duplicate':True})
        with patch.object(UniversalIntakeService,'ingest_lead',late_duplicate):
            response=await self.import_csv('name,phone,email,currency,budget_max\nNew row,+12025550147,new-row@example.invalid,USD,300000\n')
        self.assertEqual(response.status_code,422,response.text)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Lead).where(
            Lead.organization_id==self.f.org_a)),1)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(LeadImportBatch).where(
            LeadImportBatch.organization_id==str(self.f.org_a))),0)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.action=='recovery.permissioned_import',AuditLog.organization_id==self.f.org_a)),0)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(OutboxEvent).where(
            OutboxEvent.tenant_id==str(self.f.org_a))),0)
        await self.unchanged()
