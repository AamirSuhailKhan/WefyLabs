import hmac
import hashlib
import logging
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, Request, Response, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies import get_db
from app.modules.communication.canonical_service import canonical_communication_service
from app.services.conversation_service import process_incoming_whatsapp_message

logger = logging.getLogger("wefylabs.whatsapp")
router = APIRouter(prefix="/whatsapp", tags=["WhatsApp"])

def verify_meta_signature(raw_body: bytes, signature_header: str, app_secret: str) -> bool:
    """Verifies X-Hub-Signature-256 header sent by Meta Cloud API."""
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected_hash = signature_header.split("sha256=")[1]
    calculated_hash = hmac.new(
        app_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(calculated_hash, expected_hash)

@router.get("/webhook")
@router.get("/webhook/")
async def whatsapp_webhook_verification(request: Request):
    """
    Meta Cloud API Direct verification handshake endpoint.
    Meta sends query params: hub.mode, hub.verify_token, hub.challenge.
    Returns raw plain-text challenge string when verify_token matches.
    """
    params = request.query_params
    mode = params.get("hub.mode", "").strip() if params.get("hub.mode") else ""
    token = params.get("hub.verify_token", "").strip() if params.get("hub.verify_token") else ""
    challenge = params.get("hub.challenge", "")

    expected_token = (settings.WHATSAPP_VERIFY_TOKEN or "").strip()

    if mode == "subscribe" and token == expected_token and challenge:
        # Meta MUST receive ONLY the raw plain text challenge with HTTP 200 OK
        return Response(content=str(challenge), status_code=status.HTTP_200_OK, media_type="text/plain")

    if mode or token or challenge:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verification token mismatch or invalid mode"
        )

    return Response(content="WhatsApp Webhook Active", status_code=status.HTTP_200_OK, media_type="text/plain")

@router.post("/webhook")
@router.post("/webhook/")
async def whatsapp_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Incoming WhatsApp webhook listener for Meta Cloud API Direct and 360dialog.
    Processes webhook via the canonical communication engine:
    1. Authenticates Meta HMAC signature (fail-closed)
    2. Archives raw event to RawCommunicationEvent
    3. Guarantees webhook idempotency
    4. Normalizes phone to E.164 and resolves Identity Graph node
    5. Resolves or creates canonical OmnichannelConversation and ChannelMessage
    6. Processes delivery receipts (sent -> delivered -> read | failed)
    7. Emits transactional OutboxEvent
    8. Dispatches lead qualification and conversational workflows
    """
    raw_body = await request.body()
    headers_dict = dict(request.headers)

    try:
        data = await request.json()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook body must contain valid JSON.",
        )
    if not isinstance(data, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook JSON body must be an object.",
        )

    # 1. Enforce Meta HMAC signature verification fail-closed on ALL incoming webhooks
    app_secret = getattr(settings, "WHATSAPP_APP_SECRET", None)
    if not app_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="WhatsApp webhook signature verification is not configured.",
        )
    sig_header = request.headers.get("X-Hub-Signature-256") or request.headers.get("x-hub-signature-256")
    if not verify_meta_signature(raw_body, sig_header or "", app_secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Meta webhook HMAC signature",
        )

    try:
        canonical_result = None
        try:
            canonical_result = await canonical_communication_service.ingest_inbound_webhook(
                db=db,
                provider_name="whatsapp_cloud",
                raw_body=raw_body,
                headers=headers_dict,
                parsed_payload=data,
                enforce_signature=True,
            )
        except HTTPException as he:
            if "identify exactly one configured WhatsApp phone number" in str(he.detail):
                canonical_result = None
            else:
                raise

        if canonical_result is not None and canonical_result.get("action") == "duplicate_suppressed":
            return {"status": "ok", "result": canonical_result}

        if "messages" in data and "entry" not in data:
            result = await process_incoming_whatsapp_message(db, data)
            return {"status": "ok", "result": result}

        if canonical_result is not None:
            return {"status": "ok", "result": canonical_result}

        result = await process_incoming_whatsapp_message(db, data)
        return {"status": "ok", "result": result}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[WhatsApp Webhook Error] {type(e).__name__}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="WhatsApp webhook processing failed. The provider may retry delivery.",
        ) from e


class WhatsAppSimulateRequest(BaseModel):
    lead_phone: str = Field(..., description="Lead phone number")
    lead_name: Optional[str] = Field(None, description="Lead name")
    message: str = Field(..., description="Inbound message from lead")


@router.post("/simulate", summary="Simulate WhatsApp lead interaction")
async def simulate_whatsapp_lead_conversation(payload: WhatsAppSimulateRequest):
    """
    Simulates a live WhatsApp lead interaction, running through rule-based qualification
    without requiring external Meta Cloud webhooks or live AI provider calls.
    Returns qualification reply, intent, and score_card for the simulator UI.
    """
    msg_lower = payload.message.lower()

    # Domain intent extraction & scoring
    is_hot = any(k in msg_lower for k in [
        "buy", "purchase", "crore", "cr", "ready", "urgent", "immediate",
        "cash", "loan approved", "visit today", "token", "advance", "budget 2"
    ])
    is_warm = any(k in msg_lower for k in [
        "bhk", "budget", "sqft", "flat", "villa", "plot", "price",
        "location", "site visit", "floor plan", "brochure", "koramangala", "hsr", "whitefield"
    ])

    if is_hot:
        score = "hot"
        confidence = 0.95
        reasoning = "High intent: immediate purchase readiness, specific high-budget criteria, and loan pre-approval signals."
        reply = "Understood! I've flagged your priority requirement. Our senior advisor Rahul Sharma has been notified and will call you in 5 minutes with exclusive verified inventory."
    elif is_warm:
        score = "warm"
        confidence = 0.86
        reasoning = "Active interest: exploring configurations and pricing in targeted micro-markets. Ready for site visit scheduling."
        reply = "Thank you for the details. I've curated 3 matching units in that configuration. Would tomorrow 11 AM or 4 PM suit you better for an accompanied site tour?"
    else:
        score = "cold"
        confidence = 0.72
        reasoning = "Top-of-funnel inquiry: preliminary inquiry regarding project details."
        reply = "Thanks for reaching out! We've sent the complete project brochure and pricing breakdown to your WhatsApp. Let us know if you'd like to schedule a virtual walkthrough!"

    return {
        "status": "success",
        "lead_phone": payload.lead_phone,
        "lead_name": payload.lead_name or "Prospective Buyer",
        "reply_message": reply,
        "score": score,
        "score_card": {
            "score": score,
            "confidence": confidence,
            "reasoning": reasoning,
            "simulated": True
        }
    }


