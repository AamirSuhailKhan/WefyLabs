"""Real tenant/CSV intake regressions; import permission is not outreach permission."""
import unittest
import uuid

from v6_fixtures import TenantFixture
from app.models.lead import Lead


class ImportTruthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()

    async def test_unknown_import_currency_is_never_invented_as_inr(self):
        response=await self.f.client.post('/api/v1/onboarding/import/commit',json={'items':[
            {'name':'Synthetic unknown currency','phone':'+12025550123','email':'unknown@example.invalid',
             'budget_max':900000,'property_type':'apartment','preferred_locations':['Synthetic Harbour']} ]})
        self.assertEqual(response.status_code,200,response.text)
        lead=await self.f.db.get(Lead,uuid.UUID(response.json()['imported_ids'][0]))
        self.assertIsNone(lead.budget_currency)
        self.assertEqual(lead.budget_max,900000)
        self.assertEqual(lead.property_type,'apartment')
        self.assertEqual(lead.preferred_locations,['Synthetic Harbour'])
        from app.models.property_models import PropertyListing
        self.f.db.add(PropertyListing(organization_id=self.f.org_a,broker_id=self.f.a,
            title='Synthetic owned INR listing',description='Synthetic only',currency_code='INR',
            price=800000,area_value=1000,property_type='apartment',locality='Synthetic Harbour',status='available'))
        await self.f.db.commit()
        matches=await self.f.client.post(f'/api/v1/leads/{lead.id}/recommendations/generate',json={'lead_id':str(lead.id)})
        self.assertEqual(matches.status_code,200,matches.text)
        self.assertEqual(matches.json()['items'],[])

    async def test_csv_preview_and_commit_preserve_explicit_email_and_currency(self):
        raw='name,phone,email,budget_max,currency,property_type,locations\nSynthetic import,+12025550124,import@example.invalid,900000,AED,apartment,Synthetic Harbour\n'
        preview=await self.f.client.post('/api/v1/onboarding/import/preview',content=raw,headers={'Content-Type':'text/plain'})
        self.assertEqual(preview.status_code,200,preview.text)
        items=preview.json()['preview_items']
        self.assertEqual(items[0].get('email'),'import@example.invalid')
        self.assertEqual(items[0].get('currency'),'AED')
        response=await self.f.client.post('/api/v1/onboarding/import/commit',json={'items':items})
        self.assertEqual(response.status_code,200,response.text)
        lead=await self.f.db.get(Lead,uuid.UUID(response.json()['imported_ids'][0]))
        self.assertEqual(lead.budget_currency,'AED')
        self.assertEqual(lead.email,'import@example.invalid')

    async def test_permissioned_import_reconciles_all_rows_beyond_preview_and_replays_without_duplicates(self):
        from sqlalchemy import func,select
        raw='name,phone,email,currency,budget_max\n'+''.join(
            f'Synthetic row{i},+1202555{100+i:04},row{i}@example.invalid,USD,900000\n' for i in range(12))
        payload={'raw_csv':raw,'authorized_source':True,'permission_note':'Synthetic operator has permission to import this test fixture',
            'idempotency_key':str(uuid.uuid4())}
        for replay in [False,True]:
            response=await self.f.client.post('/api/v1/recovery/imports',json=payload)
            self.assertEqual(response.status_code,200,response.text)
            receipt=response.json()
            self.assertEqual(receipt['total_rows'],12)
            self.assertEqual(receipt['imported_count'],12)
            self.assertEqual(receipt['replayed'],replay)
            self.assertEqual(receipt['outreach_consent'],'NOT_GRANTED_BY_IMPORT')
        count=await self.f.db.scalar(select(func.count()).select_from(Lead).where(Lead.organization_id == self.f.org_a))
        self.assertEqual(count,12)
        payload['raw_csv']=raw.replace('900000','910000')
        self.assertEqual((await self.f.client.post('/api/v1/recovery/imports',json=payload)).status_code,409)

    async def test_source_permission_is_required_and_invalid_csv_cannot_partially_write(self):
        from sqlalchemy import func,select
        payload={'raw_csv':'name,phone\nSynthetic valid,+12025550129\nSynthetic invalid,\n',
            'authorized_source':False,'permission_note':'Synthetic permission test fixture','idempotency_key':str(uuid.uuid4())}
        self.assertEqual((await self.f.client.post('/api/v1/recovery/imports',json=payload)).status_code,422)
        payload['authorized_source']=True
        response=await self.f.client.post('/api/v1/recovery/imports',json=payload)
        self.assertEqual(response.status_code,422,response.text)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(Lead).where(
            Lead.organization_id == self.f.org_a)),0)

    async def test_permissioned_import_keeps_first_seen_location_order_without_inventing_rank(self):
        locations=['Synthetic Harbour','Synthetic North','Synthetic East','Synthetic West',
            'Synthetic South','Synthetic Central','Synthetic Lakes','Synthetic Hills']
        for index,ordered in enumerate([locations,list(reversed(locations))]):
            with self.subTest(source_order=index):
                raw='name,phone,currency,locations\nSynthetic source order,+1202555018'+str(index)+',USD,'+';'.join(ordered+[ordered[0]])+'\n'
                response=await self.f.client.post('/api/v1/recovery/imports',json={
                    'raw_csv':raw,'authorized_source':True,
                    'permission_note':'Synthetic operator source-order regression; no real contact or outreach rights',
                    'idempotency_key':str(uuid.uuid4())})
                self.assertEqual(response.status_code,200,response.text)
                lead=await self.f.db.get(Lead,uuid.UUID(response.json()['imported_ids'][0]))
                self.assertEqual(lead.preferred_locations,ordered)
