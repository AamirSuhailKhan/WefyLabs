"""Exact bounded recorded unit amounts; no guessed currency or verified quote."""
from decimal import Decimal

from fastapi import HTTPException

from app.core.domain.currency_reference import minor_unit_exponent
from app.core.domain.money_validation import currency_label,finite_decimal,quantized

AMOUNT_FIELDS=('base_price','price_per_sqft','floor_rise_amount','amenity_charges','parking_charges','total_price')
LIMIT=Decimal('10000000000000000')  # Existing Numeric(20,4), not an offer or tariff.


def recorded_decimal(value):
    amount=finite_decimal(value)
    if amount<0 or amount>=LIMIT or quantized(amount,4)!=amount:
        raise ValueError('Amount exceeds the recorded nonnegative decimal contract')
    return amount


def creation_amounts(data):
    values=dict(data)
    try:
        code=currency_label(values.get('currency'))
        digits=minor_unit_exponent(code)
    except (TypeError,ValueError):
        raise HTTPException(422,'An explicit supported currency with known precision is required') from None
    values['currency']=code
    for name in AMOUNT_FIELDS:
        value=values.get(name)
        if value is None:
            values[name]=None
            continue
        try:
            amount=recorded_decimal(value)
            if name=='total_price' and quantized(amount,digits)!=amount:
                raise ValueError()
            values[name]=amount
        except (TypeError,ValueError):
            raise HTTPException(422,f'{name.replace("_"," ").capitalize()} requires an exact nonnegative decimal within its recorded currency/storage precision') from None
    return values


def unit_amounts(unit,*,postgresql):
    result={name:None for name in AMOUNT_FIELDS}
    result.update(currency=None,currency_basis='STORED_LABEL_UNVERIFIED',
        price_evidence_status='UNAVAILABLE',price_evidence_reason='PRICE_NOT_RECORDED',
        amount_schema_version='recorded-unit-amounts/v1',confidence=None,fx_applied=False)
    if not postgresql:
        result['price_evidence_reason']='POSTGRESQL_REQUIRED'
        return result
    try:
        code=currency_label(unit.currency)
        digits=minor_unit_exponent(code)
    except (TypeError,ValueError):
        result['price_evidence_reason']='CURRENCY_PRECISION_UNAVAILABLE'
        return result
    result['currency']=code
    for name in AMOUNT_FIELDS:
        value=getattr(unit,name,None)
        if value is None:
            continue
        try:
            amount=recorded_decimal(value)
            if name=='total_price' and quantized(amount,digits)!=amount:
                raise ValueError()
            result[name]=format(quantized(amount,4),'f')
        except (TypeError,ValueError):
            if name=='total_price':
                result['price_evidence_reason']='INVALID_RECORDED_AMOUNT'
    if result['total_price'] is not None:
        result.update(price_evidence_status='RECORDED_UNVERIFIED',price_evidence_reason=None)
    return result
