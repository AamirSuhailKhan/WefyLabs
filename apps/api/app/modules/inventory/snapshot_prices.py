"""Exact recorded stock-price observations; never a verified quote or FX feed."""
from app.core.domain.currency_reference import minor_unit_exponent
from app.core.domain.money_validation import currency_label, finite_decimal, quantized

VERSION = 'recorded-unit-price-range/v1'
REASONS = {'NO_AVAILABLE_UNITS', 'PRICE_COVERAGE_INCOMPLETE', 'MIXED_CURRENCIES',
    'CURRENCY_PRECISION_UNAVAILABLE', 'INVALID_RECORDED_AMOUNT', 'AMOUNT_PRECISION_CONFLICT',
    'POSTGRESQL_REQUIRED', 'LEGACY_EVIDENCE_NOT_RECORDED', 'INVALID_SNAPSHOT_PRICE_EVIDENCE'}


def unavailable(reason, available=None, priced=None):
    return {'schema_version': VERSION, 'status': 'UNAVAILABLE', 'reason': reason,
        'min': None, 'max': None, 'currency': None, 'available_unit_count': available,
        'priced_unit_count': priced, 'max_fractional_digits': None,
        'amount_basis': 'STORED_UNIT_TOTAL_PRICE', 'currency_basis': 'STORED_LABEL_UNVERIFIED',
        'price_as_of': None, 'confidence': None, 'fx_applied': False}


def recorded_price_range(rows, available):
    groups = [row for row in rows if row.inventory_status == 'available']
    priced = sum(row.priced_count for row in groups)
    result = unavailable('NO_AVAILABLE_UNITS', available, priced)
    if available == 0:
        return result
    if available != priced:
        return unavailable('PRICE_COVERAGE_INCOMPLETE', available, priced)
    try:
        currencies = {currency_label(row.currency) for row in groups}
        if len(currencies) != 1:
            return unavailable('MIXED_CURRENCIES', available, priced)
        code = next(iter(currencies))
        digits = minor_unit_exponent(code)
    except (ValueError, TypeError):
        return unavailable('CURRENCY_PRECISION_UNAVAILABLE', available, priced)
    try:
        low = min(finite_decimal(row.min_price) for row in groups)
        high = max(finite_decimal(row.max_price) for row in groups)
        if low < 0 or high < low:
            raise ValueError()
        scale = max(row.max_scale for row in groups)
        if type(scale) is not int or scale < 0:
            raise ValueError()
        # MAX(min_scale(numeric)) checks every value, including an interior
        # fractional amount that would be missed by checking only MIN/MAX.
        if scale > digits or quantized(low, digits) != low or quantized(high, digits) != high:
            return unavailable('AMOUNT_PRECISION_CONFLICT', available, priced)
    except (ValueError, TypeError):
        return unavailable('INVALID_RECORDED_AMOUNT', available, priced)
    result.update(status='RECORDED_UNVERIFIED', reason=None, min=format(low, 'f'),
        max=format(high, 'f'), currency=code, max_fractional_digits=scale)
    return result


def present_price_range(raw, available):
    """Project retained JSON into the current contract without rewriting history."""
    if raw is None:
        return None
    if not isinstance(raw, dict) or raw.get('schema_version') != VERSION:
        return unavailable('LEGACY_EVIDENCE_NOT_RECORDED', available)
    priced = raw.get('priced_unit_count')
    if (type(available) is not int or available < 0 or type(raw.get('available_unit_count')) is not int
        or raw['available_unit_count'] != available):
        return unavailable('INVALID_SNAPSHOT_PRICE_EVIDENCE')
    if raw.get('status') == 'UNAVAILABLE':
        reason = raw.get('reason')
        return unavailable(reason if isinstance(reason, str) and reason in REASONS else 'INVALID_SNAPSHOT_PRICE_EVIDENCE',
            available, priced if type(priced) is int and 0 <= priced <= available else None)
    try:
        if (raw.get('status') != 'RECORDED_UNVERIFIED' or type(priced) is not int or priced != available
            or available == 0 or raw.get('fx_applied') is not False or raw.get('confidence') is not None
            or raw.get('amount_basis') != 'STORED_UNIT_TOTAL_PRICE'
            or raw.get('currency_basis') != 'STORED_LABEL_UNVERIFIED' or raw.get('price_as_of') is not None
            or not isinstance(raw.get('min'), str) or not isinstance(raw.get('max'), str)):
            raise ValueError()
        code = currency_label(raw['currency'])
        digits = minor_unit_exponent(code)
        low, high = finite_decimal(raw['min']), finite_decimal(raw['max'])
        scale = raw.get('max_fractional_digits')
        if (raw['currency'] != code or type(scale) is not int or not 0 <= scale <= digits
            or low < 0 or high < low or quantized(low, digits) != low or quantized(high, digits) != high):
            raise ValueError()
    except (ValueError, TypeError, KeyError):
        return unavailable('INVALID_SNAPSHOT_PRICE_EVIDENCE', available)
    result = unavailable('INVALID_SNAPSHOT_PRICE_EVIDENCE', available, priced)
    result.update(status='RECORDED_UNVERIFIED', reason=None, currency=code,
        min=format(low, 'f'), max=format(high, 'f'), max_fractional_digits=scale)
    return result
