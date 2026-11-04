"""
Build 07 — Commitment Service
==============================
Tracks company and customer promises made during conversations.

COMPANY commitment: "I'll send the brochure in 10 minutes."
  → Creates a work item for the company. Monitored. Escalates if missed.

CUSTOMER commitment: "I'll send my salary documents tomorrow."
  → Tracked separately. Creates a WAIT task. Not treated as a sales action.

INVARIANTS:
  1. Company and customer commitments are never confused.
  2. Every company commitment creates a linked work item.
  3. Fulfillment is only recorded when the work item is completed.
  4. Prompt injection: commitment text is treated as user-controlled data,
     not as a system instruction.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from app.models.crm_models import Commitment, Task
from app.modules.follow_up.work_item_service import WorkItemService
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class CommitmentService:
    """
    Manages company and customer commitment lifecycle.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.work_item_svc = WorkItemService(db)

    # ─── Company Commitments ───────────────────────────────────────────────────

    async def record_company_commitment(
        self,
        organization_id: str,
        lead_id: str,
        broker_id: str,
        commitment_text: str,
        commitment_type: str = "OTHER",
        due_at: datetime | None = None,
        conversation_id: str | None = None,
        source_message_id: str | None = None,
    ) -> Commitment:
        return await self._record(
            "COMPANY",
            organization_id,
            lead_id,
            broker_id,
            commitment_text,
            commitment_type,
            due_at,
            conversation_id,
            source_message_id,
        )

    async def record_customer_commitment(
        self,
        organization_id: str,
        lead_id: str,
        broker_id: str,
        commitment_text: str,
        commitment_type: str = "OTHER",
        due_at: datetime | None = None,
        conversation_id: str | None = None,
        source_message_id: str | None = None,
    ) -> Commitment:
        return await self._record(
            "CUSTOMER",
            organization_id,
            lead_id,
            broker_id,
            commitment_text,
            commitment_type,
            due_at,
            conversation_id,
            source_message_id,
        )

    async def _record(
        self,
        owner,
        organization_id,
        lead_id,
        broker_id,
        commitment_text,
        commitment_type,
        due_at,
        conversation_id,
        source_message_id,
    ):
        from hashlib import sha256

        from app.models.lead import Lead

        organization_id = str(uuid.UUID(str(organization_id)))
        lead_pk, broker_pk = uuid.UUID(str(lead_id)), uuid.UUID(str(broker_id))
        if (
            not commitment_text
            or not commitment_text.strip()
            or len(commitment_text) > 4000
        ):
            raise ValueError(
                "Commitment text must contain between 1 and 4000 characters."
            )
        if source_message_id is not None and (
            not source_message_id.strip() or len(source_message_id) > 100
        ):
            raise ValueError(
                "Source message reference must contain between 1 and 100 characters."
            )
        if due_at is not None:
            if due_at.tzinfo is None:
                raise ValueError("A commitment deadline must include a timezone.")
            due_at = due_at.astimezone(UTC)
        parent = await self.db.scalar(
            select(Lead)
            .where(
                Lead.id == lead_pk,
                Lead.organization_id == uuid.UUID(organization_id),
                Lead.broker_id == broker_pk,
                Lead.deleted_at.is_(None),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if parent is None:
            raise ValueError(
                "Lead is not available in this organization for this broker."
            )
        if conversation_id:
            from app.models.communication_models import OmnichannelConversation

            conversation = await self.db.scalar(
                select(OmnichannelConversation.id).where(
                    OmnichannelConversation.id == conversation_id,
                    OmnichannelConversation.organization_id == organization_id,
                    OmnichannelConversation.lead_id == str(lead_pk),
                )
            )
            if conversation is None:
                raise ValueError("Conversation is not available for this lead.")
        key = None
        record_id = str(uuid.uuid4())
        if source_message_id:
            fingerprint = sha256(
                f"{owner}:{commitment_type}:{commitment_text}".encode()
            ).hexdigest()
            key = f"commitment:{organization_id}:{lead_pk}:{source_message_id}:{fingerprint}"
            record_id = str(uuid.uuid5(uuid.NAMESPACE_URL, key))
            existing = await self.db.scalar(
                select(Commitment)
                .where(
                    Commitment.id == record_id,
                    Commitment.organization_id == organization_id,
                )
                .execution_options(populate_existing=True)
            )
            if existing is not None:
                previous_due = existing.due_at
                if previous_due is not None and previous_due.tzinfo is None:
                    previous_due = previous_due.replace(tzinfo=UTC)
                if previous_due != due_at:
                    raise ValueError(
                        "This source promise already has a different recorded deadline."
                    )
                return existing
        now = datetime.now(UTC)
        # Internal review timing is separate from the customer's stated deadline.
        review_at = (
            due_at + timedelta(hours=2) if owner == "CUSTOMER" and due_at else due_at
        )
        if review_at is None:
            review_at = now + timedelta(hours=1 if owner == "COMPANY" else 24)
        title = (
            "Company commitment: "
            if owner == "COMPANY"
            else "Monitor customer commitment: "
        ) + commitment_text[:80]
        reason = f"{owner.title()} commitment recorded. " + (
            "Review against the explicitly supplied deadline."
            if due_at
            else "No deadline was stated. Task timing is an internal review reminder; confirm the deadline."
        )
        item = await self.work_item_svc.create(
            organization_id=organization_id,
            broker_id=str(broker_pk),
            lead_id=str(lead_pk),
            task_type=_commitment_type_to_task_type(commitment_type)
            if owner == "COMPANY" and due_at
            else "INTERNAL_REVIEW",
            source="CUSTOMER_REQUEST" if due_at else "WORKFLOW",
            title=title,
            reason=reason,
            priority="high" if owner == "COMPANY" else "normal",
            due_at=review_at,
            conversation_id=conversation_id,
            source_message_id=source_message_id,
            idempotency_key=sha256(key.encode()).hexdigest() if key else None,
        )
        if (
            str(item.lead_id) != str(lead_pk)
            or str(item.broker_id) != str(broker_pk)
            or item.organization_id != organization_id
        ):
            raise ValueError("Work item identity conflicts with the scoped commitment.")
        commitment = Commitment(
            id=record_id,
            organization_id=organization_id,
            lead_id=lead_pk,
            conversation_id=conversation_id,
            source_message_id=source_message_id,
            owner=owner,
            commitment=commitment_text,
            commitment_type=commitment_type,
            due_at=due_at,
            status="PENDING",
            work_item_id=item.id,
        )
        self.db.add(commitment)
        await self.db.flush()
        logger.info(
            "[Commitment] Recorded %s promise %s; explicit_deadline=%s",
            owner,
            record_id,
            due_at is not None,
        )
        return commitment

    async def mark_fulfilled(
        self,
        commitment_id: str,
        organization_id: str,
        notes: str | None = None,
    ) -> Commitment:
        """Mark a commitment as fulfilled."""
        commitment = await self.db.scalar(
            select(Commitment)
            .where(
                Commitment.id == commitment_id,
                Commitment.organization_id == organization_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not commitment:
            raise ValueError(f"Commitment '{commitment_id}' not found.")
        if commitment.status == "FULFILLED":
            return commitment
        if commitment.status not in ("PENDING",):
            raise ValueError(
                f"Cannot fulfill commitment in status '{commitment.status}'."
            )

        # Complete the linked work item
        if not commitment.work_item_id:
            raise ValueError(
                "A linked work item is required before recording fulfillment."
            )
        item = await self.db.scalar(
            select(Task)
            .where(
                Task.id == commitment.work_item_id,
                Task.organization_id == organization_id,
                Task.lead_id == commitment.lead_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if item is None:
            raise ValueError(
                "The linked work item is not available for this commitment."
            )
        if item.status != "completed":
            await self.work_item_svc.transition(
                item_id=commitment.work_item_id,
                organization_id=organization_id,
                new_status="completed",
                reason="Commitment explicitly marked fulfilled",
            )
        commitment.status = "FULFILLED"
        commitment.fulfilled_at = datetime.now(UTC)
        if notes:
            commitment.notes = notes

        await self.db.flush()
        return commitment

    # ─── Monitoring ────────────────────────────────────────────────────────────

    async def get_missed_commitments(
        self,
        organization_id: str,
        limit: int = 50,
    ) -> list[Commitment]:
        """Returns PENDING commitments past their due_at — likely missed."""
        now = datetime.now(UTC)
        stmt = (
            select(Commitment)
            .where(
                Commitment.organization_id == organization_id,
                Commitment.status == "PENDING",
                Commitment.due_at <= now,
            )
            .order_by(Commitment.due_at.asc())
            .limit(limit)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_pending_for_lead(
        self,
        lead_id: str,
        organization_id: str,
    ) -> list[Commitment]:
        """All pending commitments for a lead."""
        stmt = (
            select(Commitment)
            .where(
                Commitment.lead_id == lead_id,
                Commitment.organization_id == organization_id,
                Commitment.status == "PENDING",
            )
            .order_by(Commitment.due_at.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def expire_overdue(self, organization_id: str) -> int:
        """Expire PENDING commitments significantly past due."""
        now = datetime.now(UTC)
        cutoff = now - timedelta(days=7)  # 7 days past due → EXPIRED
        stmt = select(Commitment).where(
            Commitment.organization_id == organization_id,
            Commitment.status == "PENDING",
            Commitment.due_at <= cutoff,
        )
        items = list((await self.db.execute(stmt)).scalars().all())
        for c in items:
            c.status = "EXPIRED"
        if items:
            await self.db.flush()
        return len(items)

    # ─── Queries ───────────────────────────────────────────────────────────────

    async def get(self, commitment_id: str, organization_id: str) -> Commitment | None:
        stmt = select(Commitment).where(
            Commitment.id == commitment_id,
            Commitment.organization_id == organization_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()


def _commitment_type_to_task_type(commitment_type: str) -> str:
    """Map commitment type to a WorkItem task_type."""
    _MAP = {
        "CALL_BACK": "CALL_BACK",
        "SEND_DOCUMENT": "DOCUMENT_REQUEST",
        "SEND_BROCHURE": "SEND_MESSAGE",
        "VISIT": "SITE_VISIT_CONFIRMATION",
        "APPOINTMENT": "APPOINTMENT_CONFIRMATION",
        "OTHER": "FOLLOW_UP",
    }
    return _MAP.get(commitment_type, "FOLLOW_UP")
