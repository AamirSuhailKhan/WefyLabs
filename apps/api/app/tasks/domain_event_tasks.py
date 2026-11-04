"""Poll only committed, explicit domain-event outbox envelopes."""

from app.celery_app import celery_app


@celery_app.task(
    name="domain_events.dispatch_outbox",
    bind=True,
    max_retries=3,
    autoretry_for=(Exception,),
    retry_backoff=True,
    soft_time_limit=300,
    time_limit=330,
)
def dispatch_domain_event_outbox(self, organization_id=None, limit=25):
    from app.core.async_runner import run_async
    from app.database import AsyncSessionLocal
    from app.infrastructure.events.subscribers import register_default_subscribers
    from app.infrastructure.outbox.domain_events import dispatch_domain_events

    register_default_subscribers()

    async def dispatch():
        async with AsyncSessionLocal() as db:
            return await dispatch_domain_events(
                db,
                organization_id=organization_id,
                limit=limit,
            )

    return run_async(dispatch())
