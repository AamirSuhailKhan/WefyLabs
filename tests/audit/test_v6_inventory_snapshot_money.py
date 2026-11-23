"""Stock snapshots cannot invent comparable currencies, precision or price evidence."""
import json
import unittest
import uuid
from datetime import UTC,datetime
from decimal import Decimal
import test_v6_unit_reservations as fixtures
from app.models.inventory_models import ProjectUnit,InventoryAvailabilitySnapshot
from app.modules.inventory.service import InventorySnapshotService


class InventorySnapshotMoneyTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.UnitReservationTests.asyncSetUp

    async def priced(self,currency,amount):
        self.unit.currency=currency;self.unit.total_price=None if amount is None else Decimal(amount)
        await self.f.db.commit()

    async def add_unit(self,currency,amount,**changes):
        values=dict(organization_id=self.f.org_a,broker_id=self.f.a,project_id=self.project_id,
            unit_code='SYNTHETIC-'+uuid.uuid4().hex,unit_number='X',unit_type='apartment',
            inventory_status='available',currency=currency,total_price=None if amount is None else Decimal(amount))
        values.update(changes);unit=ProjectUnit(**values);self.f.db.add(unit);await self.f.db.commit();return unit

    async def snapshot(self):
        snap=await InventorySnapshotService(self.f.db).materialize_snapshot(self.f.org_a,self.project_id)
        await self.f.db.commit();return snap

    async def test_recorded_currency_is_not_replaced_by_inr(self):
        await self.priced('JPY','1200000')
        price=(await self.snapshot()).price_range_available
        self.assertEqual(price['currency'],'JPY')
        self.assertEqual(price['status'],'RECORDED_UNVERIFIED')
        self.assertIsInstance(price['min'],str)

    async def test_exact_large_decimal_survives_storage_and_json_without_float_loss(self):
        expected=Decimal('9007199254740993.12');await self.priced('USD',str(expected))
        price=(await self.snapshot()).price_range_available
        self.assertIsInstance(price['min'],str);self.assertIsInstance(price['max'],str)
        self.assertEqual(Decimal(price['min']),expected);self.assertEqual(Decimal(price['max']),expected)
        json.dumps(price,allow_nan=False)

    async def test_mixed_currencies_never_form_a_numeric_range(self):
        await self.priced('USD','100');await self.add_unit('INR','9000')
        price=(await self.snapshot()).price_range_available
        self.assertEqual(price['status'],'UNAVAILABLE')
        self.assertIsNone(price['min']);self.assertIsNone(price['max']);self.assertIsNone(price['currency'])

    async def test_missing_price_is_not_silently_omitted_from_the_population(self):
        await self.priced('USD',None);await self.add_unit('USD','100')
        price=(await self.snapshot()).price_range_available
        self.assertEqual(price['status'],'UNAVAILABLE');self.assertIsNone(price['min'])
        self.assertEqual(price['available_unit_count'],2);self.assertEqual(price['priced_unit_count'],1)

    async def test_unknown_precision_nonfinite_and_negative_amounts_remain_unavailable(self):
        for currency,amount in [('XYZ','100'),('XAU','100'),('USD','-1'),('USD','NaN'),('USD','1.2345')]:
            with self.subTest(currency=currency,amount=amount):
                try:
                    await self.priced(currency,amount)
                    price=(await self.snapshot()).price_range_available
                    self.assertEqual(price['status'],'UNAVAILABLE');self.assertIsNone(price['min'])
                finally:
                    await self.f.db.rollback();await self.f.db.refresh(self.unit)

    async def test_zero_is_a_recorded_value_and_not_a_missing_price(self):
        await self.priced('USD','0')
        price=(await self.snapshot()).price_range_available
        self.assertEqual(price['status'],'RECORDED_UNVERIFIED')
        self.assertEqual(Decimal(price['min']),0);self.assertEqual(price['priced_unit_count'],1)

    async def test_malformed_foreign_parent_link_does_not_affect_counts_or_price(self):
        await self.priced('USD','100')
        await self.add_unit('INR','1',organization_id=self.f.org_b,broker_id=self.f.b)
        snap=await self.snapshot()
        self.assertEqual(snap.total_units,1);self.assertEqual(snap.price_range_available['currency'],'USD')
        self.assertEqual(Decimal(str(snap.price_range_available['min'])),100)

    async def test_legacy_price_guess_is_not_presented_or_rewritten_as_new_evidence(self):
        legacy={'min':1.25,'max':10.5,'currency':'INR'}
        snap=InventoryAvailabilitySnapshot(organization_id=self.f.org_a,project_id=self.project_id,
            snapshot_at=datetime.now(UTC),total_units=1,available_units=1,price_range_available=legacy)
        self.f.db.add(snap);await self.f.db.commit()
        response=await self.f.client.get(f'/api/v1/inventory/projects/{self.project_id}/availability',
            headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)})
        self.assertEqual(response.status_code,200,response.text)
        price=response.json()['price_range_available']
        self.assertEqual(price['status'],'UNAVAILABLE');self.assertIsNone(price['min'])
        self.assertEqual(response.headers.get('cache-control'),'no-store')
        await self.f.db.refresh(snap);self.assertEqual(snap.price_range_available,legacy)

    async def test_deleted_project_cannot_expose_a_retained_snapshot(self):
        await self.priced('USD','100');await self.snapshot()
        self.project.deleted_at=datetime.now(UTC);await self.f.db.commit()
        response=await self.f.client.get(f'/api/v1/inventory/projects/{self.project_id}/availability',
            headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)})
        self.assertEqual(response.status_code,404,response.text)

    async def test_summary_status_never_promotes_stored_prices_to_verified_market_evidence(self):
        await self.priced('USD','100');await self.add_unit('USD','200')
        price=(await self.snapshot()).price_range_available
        self.assertEqual(price['status'],'RECORDED_UNVERIFIED')
        self.assertEqual(price['available_unit_count'],2);self.assertEqual(price['priced_unit_count'],2)
        self.assertFalse(price['fx_applied']);self.assertIsNone(price['confidence'])

    async def test_interior_fractional_conflict_cannot_hide_between_valid_endpoints(self):
        await self.priced('USD','1');await self.add_unit('USD','3');await self.add_unit('USD','2.1234')
        price=(await self.snapshot()).price_range_available
        self.assertEqual(price['status'],'UNAVAILABLE')
        self.assertEqual(price['reason'],'AMOUNT_PRECISION_CONFLICT');self.assertIsNone(price['min'])

    async def test_versioned_malformed_json_and_boolean_population_never_become_price_evidence(self):
        await self.priced('USD','100');snap=await self.snapshot();original=dict(snap.price_range_available)
        for mutation in [{'status':'UNAVAILABLE','reason':['untrusted']},
            {'available_unit_count':True},{'min':100.0},{'max_fractional_digits':-1}]:
            with self.subTest(mutation=mutation):
                snap.price_range_available=original|mutation;await self.f.db.commit()
                response=await self.f.client.get(f'/api/v1/inventory/projects/{self.project_id}/availability',
                    headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)})
                self.assertEqual(response.status_code,200,response.text)
                value=response.json()['price_range_available']
                self.assertEqual(value['status'],'UNAVAILABLE');self.assertIsNone(value['min'])

    async def test_no_available_units_is_not_a_zero_valued_price_range(self):
        await self.priced('USD','100');self.unit.inventory_status='reserved';await self.f.db.commit()
        snap=await self.snapshot();price=snap.price_range_available
        self.assertEqual(snap.available_units,0);self.assertEqual(price['priced_unit_count'],0)
        self.assertEqual(price['status'],'UNAVAILABLE');self.assertIsNone(price['min'])
