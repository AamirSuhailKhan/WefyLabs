"""
FX Currency Conversion Engine
==============================
Provides currency normalization, rate verification, and multi-currency safety checks.
Base anchor currency: AED (United Arab Emirates Dirham).
"""

import logging
from typing import Any, Dict, Optional, Tuple
from app.modules.global_.currencies.fx_snapshot import FXSnapshot
from app.modules.global_.currencies.money import Money

logger = logging.getLogger(__name__)

# Deprecated compatibility export. Cross-currency observations require a dated
# supplied snapshot; no numeric market-rate default is available.
DEFAULT_FX_RATES_TO_AED: Dict[str, float] = {}

class FXConverter:
    """
    Multi-currency normalization service with strict audit provenance.
    """

    def __init__(self, rates_override: Optional[Dict[str, float]] = None, *, observed_at=None, source=None, valid_until=None):
        self.snapshot = FXSnapshot(rates_override, observed_at=observed_at, source=source, valid_until=valid_until)
        self.rates = self.snapshot.rates

    def convert_money(self, amount, from_currency, to_currency):
        return self.snapshot.convert(Money.of(amount, from_currency), to_currency)

    def convert_to_aed(self, amount: float, from_currency: str) -> Tuple[float, Dict[str, Any]]:
        """
        Converts any supported currency amount into AED.
        """
        value, metadata = self.convert_money(amount, from_currency, "AED")
        metadata["normalized_amount_aed"] = str(value.amount)
        return float(value.amount), metadata

    def convert(self, amount: float, from_currency: str, to_currency: str) -> Tuple[float, Dict[str, Any]]:
        """
        Converts between any two supported currencies via AED anchor.
        """
        value, metadata = self.convert_money(amount, from_currency, to_currency)
        return float(value.amount), metadata
