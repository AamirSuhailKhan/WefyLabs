"""Exact whole-currency-unit budget input, without sign stripping."""
from decimal import Decimal, InvalidOperation, localcontext
import re

MAX_BUDGET_UNITS = 2**63 - 1
_NUMBER = r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})*,[0-9]{3})(?:\.[0-9]+)?"
_PATTERN = re.compile(
    rf"(?:(?:INR|AED|USD|EUR|GBP)\s*|[₹$€£]\s*)?\+?(?P<number>{_NUMBER})\s*(?P<suffix>k|thousand|m|million|l|lakh|lakhs|lac|lacs|cr|crore|crores|b|billion)?",
    re.IGNORECASE,
)
_MULTIPLIERS = {
    "": 1, "k": 1000, "thousand": 1000, "m": 1000000, "million": 1000000,
    "l": 100000, "lakh": 100000, "lakhs": 100000, "lac": 100000, "lacs": 100000,
    "cr": 10000000, "crore": 10000000, "crores": 10000000, "b": 1000000000, "billion": 1000000000,
}


def parse_budget(value):
    """Return an exact Decimal or None for omission; reject invalid supplied data.

    Currency remains a separate explicit domain input. Recognizing a prefix here
    does not convert money or establish the customer's reporting currency.
    Signed 64-bit whole units match the canonical lead budget storage.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Budget must be a monetary amount, not a boolean.")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if len(text) > 96:
            raise ValueError("Budget input is too long.")
        match = _PATTERN.fullmatch(text)
        if match is None:
            raise ValueError("Budget has an unsupported number format.")
        coefficient = Decimal(match['number'].replace(',', ''))
        # Decimal's ambient precision must never round away fractional units
        # before validation, including long fractional formatted input.
        with localcontext() as context:
            context.prec = max(28, len(coefficient.as_tuple().digits) + 12)
            amount = coefficient * _MULTIPLIERS[(match['suffix'] or '').lower()]
    elif isinstance(value, (int, float, Decimal)):
        try:
            amount = Decimal(str(value))
        except InvalidOperation as error:
            raise ValueError("Budget is not a valid monetary amount.") from error
    else:
        raise ValueError("Budget must be a number or supported formatted amount.")
    if not amount.is_finite() or amount < 0 or amount > MAX_BUDGET_UNITS:
        raise ValueError("Budget must be finite, non-negative and within the supported range.")
    if amount != amount.to_integral_value():
        raise ValueError("Budget must use whole currency units.")
    return amount


def resolve_budget_currency(values, currency=None):
    """Resolve explicit input evidence without treating '$' as a country code."""
    explicit = currency.strip().upper() if isinstance(currency, str) and currency.strip() else None
    if explicit and (len(explicit) != 3 or not explicit.isascii() or not explicit.isalpha()):
        raise ValueError("Currency must be a three-letter code.")
    codes = set()
    has_dollar = False
    symbols = {'₹': 'INR', '€': 'EUR', '£': 'GBP'}
    for value in values:
        parse_budget(value)
        if not isinstance(value, str) or not value.strip():
            continue
        text = value.strip()
        if text[0] == '$':
            has_dollar = True
        elif text[0] in symbols:
            codes.add(symbols[text[0]])
        else:
            match = re.match(r'^(INR|AED|USD|EUR|GBP)', text, re.IGNORECASE)
            if match:
                codes.add(match[1].upper())
    if len(codes) > 1 or (explicit and codes and explicit not in codes):
        raise ValueError("Budget currencies conflict; convert explicitly before submitting.")
    resolved = explicit or next(iter(codes), None)
    if has_dollar and resolved not in {'USD', 'CAD', 'AUD', 'NZD', 'SGD', 'HKD'}:
        raise ValueError("Dollar budgets require an explicit matching currency code.")
    return resolved
