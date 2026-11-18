"""Synthetic persisted FX rows and source-referenced currency precision boundaries."""
import unittest
from datetime import UTC,date,datetime,timedelta
from decimal import Decimal

from sqlalchemy import delete,select
from v6_fixtures import TenantFixture
from app.models.global_models import Currency,ExchangeRate,ExchangeRateSnapshot
from app.modules.global_.currencies.money import Money,FXUnavailableError
from app.modules.global_.currencies.exchange_rate_service import ExchangeRateService,_rate_cache


class FXPrecisionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.previous_cache=dict(_rate_cache);_rate_cache.clear()
        self.addCleanup(self.restore_cache)
        self.service=ExchangeRateService(self.f.db)
        for code,digits in [('USD',2),('JPY',0),('KWD',3),('CLF',4)]:
            row=await self.f.db.scalar(select(Currency).where(Currency.code==code))
            if row is None:
                row=Currency(code=code,name='Synthetic '+code,native_name='Synthetic '+code,
                    symbol=code,symbol_native=code,decimal_digits=digits,is_active=True)
                self.f.db.add(row)
            else:row.decimal_digits=digits;row.is_active=True
        for model in [ExchangeRate,ExchangeRateSnapshot]:
            await self.f.db.execute(delete(model).where(model.base_currency.in_(['USD','JPY','KWD','CLF']),
                model.quote_currency.in_(['USD','JPY','KWD','CLF'])))
        await self.f.db.flush()

    def restore_cache(self):
        _rate_cache.clear();_rate_cache.update(self.previous_cache)

    async def current_rate(self,target,rate='1.23456789'):
        row=ExchangeRate(base_currency='USD',quote_currency=target,rate=Decimal(rate),
            provider='synthetic-local',valid_from=datetime.now(UTC)-timedelta(seconds=5),is_active=True)
        self.f.db.add(row);await self.f.db.flush();return row

    async def test_display_uses_the_published_zero_three_and_four_digit_reference(self):
        # SIX List One, published2026-09-17; retrieved primary reference artifact.
        for code,expected,digits in [('JPY','123',0),('KWD','123.457',3),('CLF','123.4568',4)]:
            with self.subTest(code=code):
                result=Money.of('123.45678',code).rounded()
                self.assertEqual(result.decimal_digits,digits);self.assertEqual(result.amount,Decimal(expected))

    async def test_unknown_and_not_applicable_precision_never_default_to_two(self):
        for code in ['ZZZ','XAU','XXX']:
            with self.subTest(code=code),self.assertRaises(ValueError):Money.of('1.2345',code).rounded()
        with self.assertRaises(ValueError):Money.of('1.2345','JPY',decimal_digits=2)

    async def test_current_conversion_quantizes_to_actual_target_precision(self):
        for target,expected,digits in [('JPY','1',0),('KWD','1.235',3),('CLF','1.2346',4)]:
            await self.current_rate(target)
            result=await self.service.convert(Money.of('1','USD'),target)
            with self.subTest(target=target):
                self.assertEqual(result.converted.amount,Decimal(expected))
                self.assertEqual(result.converted.decimal_digits,digits)
                self.assertIn('currency_precision',result.to_dict())

    async def test_conflicting_or_inactive_registry_metadata_blocks_conversion(self):
        await self.current_rate('JPY');row=await self.f.db.scalar(select(Currency).where(Currency.code=='JPY'))
        row.decimal_digits=2;await self.f.db.flush()
        with self.assertRaises(FXUnavailableError):await self.service.convert(Money.of('1','USD'),'JPY')
        row.decimal_digits=0;row.is_active=False;await self.f.db.flush()
        with self.assertRaises(FXUnavailableError):await self.service.convert(Money.of('1','USD'),'JPY')

    async def test_cache_cannot_authorize_a_rate_with_no_current_database_evidence(self):
        _rate_cache[('USD','JPY')]=(Decimal('2'),datetime.now(UTC),'synthetic-cache')
        with self.assertRaises(FXUnavailableError):await self.service.convert(Money.of('1','USD'),'JPY')

    async def test_deactivated_rate_is_not_reused_from_an_earlier_successful_read(self):
        row=await self.current_rate('JPY')
        await self.service.convert(Money.of('1','USD'),'JPY')
        row.is_active=False;await self.f.db.flush()
        with self.assertRaises(FXUnavailableError):await self.service.convert(Money.of('1','USD'),'JPY')

    async def test_exact_historical_conversion_uses_target_precision(self):
        day=datetime.now(UTC).date()-timedelta(days=1)
        self.f.db.add(ExchangeRateSnapshot(base_currency='USD',quote_currency='KWD',rate=Decimal('1.23456789'),
            snapshot_date=day,provider='synthetic-local'))
        await self.f.db.flush()
        result=await self.service.convert_historical(Money.of('1','USD'),'KWD',day)
        self.assertEqual(result.converted.amount,Decimal('1.235'));self.assertEqual(result.converted.decimal_digits,3)

    async def test_nearest_historical_date_is_not_silently_accepted_as_exact(self):
        day=datetime.now(UTC).date()-timedelta(days=3)
        self.f.db.add(ExchangeRateSnapshot(base_currency='USD',quote_currency='KWD',rate=Decimal('1.23456789'),
            snapshot_date=day+timedelta(days=1),provider='synthetic-local'))
        await self.f.db.flush()
        with self.assertRaises(FXUnavailableError):await self.service.convert_historical(Money.of('1','USD'),'KWD',day)

    async def test_unknown_identity_is_not_invented_currency_parity(self):
        result=await self.service.get_rate('ZZZ','ZZZ')
        self.assertEqual(result.status,'FX_UNAVAILABLE')

    async def test_reference_is_immutable_and_corruption_fails_closed(self):
        import io,json
        from types import SimpleNamespace
        from unittest.mock import patch
        from app.core.domain import currency_reference as reference
        values=reference.configured_minor_units();self.assertEqual(len(values),165)
        with self.assertRaises(TypeError):values['JPY']=2
        source=reference.REFERENCE_PATH.read_bytes()
        for content in [b'not JSON',b'x'*65537,
            json.dumps(dict(json.loads(source),published='2027-01-01')).encode()]:
            reference._reference.cache_clear()
            try:
                with patch.object(reference,'REFERENCE_PATH',SimpleNamespace(open=lambda *args:io.BytesIO(content))):
                    with self.assertRaises(ValueError):reference.minor_unit_exponent('JPY')
            finally:reference._reference.cache_clear()
        self.assertEqual(reference.minor_unit_exponent('JPY'),0)

    async def test_reference_integrity_is_stable_across_checkout_line_endings(self):
        import io
        from types import SimpleNamespace
        from unittest.mock import patch
        from app.core.domain import currency_reference as reference
        source=reference.REFERENCE_PATH.read_bytes().replace(b'\r\n',b'\n')
        for content in [source,source.replace(b'\n',b'\r\n')]:
            reference._reference.cache_clear()
            try:
                with patch.object(reference,'REFERENCE_PATH',SimpleNamespace(open=lambda *args:io.BytesIO(content))):
                    self.assertEqual(reference.minor_unit_exponent('JPY'),0)
            finally:reference._reference.cache_clear()

    async def test_nonfinite_nonpositive_and_expired_current_rates_are_unavailable(self):
        row=await self.current_rate('JPY')
        for value in ['NaN','0','-1']:
            row.rate=Decimal(value);await self.f.db.flush()
            with self.subTest(value=value),self.assertRaises(FXUnavailableError):
                await self.service.convert(Money.of('1','USD'),'JPY')
        row.rate=Decimal('1');row.valid_until=datetime.now(UTC)-timedelta(seconds=1)
        await self.f.db.flush()
        with self.assertRaises(FXUnavailableError):await self.service.convert(Money.of('1','USD'),'JPY',allow_stale=True)

    async def test_missing_source_configuration_and_predated_precision_do_not_produce_a_result(self):
        await self.current_rate('JPY')
        source=await self.f.db.scalar(select(Currency).where(Currency.code=='USD'))
        source.is_active=False;await self.f.db.flush()
        with self.assertRaises(FXUnavailableError):await self.service.convert(Money.of('1','USD'),'JPY')
        source.is_active=True
        day=date(2026,1,1)
        self.f.db.add(ExchangeRateSnapshot(base_currency='USD',quote_currency='KWD',rate=Decimal('1.2'),
            snapshot_date=day,provider='synthetic-local'))
        await self.f.db.flush()
        with self.assertRaises(FXUnavailableError):await self.service.convert_historical(Money.of('1','USD'),'KWD',day)

    async def test_invalid_rate_upsert_cannot_deactivate_existing_valid_evidence(self):
        row=await self.current_rate('JPY','2')
        with self.assertRaises(ValueError):
            await self.service.upsert_rate('USD','JPY',Decimal('NaN'),'synthetic-local')
        await self.f.db.refresh(row)
        self.assertTrue(row.is_active);self.assertEqual(row.rate,Decimal('2'))

    async def test_rate_storage_rounding_and_unscoped_overrides_are_not_silent(self):
        row=await self.current_rate('JPY','2')
        for changes in [{'rate':Decimal('0')},{'rate':Decimal('-1')},{'rate':Decimal('1e12')},
            {'rate':Decimal('1.234567891')},{'rate':True},{'provider':''},{'provider':'x'*51},
            {'rate_type':'ORGANIZATION'},{'rate_type':[]},{'provider':'bad\nsource'},{'base_currency':'ZZZ'}]:
            values=dict(base_currency='USD',quote_currency='JPY',rate=Decimal('1.2'),provider='synthetic-local')
            values.update(changes)
            with self.subTest(changes=list(changes)),self.assertRaises(ValueError):await self.service.upsert_rate(**values)
        await self.f.db.refresh(row);self.assertTrue(row.is_active);self.assertEqual(row.rate,Decimal('2'))

    async def test_valid_configured_upsert_is_usable_and_caller_rollback_restores_it(self):
        old=await self.current_rate('JPY','2');await self.f.db.commit();old_id=old.id
        created=await self.service.upsert_rate('USD','JPY',Decimal('3'),'synthetic-local',rate_type='MANUAL')
        new_id=created.id
        result=await self.service.convert(Money.of('1','USD'),'JPY')
        self.assertEqual(result.converted.amount,Decimal('3'));self.assertEqual(result.rate_type,'RECORDED_CURRENT')
        await self.f.db.rollback()
        original=await self.f.db.scalar(select(ExchangeRate).where(ExchangeRate.id==old_id))
        self.assertTrue(original.is_active);self.assertEqual(original.rate,Decimal('2'))
        self.assertIsNone(await self.f.db.get(ExchangeRate,new_id))
