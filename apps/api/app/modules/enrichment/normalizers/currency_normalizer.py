"""Parse reported quantities without inventing a currency or an FX observation."""
import math
import re
from decimal import Decimal

from app.core.domain.currency_reference import minor_unit_exponent
from app.core.domain.money_validation import calculation_context, currency_label, finite_decimal

_NUMBER = r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3}|\d+)(?:\.\d+)?"
_SCALE = r"thousand|million|billion|crores|crore|lakhs|lakh|lac|cr|k|m|b|l"
_AMOUNT = re.compile(rf"^\s*(?P<before>[A-Za-z]{{3}})?\s*(?P<symbol>[$\u20ac\u00a3\u20b9])?\s*"
    rf"(?P<number>{_NUMBER})\s*(?P<scale>{_SCALE})?\s*(?P<after>[A-Za-z]{{3}})?\s*$", re.IGNORECASE)
_MULTIPLIERS = {"k":1000,"thousand":1000,"m":1000000,"million":1000000,
    "b":1000000000,"billion":1000000000,"l":100000,"lac":100000,"lakh":100000,"lakhs":100000,
    "cr":10000000,"crore":10000000,"crores":10000000}


def _parse(value):
    if isinstance(value, bool):
        raise ValueError("A boolean is not a reported quantity.")
    if isinstance(value, (int, float, Decimal)):
        return finite_decimal(value, allow_float=True), [], False
    if not isinstance(value, str) or len(value) > 256:
        raise ValueError("A bounded monetary expression is required.")
    match = _AMOUNT.fullmatch(value)
    if match is None:
        raise ValueError("The reported quantity is ambiguous or unsupported.")
    amount = finite_decimal(match["number"].replace(",", ""))
    with calculation_context():
        amount *= _MULTIPLIERS.get((match["scale"] or "").lower(), 1)
    codes = [item.upper() for item in [match["before"], match["after"]] if item]
    return finite_decimal(amount), codes, match["symbol"] is not None


class CurrencyNormalizer:
    @staticmethod
    def parse_amount(value):
        try:
            amount, _, _ = _parse(value)
            return amount if amount >= 0 else None
        except (ValueError, TypeError):
            return None

    @classmethod
    def normalize(cls, val_str_or_num, default_currency=None):
        value = val_str_or_num
        raw = value if value is None or isinstance(value, (str, int, bool)) else None
        if isinstance(value, str) and len(value) > 256:
            raw = None
        if isinstance(value, Decimal) or isinstance(value, float):
            raw = str(value) if isinstance(value, Decimal) or not math.isfinite(value) else value
        result = dict(raw=raw, amount=None, currency=None, amount_aed=None, amount_usd=None,
            confidence=None, confidence_status="NOT_CALIBRATED", parse_status="MISSING" if value is None else "INVALID_INPUT",
            fx_status="UNAVAILABLE", currency_source="MISSING")
        if value is None:
            return result
        try:
            amount, codes, has_symbol = _parse(value)
            if amount < 0:
                return result
            result.update(amount=format(amount, "f"), parse_status="REPORTED_UNVERIFIED")
            context = None
            if default_currency is not None:
                context = currency_label(default_currency)
                minor_unit_exponent(context)
            if has_symbol:
                result.update(currency_source="SYMBOL_REQUIRES_REVIEW")
                return result
            observed = set(codes)
            if len(observed) > 1 or observed and context and context not in observed:
                result.update(currency_source="CONFLICTING_DECLARATIONS")
                return result
            code = next(iter(observed)) if observed else context
            if code is None:
                return result
            code = currency_label(code)
            minor_unit_exponent(code)
            result.update(currency=code, currency_source="EXPLICIT_CODE" if observed else "DECLARED_CONTEXT")
            if code == "AED":
                result.update(amount_aed=result["amount"], fx_status="IDENTITY_ONLY")
            elif code == "USD":
                result.update(amount_usd=result["amount"], fx_status="IDENTITY_ONLY")
            return result
        except (ValueError, TypeError):
            return result
