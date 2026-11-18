"""Money inputs must remain finite, explicit and bounded before arithmetic."""
import unittest
from decimal import Decimal,localcontext,ROUND_DOWN

from app.modules.billing.domain.money import Money as BillingMoney,MoneyCalculator
from app.modules.global_.currencies.money import Money as GlobalMoney


class MoneyValueTests(unittest.TestCase):
    def test_new_amounts_require_explicit_currency(self):
        for operation in [lambda:BillingMoney('1.00'),lambda:BillingMoney.from_minor_units(100)]:
            with self.assertRaises(ValueError):operation()

    def test_nonfinite_amounts_are_rejected_by_both_money_types(self):
        for value in ['NaN','sNaN','Infinity','-Infinity']:
            for money in [BillingMoney,GlobalMoney]:
                with self.subTest(value=value,money=money.__module__),self.assertRaises((TypeError,ValueError)):
                    money(Decimal(value),'USD')

    def test_boolean_minor_units_are_not_financial_quantities(self):
        for value in [True,False]:
            with self.subTest(value=value),self.assertRaises((TypeError,ValueError)):
                BillingMoney.from_minor_units(value,'USD')

    def test_unconfigured_currency_exponent_is_never_guessed_as_two(self):
        # KRW now has a primary-reference exponent in the next increment;
        # unknown labels remain unavailable rather than acquiring a default.
        for currency in ['XYZ','ZZZ']:
            with self.subTest(currency=currency),self.assertRaises(ValueError):
                BillingMoney.from_minor_units(12345,currency)
            money=BillingMoney('123.45',currency)
            for operation in [money.to_minor_units,money.round,lambda:str(money)]:
                with self.subTest(currency=currency,operation=operation),self.assertRaises(ValueError):operation()

    def test_precision_controls_reject_boolean_fractional_and_out_of_bound_values(self):
        for value in [True,-1,13,1.5,'2']:
            with self.subTest(value=value),self.assertRaises((TypeError,ValueError)):
                BillingMoney('1.25','USD',precision=value)
            with self.subTest(value=value),self.assertRaises((TypeError,ValueError)):
                GlobalMoney(Decimal('1.25'),'USD',decimal_digits=value)
        money=BillingMoney('1.25','USD')
        for value in [True,-1,13,1.5,'2']:
            with self.subTest(rounding=value),self.assertRaises((TypeError,ValueError)):
                money.round(decimals=value)

    def test_invalid_currency_labels_cannot_enter_either_money_type(self):
        for currency in ['12$','u$d','\u20ac\u20ac\u20ac',' US',None]:
            for money in [BillingMoney,GlobalMoney]:
                with self.subTest(currency=currency,money=money.__module__),self.assertRaises((TypeError,ValueError)):
                    money(Decimal('1'),currency)

    def test_nonfinite_arithmetic_operands_are_rejected_before_computation(self):
        bill=BillingMoney('0','USD');global_money=GlobalMoney(Decimal('0'),'USD')
        for value in [Decimal('NaN'),Decimal('Infinity'),Decimal('-Infinity')]:
            for operation in [lambda:bill*value,lambda:bill/value,lambda:bill+value,lambda:global_money.multiply(value)]:
                with self.subTest(value=value,operation=operation),self.assertRaises((TypeError,ValueError)):operation()

    def test_constructor_rounding_does_not_depend_on_ambient_decimal_rounding(self):
        with localcontext() as context:
            context.rounding=ROUND_DOWN
            money=BillingMoney('1.00005','USD')
        self.assertEqual(money.amount,Decimal('1.0001'))

    def test_billing_money_cannot_be_mutated_after_it_is_hashed(self):
        money=BillingMoney('10','USD');original_hash=hash(money)
        for name,value in [('_amount',Decimal('99')),('_currency','EUR'),('_precision',8)]:
            with self.subTest(name=name),self.assertRaises(AttributeError):setattr(money,name,value)
        with self.assertRaises(AttributeError):del money._amount
        self.assertEqual(hash(money),original_hash)

    def test_known_configured_minor_units_and_exact_arithmetic_remain_usable(self):
        self.assertEqual(BillingMoney.from_minor_units(12345,'USD').amount,Decimal('123.4500'))
        self.assertEqual(BillingMoney.from_minor_units(12345,'JPY').amount,Decimal('12345.0000'))
        self.assertEqual(BillingMoney.from_minor_units(12345,'KRW').amount,Decimal('12345.0000'))
        self.assertEqual((BillingMoney('1.10','USD')+BillingMoney('2.20','USD')).to_minor_units(),330)
        self.assertEqual(GlobalMoney.of('1.10','USD').add(GlobalMoney.of('2.20','USD')).amount,Decimal('3.30'))

    def test_copy_cannot_silently_ignore_explicit_currency_or_precision(self):
        original=BillingMoney('1.235','USD',precision=6)
        self.assertEqual(BillingMoney(original).precision,6)
        with self.assertRaises(ValueError):BillingMoney(original,currency='EUR')
        with self.assertRaises(ValueError):BillingMoney(original,precision=True)
        self.assertEqual(BillingMoney(original,precision=2).amount,Decimal('1.24'))
        self.assertEqual(original.amount,Decimal('1.235000'))

    def test_calculators_reject_boolean_quantities_and_durations(self):
        money=BillingMoney('10','USD')
        with self.assertRaises((TypeError,ValueError)):MoneyCalculator.calculate_line_total(money,True)
        for total,active in [(True,1),(100,True)]:
            with self.subTest(total=total,active=active),self.assertRaises((TypeError,ValueError)):
                MoneyCalculator.calculate_proration(money,total,active)

    def test_arithmetic_context_and_resource_bounds_are_explicit(self):
        with localcontext() as context:
            context.prec=3;context.rounding=ROUND_DOWN
            bill=BillingMoney('1234.56','USD')
            self.assertEqual((bill+BillingMoney('1.23','USD')).amount,Decimal('1235.7900'))
            self.assertEqual((BillingMoney('1','USD')/3).amount,Decimal('0.3333'))
            self.assertEqual(MoneyCalculator.calculate_proration(bill,3,1).amount,Decimal('411.5200'))
            self.assertEqual(GlobalMoney.of('1234.56','USD').multiply('0.10').amount,Decimal('123.45600000'))
        for value in ['1e129','1e-129','1'*257]:
            for money in [BillingMoney,GlobalMoney.of]:
                with self.subTest(value=value[:12]),self.assertRaises(ValueError):money(value,'USD')
