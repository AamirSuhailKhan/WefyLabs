import logging
from typing import Dict, Any
from app.celery_app import celery_app

logger = logging.getLogger(__name__)

@celery_app.task(
    bind=True,
    max_retries=5,
    default_retry_delay=10,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=300
)
def process_lead_event(self, event_data: Dict[str, Any]):
    """Processes lead queue tasks: scoring, enrichment, and duplicate checking."""
    logger.info(f"[QUEUE: lead_queue] Processing event: {event_data.get('event_id')}")
    return process_ai_qualification.run(str(event_data.get("lead_id") or ""), event_data)

@celery_app.task(
    bind=True,
    max_retries=5,
    default_retry_delay=10,
    retry_backoff=True
)
def process_webhook_event(self, webhook_data: Dict[str, Any]):
    """Processes incoming webhooks asynchronously."""
    logger.info(f"[QUEUE: webhook_queue] Ingested webhook for provider: {webhook_data.get('provider')}")
    if webhook_data.get("provider") != "whatsapp_cloud":
        raise ValueError("This worker requires a signed whatsapp_cloud webhook")
    from app.core.async_runner import run_async
    from app.database import AsyncSessionLocal
    from app.modules.communication.canonical_service import canonical_communication_service
    raw = webhook_data.get("raw_body")
    if not isinstance(raw, str) or not webhook_data.get("headers"):
        raise ValueError("Original webhook body and signature headers are required")
    import json
    async def ingest():
        async with AsyncSessionLocal() as db:
            return await canonical_communication_service.ingest_inbound_webhook(
                db=db, provider_name="whatsapp_cloud", raw_body=raw.encode("utf-8"),
                headers=webhook_data["headers"], parsed_payload=json.loads(raw), enforce_signature=True)
    return run_async(ingest())

@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=15
)
def process_ai_qualification(self, lead_id: str, context: Dict[str, Any]):
    """Processes AI qualification and RAG vector embedding."""
    logger.info(f"[QUEUE: ai_queue] Running AI qualification for Lead ID: {lead_id}")
    from app.core.async_runner import run_async
    from app.database import AsyncSessionLocal
    from app.infrastructure.tenancy.scope import reject_unbounded_tenant
    from app.modules.prospect_intelligence.services.prospect_intelligence_service import ProspectIntelligenceService
    organization_id = reject_unbounded_tenant(context.get("organization_id"))
    async def analyze():
        async with AsyncSessionLocal() as db:
            profile = await ProspectIntelligenceService(db).analyze_lead(organization_id, lead_id)
            await db.commit()
            return {"status": "analyzed", "lead_id": lead_id, "organization_id": organization_id,
                    "profile_id": str(profile.id), "model_provider": profile.model_provider, "model_name": profile.model_name}
    return run_async(analyze())

@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=10,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=120,
)
def process_email_dispatch(self, email_data: Dict[str, Any]):
    """
    Asynchronously dispatches outbound transactional email via EmailSMTPProvider.
    Idempotent dispatch with retry handling.
    """
    import uuid
    from app.core.async_runner import run_async
    from app.database import AsyncSessionLocal
    from app.modules.communication.channel_manager.manager import get_channel_manager
    from app.modules.communication.provider_adapters.base_provider import OutboundMessageDTO

    recipient = email_data.get("recipient")
    subject = email_data.get("subject", "Notification from WefyLabs")
    content = email_data.get("content", "")
    html_content = email_data.get("html_content") or email_data.get("html")

    from app.modules.communication.system_email_policy import validate_system_email
    async def authorized_email():
        async with AsyncSessionLocal() as db:
            return await validate_system_email(db, email_data)
    if not run_async(authorized_email()):
        return {"status": "blocked", "error_code": "SYSTEM_EMAIL_REQUEST_NOT_AVAILABLE"}
    logger.info("[QUEUE: email_queue] Dispatching an authorized account-security email")

    channel_mgr = get_channel_manager()
    email_provider = channel_mgr.get_provider("email")

    outbound_dto = OutboundMessageDTO(
        message_id=email_data.get("message_id") or str(uuid.uuid4()),
        conversation_id=email_data.get("conversation_id") or "system",
        organization_id=email_data.get("organization_id") or "system",
        channel="email",
        provider_name=email_provider.provider_name,
        recipient_identifier=recipient,
        content=content or subject,
        message_type="text",
        content_structured={"subject": subject, "html": html_content} if html_content else {"subject": subject},
        idempotency_key=email_data.get("idempotency_key") or f"celery:email:{recipient}:{subject}",
    )

    from app.core.async_runner import run_async
    resp = run_async(email_provider.send(outbound_dto))

    if not resp.success:
        logger.warning(f"[QUEUE: email_queue] Email send failed: {resp.error_code} - {resp.error_message}")
        if resp.retryable:
            raise RuntimeError(f"Transient email failure: {resp.error_message}")
        return {"status": "failed", "error": resp.error_message, "error_code": resp.error_code}

    return {"status": resp.delivery_status.value.lower(), "provider_message_id": resp.provider_message_id}

