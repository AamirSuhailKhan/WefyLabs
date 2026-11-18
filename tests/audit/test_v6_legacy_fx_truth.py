"""Legacy helpers must not invent currencies, exchange quotes or market evidence."""
import unittest
import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.modules.enrichment.normalizers.currency_normalizer import CurrencyNormalizer
from app.modules.enrichment.classifiers.budget_classifier import BudgetClassifier
from app.modules.enrichment.service import LeadEnrichmentService


class LegacyMoneyParsingTests(unittest.TestCase):
    def test_missing_currency_is_not_default_aed(self):
        result=CurrencyNormalizer.normalize(1000)
        self.assertIsNone(result['currency']);self.assertIsNone(result['amount_aed']);self.assertIsNone(result['amount_usd'])

    def test_ambiguous_dollar_symbol_does_not_establish_usd(self):
        result=CurrencyNormalizer.normalize('$500k')
        self.assertIsNone(result['currency']);self.assertIsNone(result['amount_aed']);self.assertIsNone(result['amount_usd'])

    def test_explicit_currency_only_establishes_identity_amount_not_a_cross_rate(self):
        for raw,code,amount,key,unknown in [('1.5M AED','AED','1500000','amount_aed','amount_usd'),
            ('USD 500000','USD','500000','amount_usd','amount_aed')]:
            with self.subTest(code=code):
                result=CurrencyNormalizer.normalize(raw)
                self.assertEqual(result['currency'],code);self.assertEqual(Decimal(str(result[key])),Decimal(amount))
                self.assertIsNone(result[unknown]);self.assertIsNone(result['confidence'])

    def test_currency_letters_do_not_multiply_the_numeric_quantity(self):
        for raw,expected in [('KWD 3.5','3.5'),('GBP 10','10'),('INR 1.25 Cr','12500000'),
            ('INR 1,25,000','125000'),('USD 9007199254740993','9007199254740993')]:
            with self.subTest(raw=raw):
                result=CurrencyNormalizer.normalize(raw)
                self.assertEqual(Decimal(str(result['amount'])),Decimal(expected))
                if result['currency'] not in {'AED','USD'}:
                    self.assertIsNone(result['amount_aed']);self.assertIsNone(result['amount_usd'])

    def test_invalid_negative_ranges_and_nonfinite_values_are_never_coerced_to_a_budget(self):
        for value in [True,float('nan'),float('inf'),'-500 USD','1-2 million USD',
            {'budget':500},['USD',500],'1,2,3 USD','x'*257]:
            with self.subTest(kind=type(value).__name__):
                result=CurrencyNormalizer.normalize(value)
                self.assertIsNone(result.get('amount'));self.assertIsNone(result['amount_aed']);self.assertIsNone(result['amount_usd'])

    def test_zero_and_missing_have_distinct_reported_amounts(self):
        zero=CurrencyNormalizer.normalize('USD 0');missing=CurrencyNormalizer.normalize(None)
        self.assertEqual(Decimal(str(zero['amount'])),Decimal(0));self.assertIsNone(missing.get('amount'))
        self.assertEqual(Decimal(str(zero['amount_usd'])),Decimal(0));self.assertIsNone(missing['amount_usd'])

    def test_conflicting_context_is_not_silently_overridden(self):
        result=CurrencyNormalizer.normalize('EUR 100',default_currency='USD')
        self.assertIsNone(result['currency']);self.assertIsNone(result['amount_usd']);self.assertIsNone(result['amount_aed'])

    def test_budget_realism_requires_market_evidence_instead_of_fixed_dubai_prices(self):
        result=BudgetClassifier.classify(1000000,'villa')
        self.assertIsNone(result['is_realistic']);self.assertIsNone(result['budget_confidence'])

    def test_reported_observations_are_json_safe_and_context_is_explicit(self):
        for value in [None, Decimal('NaN'), float('inf'), Decimal('1.000000000000001'), {'price': 1}]:
            with self.subTest(kind=type(value).__name__):
                json.dumps(CurrencyNormalizer.normalize(value), allow_nan=False)
        context=CurrencyNormalizer.normalize('125.50',default_currency='USD')
        self.assertEqual(context['amount_usd'],'125.50')
        self.assertEqual(context['currency_source'],'DECLARED_CONTEXT')
        self.assertIsNone(context['amount_aed'])
        self.assertIsNone(CurrencyNormalizer.normalize('XYZ 100')['currency'])


class LegacyPipelineAvailabilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_pipeline_performs_no_profile_provider_or_event_work(self):
        database=SimpleNamespace(execute=AsyncMock(side_effect=AssertionError('No legacy data access is authorized')))
        result=await LeadEnrichmentService(database).enrich_lead({'id':'not-a-real-lead','organization_id':'not-a-scope'})
        self.assertEqual(result['status'],'NOT_IMPLEMENTED')
        database.execute.assert_not_awaited()

    async def test_reenrichment_does_not_claim_a_job_was_queued(self):
        from app.modules.enrichment.workers.enrichment_tasks import process_re_enrichment
        result=process_re_enrichment.run('synthetic-unavailable')
        self.assertEqual(result['status'],'NOT_IMPLEMENTED')

    async def test_existing_enrichment_job_returns_unavailable_without_claiming_delivery(self):
        from app.modules.enrichment.workers.enrichment_tasks import process_enrichment_queue
        result=process_enrichment_queue.run({'id':'synthetic-unavailable'})
        self.assertEqual(result['status'],'NOT_IMPLEMENTED')
        self.assertFalse(result['provider_attempted'])
        self.assertFalse(result['records_changed'])
