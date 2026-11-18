"""Legacy task names remain safe while automatic enrichment is unavailable."""
from typing import Any, Dict
from app.celery_app import celery_app
from app.modules.enrichment.service import unavailable_enrichment


@celery_app.task(bind=True, max_retries=0)
def process_enrichment_queue(self, lead_dto: Dict[str, Any], trigger_source: str = "LeadNormalized"):
    return unavailable_enrichment()


@celery_app.task(bind=True, max_retries=0)
def process_re_enrichment(self, lead_id: str, trigger_source: str = "ReEnrichRequested"):
    return unavailable_enrichment()
