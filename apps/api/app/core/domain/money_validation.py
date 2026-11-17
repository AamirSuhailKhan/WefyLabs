"""Local numeric bounds shared by the two existing money value objects.

These are computation controls, not verified currency metadata or vendor prices.
"""
import re
from contextlib import contextmanager
from decimal import Context, Decimal, DecimalException, ROUND_HALF_UP, localcontext


def currency_label(value):
    if not isinstance(value, str) or re.fullmatch(r"[A-Za-z]{3}", value) is None:
        raise ValueError("A three-letter ASCII currency label is required.")
    return value.upper()


def precision_digits(value):
    if type(value) is not int or not 0 <= value <= 12:
        raise ValueError("Money precision must be an integer from 0 to 12.")
    return value


def finite_decimal(value, *, allow_float=False):
    if isinstance(value, float) and not allow_float:
        raise TypeError("Floating-point numbers are strictly forbidden in financial arithmetic. Use Decimal, integer or string values.")
    allowed = (Decimal, int, str, float) if allow_float else (Decimal, int, str)
    if isinstance(value, bool) or not isinstance(value, allowed):
        raise TypeError("A finite explicit decimal amount is required.")
    if isinstance(value, str) and len(value) > 256:
        raise ValueError("Decimal input exceeds the computation bound.")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (DecimalException, ValueError):
        raise ValueError("A finite explicit decimal amount is required.") from None
    if not result.is_finite():
        raise ValueError("Non-finite monetary values are unavailable.")
    if len(result.as_tuple().digits) > 256 or (not result.is_zero() and abs(result.adjusted()) > 128):
        raise ValueError("Decimal input exceeds the computation bound.")
    return result


@contextmanager
def calculation_context():
    # Fixed precision/traps/rounding; caller ambient decimal settings cannot
    # silently alter the financial operation. Inputs are bounded above.
    with localcontext(Context(prec=512, rounding=ROUND_HALF_UP)):
        yield


def quantized(value, digits, rounding=ROUND_HALF_UP):
    precision_digits(digits)
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("A finite decimal result is required.")
    try:
        with calculation_context():
            return value.quantize(Decimal(1).scaleb(-digits), rounding=rounding)
    except DecimalException:
        raise ValueError("Decimal result exceeds the computation bound.") from None
