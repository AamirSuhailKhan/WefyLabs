"""
WefyLabs Canonical Money & Financial Arithmetic Value Object
=============================================================
Enforces absolute financial invariants:
1. NEVER use float or binary floating-point arithmetic.
2. All monetary values are backed by exact Python `Decimal` or integer minor units.
3. Currency match is strictly checked before any addition/subtraction.
4. Rounding policy is deterministic (defaults to ROUND_HALF_UP).
5. Immutable value object semantics.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP, ROUND_HALF_EVEN, ROUND_FLOOR, ROUND_CEILING
from enum import Enum
from typing import Union, Optional, Tuple
from app.core.domain.money_validation import currency_label, precision_digits, finite_decimal, calculation_context, quantized


class RoundingPolicy(str, Enum):
    HALF_UP = "HALF_UP"
    HALF_EVEN = "HALF_EVEN"
    FLOOR = "FLOOR"
    CEIL = "CEIL"


_ROUNDING_MAP = {
    RoundingPolicy.HALF_UP: ROUND_HALF_UP,
    RoundingPolicy.HALF_EVEN: ROUND_HALF_EVEN,
    RoundingPolicy.FLOOR: ROUND_FLOOR,
    RoundingPolicy.CEIL: ROUND_CEILING,
}

# Existing configured minor-unit exponents. Missing entries are unavailable;
# this subset is not an exhaustive or newly verified ISO 4217 registry.
CURRENCY_EXPONENTS: dict[str, int] = {
    "USD": 2,
    "INR": 2,
    "AED": 2,
    "EUR": 2,
    "GBP": 2,
    "JPY": 0,
    "BHD": 3,
    "KWD": 3,
    "OMR": 3,
}


def _exponent(currency):
    code = currency_label(currency)
    if code not in CURRENCY_EXPONENTS:
        raise ValueError("Minor-unit exponent is not configured for this currency.")
    return precision_digits(CURRENCY_EXPONENTS[code])


class CurrencyMismatchError(ValueError):
    """Raised when attempting arithmetic across distinct currencies."""
    pass


class NegativeAmountError(ValueError):
    """Raised when an operation results in an illegal negative amount where prohibited."""
    pass


class _Unset:
    pass


_UNSET = _Unset()


class Money:
    """
    Immutable value object representing an exact monetary amount in a specific currency.
    """
    __slots__ = ("_amount", "_currency", "_precision")

    def __setattr__(self, name, value):
        if hasattr(self, name):
            raise AttributeError("Money values are immutable.")
        object.__setattr__(self, name, value)

    def __delattr__(self, name):
        raise AttributeError("Money values are immutable.")

    def __init__(
        self,
        amount: Union[Decimal, int, str, "Money"],
        currency: Union[str, _Unset] = _UNSET,
        precision: Union[int, _Unset] = _UNSET
    ) -> None:
        if isinstance(amount, Money):
            if currency is not _UNSET and currency_label(currency) != amount.currency:
                raise CurrencyMismatchError("Copying Money cannot convert its currency.")
            currency = amount.currency
            precision = amount.precision if precision is _UNSET else precision
            amount = amount.amount

        self._currency = currency_label(currency)
        self._precision = precision_digits(4 if precision is _UNSET else precision)
        self._amount = quantized(finite_decimal(amount), self._precision)

    @property
    def amount(self) -> Decimal:
        return self._amount

    @property
    def currency(self) -> str:
        return self._currency

    @property
    def precision(self) -> int:
        return self._precision

    @classmethod
    def from_minor_units(cls, minor_units: int, currency: Union[str, _Unset] = _UNSET) -> "Money":
        """
        Creates a Money instance from integer minor units (e.g. 299900 paise -> 2999.00 INR).
        """
        if type(minor_units) is not int:
            raise TypeError("Minor units must be an integer.")
        exp = _exponent(currency)
        value = finite_decimal(minor_units)
        with calculation_context():
            dec_amount = value / (Decimal(10) ** exp)
        return cls(dec_amount, currency=currency)

    def to_minor_units(self) -> int:
        """
        Converts the monetary amount to integer minor units (e.g. 2999.00 INR -> 299900 paise).
        Uses ROUND_HALF_UP rounding.
        """
        exp = _exponent(self._currency)
        with calculation_context():
            minor = quantized(self._amount * (Decimal(10) ** exp), 0)
        return int(minor)

    def round(
        self,
        decimals: Optional[int] = None,
        policy: RoundingPolicy = RoundingPolicy.HALF_UP
    ) -> "Money":
        """
        Returns a new Money instance rounded to specified decimals using the given policy.
        """
        if decimals is None:
            decimals = _exponent(self._currency)
        precision_digits(decimals)
        policy = RoundingPolicy(policy)
        rounded = quantized(self._amount, decimals, _ROUNDING_MAP[policy])
        return Money(rounded, currency=self._currency, precision=self._precision)

    def is_zero(self) -> bool:
        return self._amount == Decimal("0")

    def is_positive(self) -> bool:
        return self._amount > Decimal("0")

    def is_negative(self) -> bool:
        return self._amount < Decimal("0")

    def _result(self, value):
        return Money(quantized(value, self._precision), currency=self._currency, precision=self._precision)

    # ─── Arithmetic Operators ──────────────────────────────────────────────────

    def __add__(self, other: Union["Money", int, Decimal]) -> "Money":
        if isinstance(other, Money):
            if self._currency != other._currency:
                raise CurrencyMismatchError(
                    f"Cannot add {self._currency} and {other._currency}"
                )
            with calculation_context():
                return self._result(self._amount + other._amount)
        if isinstance(other, (int, Decimal)):
            operand = finite_decimal(other)
            with calculation_context():
                return self._result(self._amount + operand)
        return NotImplemented

    def __sub__(self, other: Union["Money", int, Decimal]) -> "Money":
        if isinstance(other, Money):
            if self._currency != other._currency:
                raise CurrencyMismatchError(
                    f"Cannot subtract {other._currency} from {self._currency}"
                )
            with calculation_context():
                return self._result(self._amount - other._amount)
        if isinstance(other, (int, Decimal)):
            operand = finite_decimal(other)
            with calculation_context():
                return self._result(self._amount - operand)
        return NotImplemented

    def __mul__(self, factor: Union[int, Decimal, str]) -> "Money":
        dec_factor = finite_decimal(factor)
        with calculation_context():
            return self._result(self._amount * dec_factor)

    def __rmul__(self, factor: Union[int, Decimal, str]) -> "Money":
        return self.__mul__(factor)

    def __truediv__(self, divisor: Union[int, Decimal, str]) -> "Money":
        dec_divisor = finite_decimal(divisor)
        if dec_divisor == Decimal("0"):
            raise ZeroDivisionError("Cannot divide Money by zero.")
        with calculation_context():
            return self._result(self._amount / dec_divisor)

    def __neg__(self) -> "Money":
        return Money(self._amount.copy_negate(), currency=self._currency, precision=self._precision)

    def __abs__(self) -> "Money":
        return Money(self._amount.copy_abs(), currency=self._currency, precision=self._precision)

    # ─── Comparisons ──────────────────────────────────────────────────────────

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Money):
            return self._currency == other._currency and self._amount == other._amount
        if other == 0 and self.is_zero():
            return True
        return False

    def __lt__(self, other: "Money") -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        if self._currency != other._currency:
            raise CurrencyMismatchError(f"Cannot compare {self._currency} and {other._currency}")
        return self._amount < other._amount

    def __le__(self, other: "Money") -> bool:
        return self < other or self == other

    def __gt__(self, other: "Money") -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        if self._currency != other._currency:
            raise CurrencyMismatchError(f"Cannot compare {self._currency} and {other._currency}")
        return self._amount > other._amount

    def __ge__(self, other: "Money") -> bool:
        return self > other or self == other

    def __hash__(self) -> int:
        return hash((self._amount, self._currency))

    def __repr__(self) -> str:
        return f"Money({self._amount}, '{self._currency}')"

    def __str__(self) -> str:
        exp = _exponent(self._currency)
        return f"{self._currency} {quantized(self._amount, exp):,}"


class MoneyCalculator:
    """
    Stateless financial calculation utilities for invoices, prorations, discounts, and taxes.
    """

    @staticmethod
    def calculate_line_total(
        unit_price: Money,
        quantity: Union[int, Decimal],
        discount: Optional[Money] = None,
        tax_rate_pct: Decimal = Decimal("0.0")
    ) -> Tuple[Money, Money, Money, Money]:
        """
        Returns: (subtotal, discount_amount, tax_amount, total)
        """
        qty = finite_decimal(quantity)
        tax_rate_pct = finite_decimal(tax_rate_pct)

        subtotal = (unit_price * qty).round()
        disc = discount.round() if discount else Money(Decimal("0.0"), currency=unit_price.currency)
        if disc > subtotal:
            disc = subtotal

        taxable_base = subtotal - disc
        with calculation_context():
            tax_factor = tax_rate_pct / Decimal("100.0")
        tax_amount = (taxable_base * tax_factor).round()
        total = taxable_base + tax_amount

        return subtotal, disc, tax_amount, total

    @staticmethod
    def calculate_proration(
        full_period_amount: Money,
        total_seconds_in_period: int,
        active_seconds: int
    ) -> Money:
        """
        Calculates exact proration for a subscription change.
        Formula: (full_period_amount * active_seconds) / total_seconds_in_period
        """
        if type(total_seconds_in_period) is not int or type(active_seconds) is not int:
            raise ValueError("Proration durations must be integer seconds.")
        if total_seconds_in_period <= 0:
            raise ValueError("total_seconds_in_period must be positive.")
        if active_seconds < 0:
            active_seconds = 0
        if active_seconds > total_seconds_in_period:
            active_seconds = total_seconds_in_period

        with calculation_context():
            prorated = full_period_amount.amount * finite_decimal(active_seconds) / finite_decimal(total_seconds_in_period)
        return full_period_amount._result(prorated).round()
