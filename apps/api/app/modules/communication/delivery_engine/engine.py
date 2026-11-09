"""
Delivery Engine — Outbound Message Lifecycle
=============================================
Manages the complete outbound message lifecycle:

  QUEUED → SENT → DELIVERED → READ
                ↘ FAILED → RETRY → dead_letter

Step 12 of the 13-step message lifecycle pipeline.

Every outbound message is:
1. Persisted to ChannelMessage (DB)
2. Enqueued to OutboundQueue (DB-persisted, restart-safe)
3. Picked up by OutboundWorker → sent via provider
4. Status callbacks update DeliveryStatusRecord (immutable audit log)
"""
from __future__ import annotations

import hashlib
import asyncio
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.communication.provider_adapters.base_provider import (
    OutboundMessageDTO, ProviderResponse, DeliveryStatusEnum
)
from app.modules.communication.channel_manager.manager import ChannelManager
from app.models.communication_models import (
    ChannelMessage, DeliveryStatusRecord, OutboundQueue,
    OmnichannelConversation
)

logger = logging.getLogger(__name__)


class DeliveryEngine:
    """
    Orchestrates outbound message delivery lifecycle.
    Used by router endpoints and workers.
    """

    def __init__(self, channel_manager: ChannelManager):
        self._channel_manager = channel_manager

    async def enqueue(
        self,
        conversation: OmnichannelConversation,
        content: str,
        channel: str,
        recipient_identifier: str,
        db: AsyncSession,
        message_type: str = "text",
        sent_by_ai: bool = False,
        sent_by_agent_id: Optional[str] = None,
        template_id: Optional[str] = None,
        template_variables: Optional[Dict[str, str]] = None,
        content_structured: Optional[Dict[str, Any]] = None,
        priority: int = 5,
        idempotency_key: Optional[str] = None,
    ) -> ChannelMessage:
        """
        Create ChannelMessage + OutboundQueue entry.
        Returns ChannelMessage immediately; delivery is async.

        ``idempotency_key`` — when supplied (e.g. by a retried Celery task or a
        scheduled dispatcher) a second call with the same key returns the already
        persisted message instead of creating a duplicate send. When omitted a
        random key is generated, preserving the previous behaviour.
        """
        from app.modules.communication.contact_policy import validate_contact
        lead = await validate_contact(db, conversation.lead_id, conversation.organization_id, channel,
                                      actor_id=sent_by_agent_id, recipient=recipient_identifier)
        from app.modules.communication.inventory_policy import PROPERTY_ACTIONS, validate_inventory
        structured = content_structured or {}
        await validate_inventory(db, conversation.organization_id, sent_by_agent_id or lead.broker_id,
            structured.get("listing_snapshots"), required=structured.get("contact_action") in PROPERTY_ACTIONS)
        if idempotency_key:
            existing_stmt = select(ChannelMessage).where(
                ChannelMessage.organization_id == conversation.organization_id,
                ChannelMessage.idempotency_key == idempotency_key,
            )
            existing = (await db.execute(existing_stmt)).scalars().first()
            if existing is not None:
                logger.info(
                    f"[DeliveryEngine] Idempotent hit for key={idempotency_key} "
                    f"msg_id={existing.id} — returning existing message."
                )
                return existing
        else:
            idempotency_key = hashlib.sha256(
                f"out:{conversation.id}:{uuid.uuid4()}".encode()
            ).hexdigest()[:64]

        provider = self._channel_manager.get_provider(channel)

        # ─── Create ChannelMessage ────────────────────────────────────────────
        msg = ChannelMessage(
            conversation_id=conversation.id,
            organization_id=conversation.organization_id,
            lead_id=conversation.lead_id,
            channel=channel,
            provider_name=provider.provider_name,
            direction="outbound",
            message_type=message_type,
            content=content,
            content_structured=content_structured,
            sender_identifier="system",
            sender_name="WefyLabs AI" if sent_by_ai else "Agent",
            sent_by_ai=sent_by_ai,
            sent_by_agent_id=sent_by_agent_id,
            template_id=template_id,
            idempotency_key=idempotency_key,
            delivery_status="queued",
        )
        db.add(msg)
        await db.flush()

        # ─── Create OutboundQueue Entry ───────────────────────────────────────
        queue_entry = OutboundQueue(
            organization_id=conversation.organization_id,
            message_id=msg.id,
            status="pending",
            provider_name=provider.provider_name,
            channel=channel,
            recipient_identifier=recipient_identifier,
            payload={
                "message_id": msg.id,
                "conversation_id": conversation.id,
                "organization_id": conversation.organization_id,
                "channel": channel,
                "provider_name": provider.provider_name,
                "recipient_identifier": recipient_identifier,
                "content": content,
                "message_type": message_type,
                "content_structured": content_structured,
                "template_id": template_id,
                "template_variables": template_variables,
            },
            priority=priority,
            idempotency_key=idempotency_key,
        )
        db.add(queue_entry)

        # ─── Initial DeliveryStatusRecord ────────────────────────────────────
        status_record = DeliveryStatusRecord(
            message_id=msg.id,
            organization_id=conversation.organization_id,
            status="queued",
            provider_name=provider.provider_name,
        )
        db.add(status_record)

        # Emit Transactional Outbox Event (Master Build 03)
        from app.models.outbox_models import OutboxEvent, OutboxStatus
        db.add(OutboxEvent(
            event_id=str(uuid.uuid4()),
            tenant_id=conversation.organization_id,
            event_type="message.queued",
            aggregate_type="conversation",
            aggregate_id=conversation.id,
            payload={
                "message_id": msg.id,
                "conversation_id": conversation.id,
                "channel": channel,
                "recipient": recipient_identifier,
                "content": content,
            },
            status=OutboxStatus.PENDING,
            idempotency_key=f"outbox_queued_{msg.id}",
        ))

        # Update conversation stats
        conversation.total_messages = (conversation.total_messages or 0) + 1
        conversation.last_message_at = datetime.now(timezone.utc)
        conversation.last_channel = channel
        conversation.last_message_preview = content[:200]

        await db.flush()
        logger.info(
            f"[DeliveryEngine] Enqueued msg_id={msg.id} channel={channel} "
            f"org={conversation.organization_id}"
        )
        return msg

    async def process_queue_item(
        self,
        queue_item: OutboundQueue,
        db: AsyncSession,
    ) -> ProviderResponse:
        """
        Process a single OutboundQueue item.
        Called by OutboundWorker.
        """
        from app.modules.communication.contact_policy import validate_contact
        parent = await db.scalar(select(ChannelMessage).where(
            ChannelMessage.id == queue_item.message_id,
            ChannelMessage.organization_id == queue_item.organization_id,
        ))
        if parent is not None:
            try:
                lead = await validate_contact(db, parent.lead_id, parent.organization_id, queue_item.channel,
                    actor_id=parent.sent_by_agent_id, recipient=queue_item.recipient_identifier)
                from app.modules.communication.inventory_policy import PROPERTY_ACTIONS, validate_inventory
                structured = parent.content_structured or {}
                await validate_inventory(db, parent.organization_id, parent.sent_by_agent_id or lead.broker_id,
                    structured.get("listing_snapshots"), required=structured.get("contact_action") in PROPERTY_ACTIONS)
            except ValueError:
                await self._mark_failed(db, queue_item, "OUTBOUND_POLICY_BLOCKED")
                return ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.BLOCKED,
                                        error_code="OUTBOUND_POLICY_BLOCKED")
        queue_item = await db.scalar(select(OutboundQueue).where(
            OutboundQueue.id == queue_item.id,
        ).with_for_update().execution_options(populate_existing=True))
        if queue_item is None:
            return ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.BLOCKED, error_code="QUEUE_NOT_FOUND")
        if queue_item.status not in ("pending", "retry"):
            return ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.UNKNOWN, error_code="QUEUE_ALREADY_CLAIMED", retryable=False)
        now = datetime.now(timezone.utc)
        next_attempt = queue_item.next_attempt_at
        if next_attempt and (next_attempt.replace(tzinfo=timezone.utc) if next_attempt.tzinfo is None else next_attempt) > now:
            return ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.QUEUED, error_code="NOT_DUE")
        message = await db.scalar(select(ChannelMessage).where(
            ChannelMessage.id == queue_item.message_id,
            ChannelMessage.organization_id == queue_item.organization_id,
        ).with_for_update().execution_options(populate_existing=True))
        if message is None:
            queue_item.status = "failed"
            queue_item.last_error = "MESSAGE_PARENT_NOT_AVAILABLE"
            return ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.BLOCKED, error_code="MESSAGE_PARENT_NOT_AVAILABLE")
        message_state = (message.delivery_status or "").lower()
        if message.provider_message_id and message_state in ("sent", "delivered", "read", "accepted", "submitted", "pending"):
            queue_item.status = "sent" if message_state in ("sent", "delivered", "read") else "accepted"
            return ProviderResponse(success=True, provider_message_id=message.provider_message_id, delivery_status=DeliveryStatusEnum(message_state.upper()))
        if message_state in ("sending", "unknown"):
            queue_item.status = "unknown"
            queue_item.last_error = "PROVIDER_OUTCOME_UNCONFIRMED"
            return ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.UNKNOWN, error_code="PROVIDER_OUTCOME_UNCONFIRMED")
        payload = queue_item.payload or {}
        channel = queue_item.channel
        provider_name = queue_item.provider_name

        from app.modules.communication.channels import Channel, ChannelStatusService, ChannelNotSendableError, ensure_channel_sendable
        try:
            if payload.get("organization_id", queue_item.organization_id) != queue_item.organization_id or payload.get("message_id", message.id) != message.id:
                raise ValueError("Queue payload parent mismatch.")
            conversation = await db.scalar(select(OmnichannelConversation).where(
                OmnichannelConversation.id == message.conversation_id,
                OmnichannelConversation.organization_id == queue_item.organization_id,
                OmnichannelConversation.lead_id == message.lead_id,
            ))
            if conversation is None:
                raise ValueError("Queue conversation parent mismatch.")
            canonical = Channel.normalize(channel)
            from app.modules.sales_action.approval_store import verify_queued_approval
            await verify_queued_approval(db, message, lead, queue_item.idempotency_key, consume=True)
            if message.sent_by_ai or message.sender_type in ("AI_AGENT", "AUTOMATION"):
                from app.modules.communication.automation_policy import validate_automated_contact
                lead, permitted, next_time = await validate_automated_contact(db, message.lead_id, queue_item.organization_id, canonical)
                expected_recipient = lead.email if canonical is Channel.EMAIL else lead.phone if canonical in (Channel.WHATSAPP, Channel.SMS) else queue_item.recipient_identifier
                if not expected_recipient or expected_recipient != queue_item.recipient_identifier:
                    raise ValueError("Queue recipient no longer matches current lead.")
                if not permitted:
                    queue_item.status = "retry"
                    queue_item.next_attempt_at = next_time
                    queue_item.last_error = "DEFERRED_CONTACT_WINDOW"
                    return ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.QUEUED, error_code="DEFERRED_CONTACT_WINDOW")
            await ensure_channel_sendable(canonical, ChannelStatusService(self._channel_manager))
        except (ValueError, ChannelNotSendableError) as exc:
            code = "CHANNEL_DISABLED" if isinstance(exc, ChannelNotSendableError) else "OUTBOUND_POLICY_BLOCKED"
            await self._mark_failed(db, queue_item, code)
            return ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.BLOCKED, error_code=code)

        try:
            provider = self._channel_manager.get_provider(channel, provider_name)
        except ValueError:
            await self._mark_failed(db, queue_item, "NO_PROVIDER")
            return ProviderResponse(success=False, status="failed",
                                    delivery_status=DeliveryStatusEnum.CONFIGURATION_REQUIRED,
                                    error_code="NO_PROVIDER")

        outbound_dto = OutboundMessageDTO(
            message_id=payload.get("message_id", queue_item.message_id),
            conversation_id=message.conversation_id,
            organization_id=message.organization_id,
            channel=channel,
            provider_name=provider_name,
            recipient_identifier=queue_item.recipient_identifier,
            content=message.content,
            message_type=payload.get("message_type", "text"),
            content_structured=message.content_structured,
            template_id=payload.get("template_id"),
            template_variables=payload.get("template_variables"),
            idempotency_key=queue_item.idempotency_key,
        )
        if message.sent_by_ai or message.sender_type in ('AI_AGENT', 'AUTOMATION'):
            from app.modules.sales_action.dto import SalesActionDecisionDTO
            reviewed = SalesActionDecisionDTO.model_validate(message.content_structured['approved_decision'])
            # Provider-facing subject/template fields must not come from mutable
            # queue payload fields outside the persisted review.
            outbound_dto.content_structured = dict(message.content_structured,
                subject=reviewed.draft_message_subject)
            outbound_dto.template_id = None
            outbound_dto.template_variables = None

        # Commit the claim before external I/O. A crashed/ambiguous send stays
        # processing for reconciliation and is never blindly replayed by the worker.
        queue_item.status = "processing"
        message.delivery_status = "sending"
        await db.commit()
        start_ms = int(time.time() * 1000)
        try:
            # The durable claim is separate from the contact fence. Re-read
            # after the commit so a committed STOP/revocation wins this gap.
            lead = await validate_contact(db, message.lead_id, message.organization_id, channel,
                actor_id=message.sent_by_agent_id, recipient=queue_item.recipient_identifier)
            await verify_queued_approval(db, message, lead, queue_item.idempotency_key)
            if message.sent_by_ai or message.sender_type in ('AI_AGENT', 'AUTOMATION'):
                _, permitted, _ = await validate_automated_contact(db, message.lead_id, message.organization_id, channel)
                if not permitted:
                    raise ValueError('CONTACT_WINDOW_CHANGED_AFTER_CLAIM')
            structured = message.content_structured or {}
            await validate_inventory(db, message.organization_id, message.sent_by_agent_id or lead.broker_id,
                structured.get("listing_snapshots"), required=structured.get("contact_action") in PROPERTY_ACTIONS)
            result = await asyncio.wait_for(provider.send(outbound_dto), timeout=25)
        except ValueError:
            await self._mark_failed(db, queue_item, "OUTBOUND_POLICY_BLOCKED")
            return ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.BLOCKED,
                                    error_code="OUTBOUND_POLICY_BLOCKED")
        except Exception:
            result = ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.UNKNOWN, error_code="PROVIDER_OUTCOME_UNCONFIRMED", retryable=False)
        latency_ms = int(time.time() * 1000) - start_ms

        state = result.delivery_status.value.lower()
        if result.success and result.provider_message_id and state in ("sent", "delivered", "read"):
            await self._mark_sent(db, queue_item, result, latency_ms)
        elif result.success or result.delivery_status is DeliveryStatusEnum.UNKNOWN:
            pending = result.success and result.provider_message_id and state in ("pending", "queued", "submitted", "accepted")
            queue_item.status = "accepted" if pending else "unknown"
            queue_item.last_error = None if pending else "PROVIDER_OUTCOME_UNCONFIRMED"
            queue_item.processed_at = datetime.now(timezone.utc)
            await db.execute(update(ChannelMessage).where(ChannelMessage.id == queue_item.message_id).values(
                delivery_status=state if pending else "unknown", provider_message_id=result.provider_message_id,
                sent_at=None, failed_at=None,
            ))
            db.add(DeliveryStatusRecord(message_id=queue_item.message_id, organization_id=queue_item.organization_id,
                status=state if pending else "unknown", provider_name=provider_name, provider_message_id=result.provider_message_id,
                error_code=None if pending else "PROVIDER_OUTCOME_UNCONFIRMED", latency_ms=latency_ms))
            if not pending:
                result = ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.UNKNOWN, error_code="PROVIDER_OUTCOME_UNCONFIRMED", retryable=False)
                await self._sync_followup(db, queue_item.message_id, "HUMAN_REVIEW", None)
            else:
                await self._sync_followup(db, queue_item.message_id, state.upper(), None)
        elif result.retryable and not result.provider_message_id and (
            result.delivery_status is DeliveryStatusEnum.RATE_LIMITED or
            (channel == 'webchat' and result.error_code == 'WEBCHAT_SESSION_OFFLINE')
        ):
            await self._schedule_retry(db, queue_item, result)
        elif result.retryable:
            # A broad temporary-error hint (for example HTTP5xx) does not prove
            # that a remote effect did not occur. Require reconciliation.
            queue_item.status='unknown'
            queue_item.last_error='PROVIDER_OUTCOME_UNCONFIRMED'
            await db.execute(update(ChannelMessage).where(ChannelMessage.id == queue_item.message_id).values(
                delivery_status='unknown',provider_message_id=result.provider_message_id,sent_at=None,failed_at=None))
            await self._sync_followup(db,queue_item.message_id,'HUMAN_REVIEW',None)
            result=ProviderResponse(success=False,delivery_status=DeliveryStatusEnum.UNKNOWN,
                error_code='PROVIDER_OUTCOME_UNCONFIRMED',retryable=False)
        else:
            await self._mark_failed(db, queue_item, result.error_code or "PROVIDER_REJECTED")

        return result

    async def update_delivery_status(
        self, db: AsyncSession,
        provider_message_id: str,
        status: str,
        channel: str,
        provider_name: str,
        error_code: Optional[str] = None,
        error_message: Optional[str] = None,
        organization_id: Optional[str] = None,
    ) -> None:
        """
        Called when provider sends a delivery webhook (delivered/read/failed).
        Updates ChannelMessage.delivery_status + creates DeliveryStatusRecord.
        """
        # Find message by provider_message_id
        stmt = select(ChannelMessage).where(
            ChannelMessage.provider_message_id == provider_message_id,
            ChannelMessage.provider_name == provider_name,
            ChannelMessage.channel == channel,
        )
        if organization_id:
            stmt = stmt.where(ChannelMessage.organization_id == organization_id)
        result = await db.execute(stmt.with_for_update().execution_options(populate_existing=True).limit(2))
        matches = result.scalars().all()
        if len(matches) != 1:
            logger.warning(f"[DeliveryEngine] Cannot find message for provider_id={provider_message_id}")
            return
        msg = matches[0]
        status = status.lower()
        if (msg.delivery_status or "").lower() == status:
            return  # Duplicate provider receipt is not a new transition.

        from app.models.communication_models import validate_message_status_transition
        if not validate_message_status_transition(msg.delivery_status, status):
            logger.warning(
                f"[DeliveryEngine] Blocked invalid status transition: "
                f"{msg.delivery_status} -> {status} for msg_id={msg.id}"
            )
            return

        now = datetime.now(timezone.utc)
        first_confirmed_contact = status in ("sent", "delivered", "read") and msg.sent_at is None
        msg.delivery_status = status
        if status in ("sent", "delivered", "read") and msg.sent_at is None:
            msg.sent_at = now
        if status == "sent":
            msg.failed_at = None
        if status == "delivered":
            msg.delivered_at = now
        elif status == "read":
            msg.delivered_at = msg.delivered_at or now
            msg.read_at = now
        elif status == "failed":
            msg.failed_at = now
            msg.failure_reason = error_message

        # Append immutable status record
        status_rec = DeliveryStatusRecord(
            message_id=msg.id,
            organization_id=msg.organization_id,
            status=status,
            provider_name=provider_name,
            provider_message_id=provider_message_id,
            error_code=error_code,
            error_message=error_message,
        )
        db.add(status_rec)
        if first_confirmed_contact and (msg.sent_by_ai or msg.sender_type in ("AI_AGENT", "AUTOMATION")):
            from app.modules.sales_action.guards.fatigue_guard import FatigueGuard
            await FatigueGuard(db).record_outbound_sent(msg.lead_id, msg.organization_id)
        await self._sync_followup(db, msg.id, status.upper(), msg.sent_at)

        # Emit OutboxEvent for delivery state transition
        from app.models.outbox_models import OutboxEvent, OutboxStatus
        db.add(OutboxEvent(
            event_id=str(uuid.uuid4()),
            tenant_id=msg.organization_id,
            event_type=f"message.{status.lower()}",
            aggregate_type="message",
            aggregate_id=msg.id,
            payload={
                "message_id": msg.id,
                "provider_message_id": provider_message_id,
                "status": status,
                "error": error_message,
            },
            status=OutboxStatus.PENDING,
            idempotency_key=f"outbox_status_{msg.id}_{status}",
        ))
        await db.flush()

    # ─── Internal Helpers ─────────────────────────────────────────────────────

    async def _mark_sent(self, db: AsyncSession, queue_item: OutboundQueue,
                         result: ProviderResponse, latency_ms: int) -> None:
        message = await db.scalar(select(ChannelMessage).where(
            ChannelMessage.id == queue_item.message_id,
            ChannelMessage.organization_id == queue_item.organization_id,
        ).with_for_update().execution_options(populate_existing=True))
        first_confirmed_contact = message is not None and message.sent_at is None and (message.sent_by_ai or message.sender_type in ("AI_AGENT", "AUTOMATION"))
        now = datetime.now(timezone.utc)
        queue_item.status = "sent"
        queue_item.processed_at = now

        # Update ChannelMessage
        await db.execute(
            update(ChannelMessage)
            .where(ChannelMessage.id == queue_item.message_id)
            .values(
                delivery_status=result.delivery_status.value.lower(),
                sent_at=now,
                delivered_at=now if result.delivery_status in (DeliveryStatusEnum.DELIVERED, DeliveryStatusEnum.READ) else None,
                read_at=now if result.delivery_status is DeliveryStatusEnum.READ else None,
                provider_message_id=result.provider_message_id,
            )
        )

        # Status record
        db.add(DeliveryStatusRecord(
            message_id=queue_item.message_id,
            organization_id=queue_item.organization_id,
            status=result.delivery_status.value.lower(),
            provider_name=queue_item.provider_name,
            provider_message_id=result.provider_message_id,
            latency_ms=latency_ms,
        ))
        if first_confirmed_contact:
            from app.modules.sales_action.guards.fatigue_guard import FatigueGuard
            await FatigueGuard(db).record_outbound_sent(message.lead_id, message.organization_id)
        await self._sync_followup(db, queue_item.message_id, result.delivery_status.value, now)
        await db.flush()

    async def _mark_failed(self, db: AsyncSession, queue_item: OutboundQueue,
                           error: str) -> None:
        queue_item.status = "failed"
        queue_item.last_error = error
        queue_item.processed_at = datetime.now(timezone.utc)

        await db.execute(
            update(ChannelMessage)
            .where(ChannelMessage.id == queue_item.message_id)
            .values(delivery_status="failed", failure_reason=error, failed_at=datetime.now(timezone.utc))
        )
        await self._sync_followup(db, queue_item.message_id, "FAILED", None)
        await db.flush()

    async def _sync_followup(self, db, message_id, status, sent_at):
        """Reflect actual Hub outcomes on the originating scheduled execution."""
        from app.models.follow_up_models import FollowUpExecution
        message = await db.get(ChannelMessage, message_id)
        if message is None:
            return
        execution_id = (message.content_structured or {}).get('followup_execution_id')
        if not execution_id and (message.idempotency_key or '').startswith('followup:'):
            execution_id = message.idempotency_key.removeprefix('followup:')
        if not execution_id:
            return
        execution = await db.scalar(select(FollowUpExecution).where(
            FollowUpExecution.id == execution_id,
            FollowUpExecution.organization_id == message.organization_id,
            FollowUpExecution.lead_id == message.lead_id,
        ))
        if execution:
            execution.status = status
            if sent_at and execution.executed_at is None:
                execution.executed_at = sent_at

    async def _schedule_retry(self, db: AsyncSession, queue_item: OutboundQueue,
                              result: ProviderResponse) -> None:
        """Schedule exponential backoff retry or move to dead_letter."""
        from datetime import timedelta
        retry_count = queue_item.retry_count + 1

        if retry_count > queue_item.max_retries:
            queue_item.status = "dead_letter"
            queue_item.last_error = result.error_message
            await db.execute(
                update(ChannelMessage)
                .where(ChannelMessage.id == queue_item.message_id)
                .values(delivery_status="failed", failure_reason=result.error_message)
            )
            logger.error(
                f"[DeliveryEngine] Message moved to dead_letter msg_id={queue_item.message_id}"
            )
            await self._sync_followup(db,queue_item.message_id,'FAILED',None)
        else:
            # Exponential backoff: 2^n seconds (2, 4, 8, 16, 32 sec)
            backoff_seconds = 2 ** retry_count
            queue_item.status = "retry"
            queue_item.retry_count = retry_count
            queue_item.last_error = result.error_message
            queue_item.next_attempt_at = datetime.now(timezone.utc) + timedelta(seconds=backoff_seconds)
            await db.execute(update(ChannelMessage).where(ChannelMessage.id == queue_item.message_id).values(
                delivery_status='queued',failure_reason=result.error_code or 'EXPLICIT_RETRYABLE_REJECTION',failed_at=None))
            db.add(DeliveryStatusRecord(message_id=queue_item.message_id,organization_id=queue_item.organization_id,
                status='rate_limited' if result.delivery_status is DeliveryStatusEnum.RATE_LIMITED else 'deferred',
                provider_name=queue_item.provider_name,error_code=result.error_code))
            logger.warning(
                f"[DeliveryEngine] Retry scheduled msg_id={queue_item.message_id} "
                f"attempt={retry_count} backoff={backoff_seconds}s"
            )

        await db.flush()
