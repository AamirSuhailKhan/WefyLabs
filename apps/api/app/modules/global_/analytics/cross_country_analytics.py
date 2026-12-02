"""Unavailable cross-country financial reporting.

No hardcoded markets, caller-supplied totals, missing-FX zeroes or market-spot
labels establish workspace revenue. Legacy DTOs remain unserved for compatibility.
The service checks current bound report authority, then withholds the report
before analytics/FX reads or writes. FX arithmetic remains a separate contract.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.modules.global_.currencies.money import Money
from app.modules.revenue_intelligence.access import UnavailableWorkspaceReport


@dataclass
class MarketRevenueSummary:
    market_id: str
    market_name: str
    country_code: str
    native_currency: str
    native_revenue_amount: Decimal
    reported_revenue: Money
    fx_rate_applied: Decimal
    fx_status: str
    deal_count: int


@dataclass
class GlobalRevenueReport:
    organization_id: str
    reporting_currency: str
    generated_at_utc: datetime
    fx_method: str
    markets: List[MarketRevenueSummary]
    total_consolidated_revenue: Money
    unconverted_markets_count: int
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "organization_id": self.organization_id,
            "reporting_currency": self.reporting_currency,
            "generated_at_utc": self.generated_at_utc.isoformat(),
            "fx_method": self.fx_method,
            "markets": [
                {
                    "market_id": m.market_id,
                    "market_name": m.market_name,
                    "country_code": m.country_code,
                    "native_currency": m.native_currency,
                    "native_revenue": str(m.native_revenue_amount),
                    "reported_revenue": m.reported_revenue.to_dict(),
                    "fx_rate_applied": str(m.fx_rate_applied),
                    "fx_status": m.fx_status,
                    "deal_count": m.deal_count,
                }
                for m in self.markets
            ],
            "total_consolidated_revenue": self.total_consolidated_revenue.to_dict(),
            "unconverted_markets_count": self.unconverted_markets_count,
        }


class CrossCountryAnalyticsEngine(UnavailableWorkspaceReport):
    """Withhold unvalidated global finance after current server actor authority."""

    async def generate_global_revenue_report(
        self,
        organization_id: str,
        target_reporting_currency: str = "USD",
        market_revenues: Optional[List[Dict[str, Any]]] = None,
    ) -> GlobalRevenueReport:
        await self._unavailable(organization_id)
