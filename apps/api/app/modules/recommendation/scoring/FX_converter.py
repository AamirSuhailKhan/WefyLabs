"""
FX Currency Conversion Engine
==============================
Provides currency normalization, rate verification, and multi-currency safety checks.
Base anchor currency: AED (United Arab Emirates Dirham).
"""

import logging
from typing import Any, Dict, Optional, Tuple
from datetime import datetime, timezone
from app.modules.global_.currencies.fx_snapshot import FXSnapshot
from app.modules.global_.currencies.money import Money

logger = logging.getLogger(__name__)

# Production FX Rate Reference relative to 1 AED anchor
DEFAULT_FX_RATES_TO_AED: Dict[str, float] = {
    "AED": 1.0,
    "USD": 3.6725,     # 1 USD = 3.6725 AED
    "INR": 0.0442,     # 1 INR = 0.0442 AED (~22.6 INR per AED)
    "EUR": 3.9850,     # 1 EUR = 3.9850 AED
    "GBP": 4.6500,     # 1 GBP = 4.6500 AED
    "SAR": 0.9790,     # 1 SAR = 0.9790 AED
    "QAR": 1.0080,     # 1 QAR = 1.0080 AED
}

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
