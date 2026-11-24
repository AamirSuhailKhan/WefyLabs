"""Actual PG/JWT creation and reads preserve finite amounts and currency unknowns."""
import unittest
import uuid
from decimal import Decimal

import httpx

import test_v6_unit_creation_boundary as creation_fixtures
from app.main import app
from app.models.inventory_models import ProjectUnit


class UnitRecordedAmountTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=creation_fixtures.UnitCreationBoundaryTests.asyncSetUp
    counts=creation_fixtures.UnitCreationBoundaryTests.counts

    async def request(self,values):
        # Observe an actual500response as well as persisted state when the old
        # endpoint commits before failing to serialize a non-finite number.
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,raise_app_exceptions=False),
            base_url='http://v6.local',headers=dict(self.f.client.headers)) as client:
            return await client.post(f'/api/v1/inventory/projects/{self.project_id}/units',
                headers=self.headers,json=values)

    def payload(self,**extra):
        return dict(unit_number='Synthetic money',unit_type='apartment',currency='USD',**extra)

    async def test_currency_is_explicit_and_never_invented_from_defaults(self):
        before=await self.counts()
        body=self.payload(total_price='1.00');body.pop('currency')
        response=await self.request(body)
        with self.subTest('status'):
            self.assertEqual(response.status_code,422,response.text)
        with self.subTest('effects'):
            self.assertEqual(await self.counts(),before)

    async def test_unknown_unquoted_and_malformed_currency_is_not_a_price_label(self):
        for code in ['XYZ','XAU','',None,True]:
            with self.subTest(code=code):
                before=await self.counts();body=self.payload(total_price='1.00');body['currency']=code
                response=await self.request(body)
                self.assertEqual(response.status_code,422,response.text)
                self.assertEqual(await self.counts(),before)

    async def test_nonfinite_amount_never_causes_committed_row_and_failed_response(self):
        before=await self.counts();response=await self.request(self.payload(total_price='NaN'))
        with self.subTest('status'):
            self.assertEqual(response.status_code,422,response.text)
        with self.subTest('effects'):
            self.assertEqual(await self.counts(),before)

    async def test_amount_inputs_are_finite_nonnegative_bounded_and_never_rounded(self):
        for value in ['Infinity','-1','1.00001','10000000000000000',True,1.25,{'value':'1'}]:
            with self.subTest(value=value):
                before=await self.counts();response=await self.request(self.payload(total_price=value))
                self.assertEqual(response.status_code,422,response.text)
                self.assertEqual(await self.counts(),before)

    async def test_every_unit_amount_field_rejects_nonfinite_before_effects(self):
        for key in ['base_price','price_per_sqft','floor_rise_amount','amenity_charges','parking_charges']:
            with self.subTest(field=key):
                before=await self.counts();response=await self.request(self.payload(**{key:'NaN'}))
                self.assertEqual(response.status_code,422,response.text)
                self.assertEqual(await self.counts(),before)

    async def test_exact_large_amount_survives_creation_list_and_detail_without_float(self):
        response=await self.request(self.payload(total_price='9007199254740993.12'))
        self.assertEqual(response.status_code,201,response.text)
        unit=await self.f.db.get(ProjectUnit,uuid.UUID(response.json()['id']))
        self.assertEqual(unit.total_price,Decimal('9007199254740993.1200'))
        listing=await self.f.client.get(f'/api/v1/inventory/projects/{self.project_id}/units',headers=self.headers)
        detail=await self.f.client.get(f'/api/v1/inventory/units/{unit.id}',headers=self.headers)
        self.assertEqual(listing.status_code,200,listing.text);self.assertEqual(detail.status_code,200,detail.text)
        row=next(x for x in listing.json()['items'] if x['id']==str(unit.id))
        for name,payload in [('create',response.json()),('list',row),('detail',detail.json())]:
            with self.subTest(projection=name):
                self.assertEqual(payload['total_price'],'9007199254740993.1200')
                self.assertEqual(payload['currency'],'USD')
                self.assertEqual(payload['price_evidence_status'],'RECORDED_UNVERIFIED')
                self.assertEqual(payload['currency_basis'],'STORED_LABEL_UNVERIFIED')

    async def test_explicit_zero_remains_zero_and_missing_amount_remains_null(self):
        response=await self.request(self.payload(total_price='0',base_price=0))
        self.assertEqual(response.status_code,201,response.text)
        unit=await self.f.db.get(ProjectUnit,uuid.UUID(response.json()['id']))
        self.assertEqual(unit.total_price,Decimal('0'));self.assertEqual(unit.base_price,Decimal('0'))
        self.assertEqual(response.json()['total_price'],'0.0000')
        empty=await self.request(self.payload())
        self.assertEqual(empty.status_code,201,empty.text)
        self.assertIsNone(empty.json()['total_price'])
        self.assertEqual(empty.json()['price_evidence_status'],'UNAVAILABLE')

    async def test_total_amount_uses_declared_minor_units_without_guessing(self):
        body=self.payload(total_price='1.5');body['currency']='JPY'
        before=await self.counts();response=await self.request(body)
        self.assertEqual(response.status_code,422,response.text)
        self.assertEqual(await self.counts(),before)
        body['currency']='KWD';body['total_price']='1.234'
        response=await self.request(body)
        self.assertEqual(response.status_code,201,response.text)
        self.assertEqual(response.json()['total_price'],'1.2340')
        self.assertEqual(response.json()['currency'],'KWD')

    async def test_legacy_nonfinite_rows_are_unavailable_on_list_and_detail(self):
        unit=ProjectUnit(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            project_id=self.project_id,unit_code='LEGACY-'+uuid.uuid4().hex,unit_number='Legacy unknown',
            unit_type='apartment',currency='USD',total_price=Decimal('NaN'))
        self.f.db.add(unit);await self.f.db.commit()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,raise_app_exceptions=False),
            base_url='http://v6.local',headers=dict(self.f.client.headers)) as client:
            for path in [f'/api/v1/inventory/projects/{self.project_id}/units',f'/api/v1/inventory/units/{unit.id}']:
                with self.subTest(path=path):
                    response=await client.get(path,headers=self.headers)
                    self.assertEqual(response.status_code,200,response.text)
                    body=response.json()
                    row=next(x for x in body['items'] if x['id']==str(unit.id)) if 'items' in body else body
                    self.assertIsNone(row['total_price']);self.assertEqual(row['price_evidence_status'],'UNAVAILABLE')

    async def test_dashboard_does_not_sum_unverified_mixed_currency_prices_as_one_value(self):
        for code in ['USD','JPY']:
            self.f.db.add(ProjectUnit(organization_id=self.f.org_a,broker_id=self.f.a,
                project_id=self.project_id,unit_code='MIXED-'+uuid.uuid4().hex,unit_number=code,
                unit_type='apartment',currency=code,total_price=Decimal('100')))
        await self.f.db.commit()
        response=await self.f.client.get('/api/v1/inventory/dashboard',headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        self.assertIsNone(response.json()['total_inventory_value'])
        self.assertIsNone(response.json()['avg_price_per_sqft'])
        self.assertEqual(response.json()['financial_evidence_status'],'UNAVAILABLE')

    async def test_read_projection_does_not_rewrite_legacy_source_values(self):
        unit=ProjectUnit(id=uuid.uuid4(),organization_id=self.f.org_a,broker_id=self.f.a,
            project_id=self.project_id,unit_code='LEGACY-'+uuid.uuid4().hex,unit_number='Unknown currency',
            unit_type='apartment',currency='XYZ',total_price=Decimal('100'))
        self.f.db.add(unit);await self.f.db.commit()
        response=await self.f.client.get(f'/api/v1/inventory/units/{unit.id}',headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        self.assertIsNone(response.json()['currency']);self.assertIsNone(response.json()['total_price'])
        self.assertEqual(response.json()['price_evidence_status'],'UNAVAILABLE')
        await self.f.db.refresh(unit)
        self.assertEqual((unit.currency,unit.total_price),('XYZ',Decimal('100')))
