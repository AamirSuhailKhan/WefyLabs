"""Explicit dated FX snapshots; no built-in market rate or unknown-currency parity."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.modules.global_.currencies.money import FXUnavailableError, Money

SUPPORTED_CODES = frozenset(['AED', 'USD', 'INR', 'EUR', 'GBP', 'SAR', 'QAR', 'OMR', 'KWD', 'BHD', 'CAD', 'AUD', 'NZD', 'SGD', 'MYR', 'IDR', 'THB', 'PHP', 'JPY', 'KRW', 'BRL', 'ZAR', 'PLN', 'CHF', 'SEK', 'NOK', 'CNY', 'HKD', 'MXN'])


class FXSnapshot:
    @classmethod
    async def from_database(cls, db, currencies):
        from app.modules.global_.currencies.exchange_rate_service import ExchangeRateService
        rates, observed, sources = {}, [], []
        for currency in sorted(set(currencies) - {'AED'}):
            if currency not in SUPPORTED_CODES:
                continue
            result = await ExchangeRateService(db).get_rate(currency, 'AED')
            if result.status == 'OK' and not result.is_stale:
                rates[currency] = result.rate
                observed.append(result.valid_from)
                sources.append(result.provider)
        return cls(rates, observed_at=min(observed) if observed else None,
                   source=';'.join(sorted(set(sources))) or None)

    def __init__(self, rates_to_aed=None, *, observed_at=None, source=None, valid_until=None):
        self.rates = {'AED': Decimal(1)}
        self.rates.update({key.upper(): Decimal(str(value)) for key,value in (rates_to_aed or {}).items()})
        self.observed_at = observed_at
        self.source = source
        self.valid_until = valid_until

    def convert(self, money: Money, target_currency: str):
        original, target = money.currency_code.upper().strip(), target_currency.upper().strip()
        if original not in SUPPORTED_CODES or target not in SUPPORTED_CODES or not money.amount.is_finite():
            raise FXUnavailableError(original,target,'Unsupported currency or non-finite amount')
        now = datetime.now(UTC)
        rate = Decimal(1)
        observed, expires, provider = now, None, 'IDENTITY_NO_FX'
        if original != target:
            observed, provider = self.observed_at, self.source
            if observed is None or observed.tzinfo is None or not provider:
                raise FXUnavailableError(original,target,'Dated rate provenance missing')
            expires = self.valid_until or observed+timedelta(hours=1)
            if expires.tzinfo is None or observed>now+timedelta(minutes=5) or not observed<=now<=expires:
                raise FXUnavailableError(original,target,'Rate snapshot stale, future or not effective')
            a,b = self.rates.get(original), self.rates.get(target)
            if a is None or b is None or not a.is_finite() or not b.is_finite() or a<=0 or b<=0:
                raise FXUnavailableError(original,target,'Valid source and target rates are required')
            rate = a/b
        converted = Money(money.amount*rate,target,money.decimal_digits)
        return converted, {'status':'IDENTITY' if original==target else 'DATED_RATE',
            'original_amount':str(money.amount),'original_currency':original,'target_currency':target,
            'converted_amount':str(converted.amount),'fx_rate':str(rate),'fx_source':provider,
            'fx_timestamp':observed.isoformat(),'valid_until':expires.isoformat() if expires else None,
            'rounding':'Unrounded Decimal for eligibility; display rounding only'}
