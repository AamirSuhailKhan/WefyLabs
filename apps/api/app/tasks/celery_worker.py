from app.celery_app import celery_app


celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300, # 5 min limit
    worker_prefetch_multiplier=4,
    broker_pool_limit=10
)

@celery_app.task(bind=True, max_retries=3, default_retry_delay=10)
def async_qualify_lead_task(self, lead_id: str, broker_id: str, raw_message: str):
    """
    Async Celery Worker Task for offloading background AI qualification from HTTP main thread.
    Uses persisted lead evidence; raw_message is retained only for legacy call compatibility.
    """
    from app.core.async_runner import run_async
    from app.database import AsyncSessionLocal
    from app.infrastructure.tenancy.scope import resolve_organization_id_for_broker
    from app.modules.prospect_intelligence.services.prospect_intelligence_service import ProspectIntelligenceService
    import uuid
    async def qualify():
        async with AsyncSessionLocal() as db:
            organization_id = await resolve_organization_id_for_broker(db, uuid.UUID(broker_id), allow_fallback=False)
            profile = await ProspectIntelligenceService(db).analyze_lead(str(organization_id), lead_id)
            await db.commit()
            return {"status": "analyzed", "lead_id": lead_id, "profile_id": str(profile.id), "model_provider": profile.model_provider, "model_name": profile.model_name}
    return run_async(qualify())
