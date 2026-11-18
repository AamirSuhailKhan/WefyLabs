"""Explicit unavailable boundary for the unfinished legacy enrichment pipeline.

The previous pipeline combined implicit currencies, unsourced facts, unbudgeted
providers and automatic score writes. V6 hides it until scoped admission,
provider budgets, grounded facts and review/audit contracts exist.
Existing stored profiles/history and standalone parsing helpers remain.
"""
from typing import Any, Dict


def unavailable_enrichment():
    return {"status":"NOT_IMPLEMENTED", "reason_code":"SCOPED_ENRICHMENT_CONTRACT_REQUIRED",
        "message":"Automatic enrichment is unavailable. Review confirmed contact details instead.",
        "provider_attempted":False, "records_changed":False}


class LeadEnrichmentService:
    def __init__(self, db, redis_client=None):
        self.db = db

    async def enrich_lead(self, lead_dto: Dict[str, Any], trigger_source: str = "LeadNormalized"):
        return unavailable_enrichment()
