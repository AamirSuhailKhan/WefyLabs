"""Recorded FX lookup and conversion with explicit unavailable states.

No external feed is called. Persisted rate windows and provider labels do not
independently verify an account quote. Precision uses a pinned primary reference;
conversion additionally requires matching active currency configuration.
"""
from __future__ import annotations

import logging
from datetime import datetime, date, timezone, timedelta
from decimal import Decimal
from typing import Optional, Dict, Tuple

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, desc, func

from app.models.global_models import Currency, ExchangeRate, ExchangeRateSnapshot
from app.modules.global_.currencies.money import Money, MoneyConversionResult, FXUnavailableError
from app.core.domain.money_validation import currency_label, finite_decimal, calculation_context, quantized
from app.core.domain.currency_reference import minor_unit_exponent, precision_provenance

logger = logging.getLogger(__name__)

# Maximum age of a cached rate before it's considered stale
RATE_STALE_THRESHOLD_MINUTES = 60
UNSOURCED_QUOTE_PROVIDERS = frozenset({"seed_data"})

# Legacy compatibility container only. Tuples do not establish current evidence.
_rate_cache: Dict[Tuple[str, str], Tuple[Decimal, datetime, str]] = {}


class ExchangeRateResult:
    """Result of a rate lookup — always carries provenance."""
    def __init__(
        self,
        base_currency: str,
        quote_currency: str,
        rate: Decimal,
        rate_type: str,          # LIVE | CACHED | FALLBACK | HISTORICAL
        provider: str,
        valid_from: datetime,
        is_stale: bool = False,
        status: str = "OK",      # OK | RATE_STALE | FX_UNAVAILABLE
    ):
        self.base_currency = base_currency
        self.quote_currency = quote_currency
        self.rate = rate
        self.rate_type = rate_type
        self.provider = provider
        self.valid_from = valid_from
        self.is_stale = is_stale
        self.status = status

    @property
    def is_available(self) -> bool:
        return self.status != "FX_UNAVAILABLE"


