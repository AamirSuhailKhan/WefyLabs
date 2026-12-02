"""Scoped diagnostics: database read probe with timeout, other systems unknown.

Database reachability does not establish write health, FX validity, consent,
calendar/schema correctness, provider delivery/payment acceptance or deployment
readiness. No external provider is contacted. Database errors are not disclosed.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

# Cooperative probe timeout; not a hard-parent bound, availability SLO or benchmark.
DATABASE_PROBE_TIMEOUT_SECONDS = 3.0


@dataclass
class ServiceHealthItem:
    service_name: str
    status: str
    latency_ms: Optional[int]
    message: str
    last_checked_utc: Optional[datetime]
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PlatformHealthReport:
    overall_status: str
    market_id: Optional[str]
    country_code: Optional[str]
    timestamp_utc: datetime
    services: List[ServiceHealthItem]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "overall_status": self.overall_status,
            "market_id": self.market_id,
            "country_code": self.country_code,
            "timestamp_utc": self.timestamp_utc.isoformat(),
            "probe_scope": "DATABASE_SELECT_1_ONLY",
            "provider_acceptance": "NOT_VERIFIED",
            "selection_context": "UNVERIFIED_LABELS",
            "services": [
                {"service_name": item.service_name, "status": item.status,
                 "latency_ms": item.latency_ms, "message": item.message,
                 "last_checked_utc": item.last_checked_utc.isoformat() if item.last_checked_utc else None,
                 "metadata": item.metadata}
                for item in self.services
            ],
        }


class MarketHealthService:
    """Report scoped probe observations; never infer full platform readiness."""

    def __init__(self, db: AsyncSession):
        self._db = db

    async def get_platform_health(self, market_id: Optional[str] = None,
            country_code: Optional[str] = None) -> Dict[str, Any]:
        started = time.perf_counter()
        try:
            result = await asyncio.wait_for(self._db.execute(text("SELECT 1")),
                timeout=DATABASE_PROBE_TIMEOUT_SECONDS)
            value = result.scalar_one()
            if type(value) is not int or value != 1:
                raise ValueError("Unexpected database probe response")
            database_status = "REACHABLE"
            message = "Database SELECT 1 responded; write and end-to-end health are unverified."
        except Exception:
            # Cancellation remains propagated. Never serialize connection details.
            database_status = "BLOCKED"
            message = "Database read probe unavailable."
        latency = int((time.perf_counter() - started) * 1000)
        backend = getattr(getattr(getattr(self._db, "bind", None), "dialect", None), "name", None)
        if not isinstance(backend, str):
            backend = None
        items = [ServiceHealthItem(service_name="Database", status=database_status,
            latency_ms=latency, message=message, last_checked_utc=datetime.now(timezone.utc),
            metadata={"backend": backend, "probe": "SELECT 1"})]
        for name in ["ExchangeRateService", "Timezone & HolidayEngine", "PolicyService & ConsentService",
                "PropertySchemaRegistry", "ProviderRegistry"]:
            items.append(ServiceHealthItem(service_name=name, status="UNKNOWN", latency_ms=None,
                message="No probe performed in this request.", last_checked_utc=None))
        return PlatformHealthReport(overall_status="BLOCKED" if database_status == "BLOCKED" else "UNKNOWN",
            market_id=market_id, country_code=country_code, timestamp_utc=datetime.now(timezone.utc),
            services=items).to_dict()