@celery_app.task(bind=True, max_retries=3)
def process_whatsapp_dispatch(self, message_data: Dict[str, Any]):
    logger.info(f"[QUEUE: whatsapp_queue] Sending WhatsApp message to: {message_data.get('phone')}")
    from app.core.async_runner import run_async
    from app.database import AsyncSessionLocal
    from app.infrastructure.tenancy.scope import reject_unbounded_tenant
    from app.models.communication_models import OmnichannelConversation
    from app.modules.communication.delivery_engine.engine import DeliveryEngine
    from app.modules.communication.channel_manager.manager import get_channel_manager
    from sqlalchemy import select
    organization_id = reject_unbounded_tenant(message_data.get("organization_id"))
    async def enqueue():
        from app.modules.communication.channels.gate import ensure_channel_sendable
        from app.modules.communication.channels.enums import Channel
        await ensure_channel_sendable(Channel.WHATSAPP)
        async with AsyncSessionLocal() as db:
            conversation = await db.scalar(select(OmnichannelConversation).where(
                OmnichannelConversation.id == message_data.get("conversation_id"),
                OmnichannelConversation.organization_id == organization_id))
            if not conversation:
                raise ValueError("Conversation not found in the selected organization")
            content = message_data.get("content")
            recipient = message_data.get("phone")
            if not isinstance(content, str) or not content.strip() or not recipient:
                raise ValueError("Message content and recipient are required")
            message = await DeliveryEngine(get_channel_manager()).enqueue(
                conversation=conversation, content=content, channel="whatsapp",
                recipient_identifier=recipient, db=db,
                idempotency_key=message_data.get("idempotency_key") or (f"task:{self.request.id}" if self.request.id else None))
            await db.commit()
            return {"status": "queued", "message_id": str(message.id)}
    return run_async(enqueue())

async def _record_analytics_event(db, event_payload: Dict[str, Any], *, producer="analytics_worker"):
    from datetime import datetime, timezone
    from sqlalchemy import select
    from sqlalchemy.exc import IntegrityError
    from app.models.infrastructure_models import EventHistory
    event_id = str(event_payload.get("event_id") or "")
    event_type = str(event_payload.get("event_type") or "")
    org = str(event_payload.get("organization_id") or "")
    if not event_id or len(event_id) > 64 or not event_type or len(event_type) > 100 or not org or len(org) > 36:
        raise ValueError("Event identity, type and organization are required")
    existing = await db.scalar(select(EventHistory).where(EventHistory.event_id == event_id))
    if existing:
        if existing.organization_id != org or existing.event_type != event_type:
            raise ValueError("Event identity conflicts with another organization or event type")
        return {"status": "persisted", "event_id": event_id, "duplicate": True}
    record = EventHistory(event_id=event_id, event_type=event_type,
        organization_id=org, correlation_id=event_payload.get("correlation_id"),
        actor_id=event_payload.get("actor_id"), actor_type=event_payload.get("actor_type", "system"),
        event_version=event_payload.get("version", "1.0"), producer=producer,
        payload=event_payload.get("payload") or {}, processing_status="processed",
        published_at=datetime.fromisoformat(event_payload["timestamp"]) if event_payload.get("timestamp") else datetime.now(timezone.utc),
        processed_at=datetime.now(timezone.utc))
    try:
        async with db.begin_nested():
            db.add(record)
            await db.flush()
    except IntegrityError:
        existing = await db.scalar(select(EventHistory).where(EventHistory.event_id == event_id))
        if not existing or existing.organization_id != org or existing.event_type != event_type:
            raise
    return {"status": "persisted", "event_id": event_id, "duplicate": False}


@celery_app.task(bind=True, max_retries=3, autoretry_for=(Exception,), retry_backoff=True)
def process_analytics_event(self, event_payload: Dict[str, Any]):
    """Persist replayable event evidence; acknowledge only after commit."""
    from app.core.async_runner import run_async
    from app.database import AsyncSessionLocal
    async def persist():
        async with AsyncSessionLocal() as db:
            result = await _record_analytics_event(db, event_payload)
            await db.commit()
            return result
    return run_async(persist())

@celery_app.task(bind=True, max_retries=3, default_retry_delay=5)
def revoke_google_oauth_token_task(self, token: str):
    """
    Asynchronously revokes Google OAuth token via Google's token revocation endpoint.
    Safe error handling: never exposes tokens in logs, never blocks indefinitely.
    """
    from app.modules.auth.oauth_revocation import perform_google_token_revocation
    try:
        success, status_code, err = perform_google_token_revocation(token)
        return {"revoked": success, "status_code": status_code, "error": err}
    except Exception as exc:
        logger.warning(f"[Celery: Google OAuth Revocation] Revocation attempt encountered error: {exc}")
        return {"revoked": False, "error": str(exc)}