class ExchangeRateService:
    """Resolve known-currency identity, current positive persisted rates or
    recorded reverse rates. Legacy cache tuples never authorize a lookup.
    Historical nearest-date reads are marked stale; conversion requires the
    exact requested date and a suitable precision reference version.
    """

    def __init__(self, db: AsyncSession):
        self._db = db

    @staticmethod
    def _unavailable(base, quote):
        return ExchangeRateResult(base_currency=base, quote_currency=quote, rate=Decimal("0"),
            rate_type="NONE", provider="none", valid_from=datetime.now(timezone.utc), status="FX_UNAVAILABLE")

    @staticmethod
    def _codes(base, quote):
        base, quote = currency_label(base), currency_label(quote)
        minor_unit_exponent(base)
        minor_unit_exponent(quote)
        return base, quote

    async def _conversion_precision(self, base, quote):
        rows = (await self._db.execute(select(Currency.code, Currency.decimal_digits, Currency.is_active).where(
            Currency.code.in_({base, quote})))).all()
        configured = {row.code: row for row in rows}
        for code in {base, quote}:
            row = configured.get(code)
            expected = minor_unit_exponent(code)
            if row is None or row.is_active is not True or type(row.decimal_digits) is not int or row.decimal_digits != expected:
                raise FXUnavailableError(base, quote, "Active currency precision configuration is unavailable or conflicting.")
        return minor_unit_exponent(quote)

    @staticmethod
    def _positive_rate(result, base, quote):
        try:
            rate = finite_decimal(result.rate)
            if (result.status != "OK" or result.is_stale or rate <= 0 or not result.provider
                or result.provider == "none" or result.provider in UNSOURCED_QUOTE_PROVIDERS):
                raise ValueError()
            return rate
        except (ValueError, TypeError):
            raise FXUnavailableError(base, quote, "A positive exact-date/current recorded rate is required.") from None

    async def get_rate(
        self,
        base_currency: str,
        quote_currency: str,
        allow_stale: bool = False,
    ) -> ExchangeRateResult:
        """
        Get current FX rate for base → quote.
        Never uses 1:1 silently. Returns status=FX_UNAVAILABLE if no rate found.
        """
        try:
            base, quote = self._codes(base_currency, quote_currency)
        except ValueError:
            return self._unavailable("UNKNOWN", "UNKNOWN")

        # Same currency — trivial case
        if base == quote:
            return ExchangeRateResult(
                base_currency=base, quote_currency=quote,
                rate=Decimal("1"), rate_type="TRIVIAL",
                provider="internal", valid_from=datetime.now(timezone.utc),
                status="OK"
            )

        # Cache tuples lack row identity/expiry/revocation evidence. Revalidate
        # actual persisted evidence on each request; never authorize from them.
        # 2. Query database for active rate
        db_result = await self._get_rate_from_db(base, quote)
        if db_result:
            return ExchangeRateResult(
                base_currency=base, quote_currency=quote,
                rate=db_result.rate, rate_type="RECORDED_CURRENT",
                provider=db_result.provider, valid_from=db_result.valid_from,
                status="OK"
            )

        # 3. Try reverse rate (quote/base) and invert
        reverse_result = await self._get_rate_from_db(quote, base)
        if reverse_result and reverse_result.rate > Decimal("0"):
            inverted_rate = (Decimal("1") / reverse_result.rate).quantize(Decimal("0.00000001"))
            return ExchangeRateResult(
                base_currency=base, quote_currency=quote,
                rate=inverted_rate, rate_type="RECORDED_INVERTED",
                provider=reverse_result.provider, valid_from=reverse_result.valid_from,
                status="OK"
            )

        # 4. FX_UNAVAILABLE — NEVER silent 1:1
        logger.error(f"[FX] No rate available for {base}/{quote}. Returning FX_UNAVAILABLE.")
        return ExchangeRateResult(
            base_currency=base, quote_currency=quote,
            rate=Decimal("0"), rate_type="NONE",
            provider="none", valid_from=datetime.now(timezone.utc),
            status="FX_UNAVAILABLE"
        )

    async def get_historical_rate(
        self,
        base_currency: str,
        quote_currency: str,
        snapshot_date: date,
    ) -> ExchangeRateResult:
        """
        Get FX rate for a specific historical date.
        Used for reconstructing historical financial reports.
        MUST use the rate from the date, NOT today's rate.
        """
        try:
            base, quote = self._codes(base_currency, quote_currency)
        except ValueError:
            return self._unavailable("UNKNOWN", "UNKNOWN")
        if type(snapshot_date) is not date or snapshot_date > datetime.now(timezone.utc).date():
            return self._unavailable(base, quote)

        if base == quote:
            return ExchangeRateResult(
                base_currency=base, quote_currency=quote,
                rate=Decimal("1"), rate_type="TRIVIAL",
                provider="internal", valid_from=datetime.now(timezone.utc),
                status="OK"
            )

        stmt = (
            select(ExchangeRateSnapshot)
            .where(and_(
                ExchangeRateSnapshot.base_currency == base,
                ExchangeRateSnapshot.quote_currency == quote,
                ExchangeRateSnapshot.snapshot_date == snapshot_date,
                ExchangeRateSnapshot.provider.not_in(UNSOURCED_QUOTE_PROVIDERS),
            ))
            .order_by(desc(ExchangeRateSnapshot.created_at))
            .limit(1)
            .execution_options(populate_existing=True)
        )
        result = await self._db.execute(stmt)
        snapshot = result.scalar_one_or_none()

        if snapshot:
            if not snapshot.rate.is_finite() or snapshot.rate <= 0 or not snapshot.provider:
                return self._unavailable(base, quote)
            valid_from = datetime.combine(snapshot.snapshot_date, datetime.min.time()).replace(tzinfo=timezone.utc)
            return ExchangeRateResult(
                base_currency=base, quote_currency=quote,
                rate=snapshot.rate, rate_type="HISTORICAL",
                provider=snapshot.provider, valid_from=valid_from,
                status="OK"
            )

        # Nearest available snapshot (within 7 days)
        nearest = await self._get_nearest_snapshot(base, quote, snapshot_date, window_days=7)
        if nearest:
            logger.warning(
                f"[FX] No exact snapshot for {base}/{quote} on {snapshot_date}. "
                f"Using nearest snapshot from {nearest.snapshot_date}."
            )
            valid_from = datetime.combine(nearest.snapshot_date, datetime.min.time()).replace(tzinfo=timezone.utc)
            return ExchangeRateResult(
                base_currency=base, quote_currency=quote,
                rate=nearest.rate, rate_type="HISTORICAL_NEAREST",
                provider=nearest.provider, valid_from=valid_from,
                is_stale=True, status="RATE_STALE"
            )

        logger.error(f"[FX] No historical snapshot for {base}/{quote} on or near {snapshot_date}.")
        return ExchangeRateResult(
            base_currency=base, quote_currency=quote,
            rate=Decimal("0"), rate_type="NONE",
            provider="none", valid_from=datetime.now(timezone.utc),
            status="FX_UNAVAILABLE"
        )

    async def convert(
        self,
        money: Money,
        to_currency: str,
        allow_stale: bool = False,
    ) -> MoneyConversionResult:
        """
        Convert a Money value to another currency.
        Raises FXUnavailableError if rate is not available and allow_stale=False.
        """
        rate_result = await self.get_rate(money.currency_code, to_currency, allow_stale=allow_stale)

        if rate_result.status == "FX_UNAVAILABLE":
            raise FXUnavailableError(
                money.currency_code, to_currency,
                "No rate found in database or cache."
            )

        base, quote = self._codes(money.currency_code, to_currency)
        rate = self._positive_rate(rate_result, base, quote)
        digits = await self._conversion_precision(base, quote)
        with calculation_context():
            converted_amount = quantized(money.amount * rate, digits)
        converted = Money(converted_amount, quote, digits)

        return MoneyConversionResult(
            original=money,
            converted=converted,
            rate=rate_result.rate,
            rate_type=rate_result.rate_type,
            provider=rate_result.provider,
            timestamp=rate_result.valid_from.isoformat(),
            is_fallback=rate_result.is_stale,
            status=rate_result.status,
            currency_precision=precision_provenance(quote),
        )

    async def convert_historical(
        self,
        money: Money,
        to_currency: str,
        historical_date: date,
    ) -> MoneyConversionResult:
        """Convert using historical FX rate for financial report reconstruction."""
        rate_result = await self.get_historical_rate(money.currency_code, to_currency, historical_date)

        if rate_result.status == "FX_UNAVAILABLE":
            raise FXUnavailableError(
                money.currency_code, to_currency,
                f"No historical snapshot for {historical_date}."
            )

        base, quote = self._codes(money.currency_code, to_currency)
        rate = self._positive_rate(rate_result, base, quote)
        digits = await self._conversion_precision(base, quote)
        evidence = precision_provenance(quote)
        if historical_date < date.fromisoformat(evidence["published"]):
            raise FXUnavailableError(base, quote, "Dated currency precision reference is unavailable for this historical date.")
        with calculation_context():
            converted_amount = quantized(money.amount * rate, digits)
        return MoneyConversionResult(
            original=money,
            converted=Money(converted_amount, quote, digits),
            rate=rate_result.rate,
            rate_type=rate_result.rate_type,
            provider=rate_result.provider,
            timestamp=rate_result.valid_from.isoformat(),
            is_fallback=rate_result.is_stale,
            status=rate_result.status,
            currency_precision=evidence,
        )

    async def upsert_rate(
        self,
        base_currency: str,
        quote_currency: str,
        rate: Decimal,
        provider: str,
        rate_type: str = "MARKET",
    ) -> ExchangeRate:
        """Persist a fresh rate to the database and update snapshot."""
        # Validate before touching any prior record. Numeric(20,8) must not
        # silently round a supplied quote or deactivate evidence on bad input.
        base_currency, quote_currency = self._codes(base_currency, quote_currency)
        try:
            rate = finite_decimal(rate)
            if rate <= 0 or rate >= Decimal("1e12") or quantized(rate, 8) != rate:
                raise ValueError()
        except (TypeError, ValueError):
            raise ValueError("A positive exact rate fitting the configured decimal storage is required.") from None
        if (base_currency == quote_currency or not isinstance(provider, str) or not provider.strip()
            or provider != provider.strip() or len(provider) > 50 or any(ord(char) < 32 or ord(char) == 127 for char in provider)
            or provider in UNSOURCED_QUOTE_PROVIDERS
            or not isinstance(rate_type, str) or rate_type not in {"MARKET", "MANUAL"}):
            raise ValueError("An explicit bounded global rate source is required; tenant and historical overrides are unavailable here.")
        now = datetime.now(timezone.utc)

        # Deactivate old active rates for this pair
        old_stmt = select(ExchangeRate).where(and_(
            ExchangeRate.base_currency == base_currency.upper(),
            ExchangeRate.quote_currency == quote_currency.upper(),
            ExchangeRate.is_active == True,
        ))
        old_result = await self._db.execute(old_stmt)
        for old_rate in old_result.scalars().all():
            old_rate.is_active = False
            old_rate.valid_until = now

        # Insert new active rate
        new_rate = ExchangeRate(
            base_currency=base_currency.upper(),
            quote_currency=quote_currency.upper(),
            rate=rate,
            rate_type=rate_type,
            provider=provider,
            valid_from=now,
            is_active=True,
        )
        self._db.add(new_rate)

        # Upsert today's snapshot
        today = now.date()
        snap_stmt = select(ExchangeRateSnapshot).where(and_(
            ExchangeRateSnapshot.base_currency == base_currency.upper(),
            ExchangeRateSnapshot.quote_currency == quote_currency.upper(),
            ExchangeRateSnapshot.snapshot_date == today,
            ExchangeRateSnapshot.provider == provider,
        ))
        snap_result = await self._db.execute(snap_stmt)
        existing_snap = snap_result.scalar_one_or_none()
        if existing_snap:
            existing_snap.rate = rate
        else:
            snap = ExchangeRateSnapshot(
                base_currency=base_currency.upper(),
                quote_currency=quote_currency.upper(),
                rate=rate,
                snapshot_date=today,
                provider=provider,
            )
            self._db.add(snap)

        await self._db.flush()
        # Invalidate cache
        _rate_cache.pop((base_currency.upper(), quote_currency.upper()), None)
        logger.info(f"[FX] Updated rate {base_currency}/{quote_currency} = {rate} (provider={provider})")
        return new_rate

    async def _get_rate_from_db(self, base: str, quote: str) -> Optional[ExchangeRate]:
        now = datetime.now(timezone.utc)
        stmt = (
            select(ExchangeRate)
            .where(and_(
                ExchangeRate.base_currency == base,
                ExchangeRate.quote_currency == quote,
                ExchangeRate.is_active == True,
                ExchangeRate.provider.not_in(UNSOURCED_QUOTE_PROVIDERS),
                ExchangeRate.valid_from <= now,
                ExchangeRate.valid_from >= now - timedelta(minutes=RATE_STALE_THRESHOLD_MINUTES),
                or_(ExchangeRate.valid_until.is_(None), ExchangeRate.valid_until > now),
                ExchangeRate.rate > 0,
            ))
            .order_by(desc(ExchangeRate.valid_from))
            .limit(1)
            .execution_options(populate_existing=True)
        )
        result = await self._db.execute(stmt)
        row = result.scalar_one_or_none()
        if row is not None:
            if not row.rate.is_finite() or not row.provider:
                return None
            if row.valid_from.tzinfo is None:
                row.valid_from = row.valid_from.replace(tzinfo=timezone.utc)
        return row

    async def _get_nearest_snapshot(
        self, base: str, quote: str, target_date: date, window_days: int = 7
    ) -> Optional[ExchangeRateSnapshot]:
        """Find nearest available snapshot within window_days."""
        from_date = target_date - timedelta(days=window_days)
        to_date = target_date + timedelta(days=window_days)
        stmt = (
            select(ExchangeRateSnapshot)
            .where(and_(
                ExchangeRateSnapshot.base_currency == base,
                ExchangeRateSnapshot.quote_currency == quote,
                ExchangeRateSnapshot.snapshot_date >= from_date,
                ExchangeRateSnapshot.snapshot_date <= to_date,
                ExchangeRateSnapshot.provider.not_in(UNSOURCED_QUOTE_PROVIDERS),
            ))
            .order_by(
                func.abs(
                    func.extract("epoch", ExchangeRateSnapshot.snapshot_date) -
                    func.extract("epoch", func.cast(target_date, ExchangeRateSnapshot.snapshot_date.type))
                )
            )
            .limit(1)
        )
        result = await self._db.execute(stmt)
        return result.scalar_one_or_none()
