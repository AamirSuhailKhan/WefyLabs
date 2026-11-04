"""Durable domain-event publication after the business transaction commits."""

import asyncio
import uuid
from datetime import UTC, datetime

from app.infrastructure.events.event_bus import DomainEvent, event_bus
from app.models.organization import Organization
from app.models.outbox_models import OutboxEvent, OutboxStatus
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError


class TransactionalEventPublisher:
    """Persist the complete event envelope in the caller's transaction."""

    def __init__(self, db, organization_id):
        self.db = db
        self.organization_id = str(uuid.UUID(organization_id))

    async def publish(self, event: DomainEvent):
        if event.organization_id != self.organization_id:
            raise ValueError("Domain event does not belong to the import organization")
        envelope = event.model_dump(mode="json")
        existing = await self.db.scalar(
            select(OutboxEvent).where(OutboxEvent.event_id == event.event_id)
        )
        if existing is None:
            row = OutboxEvent(
                event_id=event.event_id,
                tenant_id=self.organization_id,
                event_type="domain_event.dispatch",
                aggregate_type="DomainEvent",
                aggregate_id=event.payload.get("lead_id")
                or event.payload.get("customer_id")
                or self.organization_id,
                payload=envelope,
                idempotency_key="domain:" + event.event_id,
            )
            try:
                async with self.db.begin_nested():
                    self.db.add(row)
                    await self.db.flush()
                return row
            except IntegrityError:
                existing = await self.db.scalar(
                    select(OutboxEvent).where(OutboxEvent.event_id == event.event_id)
                )
                if existing is None:
                    raise
        if (
            existing.tenant_id != self.organization_id
            or existing.payload != envelope
            or existing.event_type != "domain_event.dispatch"
            or existing.aggregate_type != "DomainEvent"
        ):
            raise ValueError("Domain event identity has a different recorded envelope")
        return existing


async def dispatch_domain_events(db, *, organization_id=None, limit=25, publisher=None):
    """Claim bounded rows with SKIP LOCKED and commit each dispatch outcome.

    A crash releases the database claim. Delivery is at least once; the original
    event identity survives retries so consumers can deduplicate their work.
    Only this explicit envelope type is consumed; other business outboxes remain
    untouched. Handler failure is persisted for retry, never called delivered.
    """
    from app.tasks.queue_workers import _record_analytics_event

    limit = max(1, min(int(limit), 100))
    cutoff = datetime.now(UTC)
    counts = {"processed": 0, "failed": 0}
    publisher = publisher or event_bus
    for _ in range(limit):
        conditions = [
            OutboxEvent.event_type == "domain_event.dispatch",
            OutboxEvent.aggregate_type == "DomainEvent",
            or_(
                OutboxEvent.status == OutboxStatus.PENDING,
                and_(
                    OutboxEvent.status == OutboxStatus.FAILED,
                    OutboxEvent.next_retry_at <= cutoff,
                ),
            ),
        ]
        if organization_id is not None:
            conditions.append(OutboxEvent.tenant_id == str(uuid.UUID(organization_id)))
        row = await db.scalar(
            select(OutboxEvent)
            .where(*conditions)
            .order_by(OutboxEvent.created_at, OutboxEvent.id)
            .limit(1)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if row is None:
            await db.rollback()
            break
        try:
            event = DomainEvent.model_validate(row.payload)
            if event.organization_id != row.tenant_id:
                raise ValueError("Outbox envelope tenant mismatch")
            organization = await db.scalar(
                select(Organization.id)
                .where(
                    Organization.id == uuid.UUID(row.tenant_id),
                    Organization.deleted_at.is_(None),
                )
                .with_for_update(read=True)
            )
            if organization is None:
                raise ValueError("Outbox organization is unavailable")
            await _record_analytics_event(
                db,
                {
                    **event.model_dump(mode="json"),
                    "actor_id": event.actor.user_id,
                    "actor_type": event.actor.actor_type,
                },
                producer="domain_event_outbox",
            )
            if publisher is event_bus:
                from app.infrastructure.events.subscribers import (
                    event_history_subscriber,
                )

                # This consumer already persists history in the same transaction.
                # Avoid enqueueing a second history write for the same event.
                dispatch = publisher.publish(
                    event,
                    raise_errors=True,
                    exclude_handlers=(event_history_subscriber,),
                )
            else:
                dispatch = publisher.publish(event, raise_errors=True)
            await asyncio.wait_for(dispatch, timeout=10)
            row.mark_processed()
            counts["processed"] += 1
        except Exception as error:
            if not db.is_active:
                await db.rollback()
                raise
            row.mark_failed(type(error).__name__, next_retry_delay_seconds=30)
            counts["failed"] += 1
        await db.commit()
    return counts
