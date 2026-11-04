"""
Build 07 — Canonical WorkItem Service
======================================
Single point of creation, state management, and querying for all work items.

Replaces scattered Task creation across:
  - SlaService (first-contact task)
  - FollowUpOrchestratorService
  - autonomous_loop
  - revenue_autopilot

ALL work item creation goes through this service.

INVARIANTS:
  1. Idempotent: same idempotency_key → returns existing item, not a duplicate.
  2. Type-controlled: only WORK_ITEM_TYPES allowed.
  3. Source-controlled: only WORK_ITEM_SOURCES allowed.
  4. State machine: only valid transitions allowed.
  5. Tenant-isolated: all queries require organization_id.
  6. Audit: every transition is recorded in the reason field.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any

from app.models.broker import Broker
from app.models.crm_models import (
    WORK_ITEM_SOURCES,
    WORK_ITEM_STATUSES,
    WORK_ITEM_TYPES,
    Task,
)
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember

# Sprint 1E — Learning layer wiring (non-blocking, failure-safe)
from app.modules.intelligence.outcome_recorder import OutcomeRecorder
from sqlalchemy import String, and_, cast, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# Allowed status transitions (deterministic state machine)
_ALLOWED_TRANSITIONS: dict[str, set] = {
    "pending": {
        "scheduled",
        "ready",
        "in_progress",
        "completed",
        "cancelled",
        "expired",
    },
    "scheduled": {"ready", "in_progress", "completed", "cancelled", "expired"},
    "ready": {"in_progress", "completed", "cancelled", "expired"},
    "in_progress": {"completed", "skipped", "cancelled", "failed"},
    "completed": set(),
    "skipped": set(),
    "cancelled": set(),
    "failed": {"pending"},  # retry → back to pending
    "expired": set(),
}


def _parse_uuid(val: Any) -> Any | None:
    if val is None:
        return None
    if isinstance(val, uuid.UUID):
        return val
    try:
        return uuid.UUID(str(val))
    except (ValueError, TypeError, AttributeError) as error:
        raise ValueError("Invalid UUID reference") from error


class WorkItemService:
    """
    Canonical WorkItem CRUD and state machine.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    # ─── Creation ──────────────────────────────────────────────────────────────

    async def create(
        self,
        organization_id: str,
        broker_id: str,
        task_type: str,
        source: str,
        title: str,
        lead_id: str | None = None,
        description: str | None = None,
        reason: str | None = None,
        priority: str = "normal",
        due_at: datetime | None = None,
        scheduled_at: datetime | None = None,
        expires_at: datetime | None = None,
        conversation_id: str | None = None,
        identity_id: str | None = None,
        opportunity_id: str | None = None,
        assigned_broker_id: str | None = None,
        assigned_team: str | None = None,
        idempotency_key: str | None = None,
        correlation_id: str | None = None,
        source_event_id: str | None = None,
        source_message_id: str | None = None,
        source_action_id: str | None = None,
        source_workflow_id: str | None = None,
        source_agent_run_id: str | None = None,
    ) -> Task:
        """
        Create or return an existing work item (idempotent by idempotency_key).
        """
        # Validate type + source
        if task_type not in WORK_ITEM_TYPES:
            raise ValueError(
                f"Invalid task_type '{task_type}'. Must be one of {WORK_ITEM_TYPES}"
            )
        if source not in WORK_ITEM_SOURCES:
            raise ValueError(
                f"Invalid source '{source}'. Must be one of {WORK_ITEM_SOURCES}"
            )

        organization_id = str(uuid.UUID(str(organization_id)))
        broker_pk = _parse_uuid(broker_id)
        lead_pk = _parse_uuid(lead_id)
        assigned_pk = _parse_uuid(assigned_broker_id)
        if broker_pk is None:
            raise ValueError("A broker is required")
        if not isinstance(title, str) or not title.strip() or len(title) > 255:
            raise ValueError("Task title must contain between 1 and 255 characters")
        if priority not in {"low", "normal", "high", "urgent"}:
            raise ValueError("Invalid task priority")
        for value in (due_at, scheduled_at, expires_at):
            if value is not None and (
                not isinstance(value, datetime)
                or value.tzinfo is None
                or value.utcoffset() is None
            ):
                raise ValueError("Task timestamps must include a timezone")
        await self._validate_parents(
            organization_id,
            broker_pk,
            lead_pk,
            assigned_pk,
            conversation_id,
            identity_id,
            opportunity_id,
        )

        stored_key = None
        if idempotency_key is not None:
            if (
                not isinstance(idempotency_key, str)
                or not idempotency_key.strip()
                or len(idempotency_key) > 255
            ):
                raise ValueError("Invalid task idempotency key")
            stored_key = (
                "wi:"
                + sha256((organization_id + ":" + idempotency_key).encode()).hexdigest()
            )

        def replay(existing):
            if (
                existing.broker_id != broker_pk
                or existing.lead_id != lead_pk
                or existing.task_type != task_type
                or existing.source != source
                or existing.conversation_id != conversation_id
                or existing.identity_id != identity_id
                or existing.opportunity_id != opportunity_id
                or existing.assigned_broker_id != assigned_pk
            ):
                raise ValueError("Task idempotency key belongs to a different request")
            return existing

        # Idempotency check
        if stored_key:
            existing = await self._find_by_idempotency_key(stored_key, organization_id)
            if existing is None:
                # Preserve replay of preexisting, unscoped keys in this tenant.
                existing = await self._find_by_idempotency_key(
                    idempotency_key, organization_id
                )
            if existing:
                return replay(existing)

        item = Task(
            id=str(uuid.uuid4()),
            organization_id=organization_id,
            broker_id=broker_pk,
            lead_id=lead_pk,
            assigned_broker_id=assigned_pk,
            title=title,
            description=description,
            reason=reason,
            task_type=task_type,
            source=source,
            priority=priority,
            status="pending",
            due_at=due_at,
            scheduled_at=scheduled_at,
            expires_at=expires_at,
            conversation_id=conversation_id,
            identity_id=identity_id,
            opportunity_id=opportunity_id,
            assigned_team=assigned_team,
            idempotency_key=stored_key,
            correlation_id=correlation_id,
            source_event_id=source_event_id,
            source_message_id=source_message_id,
            source_action_id=source_action_id,
            source_workflow_id=source_workflow_id,
            source_agent_run_id=source_agent_run_id,
        )
        try:
            async with self.db.begin_nested():
                self.db.add(item)
                await self.db.flush()
        except IntegrityError:
            if stored_key:
                existing = await self._find_by_idempotency_key(
                    stored_key, organization_id
                )
                if existing is not None:
                    return replay(existing)
            raise

        logger.info(
            f"[WorkItem] Created {task_type}/{source} item {item.id} "
            f"for lead {lead_id} org {organization_id}"
        )
        return item

    # ─── State Machine ─────────────────────────────────────────────────────────

    async def transition(
        self,
        item_id: str,
        new_status: str,
        organization_id: str,
        reason: str | None = None,
    ) -> Task:
        """
        Transition a work item to a new status. Raises on invalid transition.
        """
        if new_status not in WORK_ITEM_STATUSES:
            raise ValueError(f"Unknown status '{new_status}'")

        item = await self.db.scalar(
            select(Task)
            .where(Task.id == item_id, Task.organization_id == organization_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not item:
            raise ValueError(
                f"WorkItem '{item_id}' not found in org '{organization_id}'"
            )

        allowed = _ALLOWED_TRANSITIONS.get(item.status, set())
        if new_status not in allowed:
            raise ValueError(
                f"Invalid transition: {item.status} → {new_status} "
                f"(allowed: {allowed or 'none — terminal state'})"
            )

        now = datetime.now(UTC)
        item.status = new_status
        if new_status == "completed":
            item.completed_at = now
        if new_status == "cancelled":
            item.cancelled_at = now
        if reason:
            item.reason = (
                item.reason or ""
            ) + f"\n[{now.isoformat()}] → {new_status}: {reason}"

        await self.db.flush()

        # ── Sprint 1E: Learning layer wiring ──────────────────────────────────
        if new_status == "completed" and item.lead_id:
            await OutcomeRecorder.record_followup_completed(
                db=self.db,
                org_id=organization_id,
                work_item_id=str(item_id),
                lead_id=str(item.lead_id),
                channel=getattr(item, "channel", None),
                agent_id=str(item.broker_id) if item.broker_id else None,
                completed_at=now,
                response_received=False,
            )

        return item

    # ─── Queries ───────────────────────────────────────────────────────────────

    async def get(self, item_id: str, organization_id: str) -> Task | None:
        stmt = select(Task).where(
            Task.id == item_id,
            Task.organization_id == organization_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_for_lead(
        self,
        lead_id: str,
        organization_id: str,
        statuses: list[str] | None = None,
        task_types: list[str] | None = None,
    ) -> list[Task]:
        conditions = [
            Task.lead_id == uuid.UUID(str(lead_id)),
            Task.organization_id == organization_id,
        ]
        if statuses:
            conditions.append(Task.status.in_(statuses))
        if task_types:
            conditions.append(Task.task_type.in_(task_types))

        stmt = select(Task).where(and_(*conditions)).order_by(Task.due_at.asc())
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_overdue(
        self,
        organization_id: str,
        limit: int = 100,
    ) -> list[Task]:
        """Returns all non-terminal tasks past their due_at."""
        now = datetime.now(UTC)
        stmt = (
            select(Task)
            .where(
                Task.organization_id == organization_id,
                Task.due_at <= now,
                Task.status.in_(["pending", "scheduled", "ready", "in_progress"]),
            )
            .order_by(Task.due_at.asc())
            .limit(limit)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_due_now(
        self,
        organization_id: str,
        limit: int = 100,
        window_minutes: int = 5,
    ) -> list[Task]:
        """Returns tasks due within the next window_minutes."""
        now = datetime.now(UTC)
        window = now + timedelta(minutes=window_minutes)
        stmt = (
            select(Task)
            .where(
                Task.organization_id == organization_id,
                Task.due_at <= window,
                Task.due_at >= now,
                Task.status.in_(["pending", "scheduled", "ready"]),
            )
            .order_by(Task.due_at.asc())
            .limit(limit)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def cancel_pending_for_lead(
        self,
        lead_id: str,
        organization_id: str,
        task_types: list[str] | None = None,
        reason: str = "Cancelled by system",
    ) -> int:
        """
        Cancel all pending/scheduled work items for a lead.
        Used when customer replies (Golden Path 100) or opts out.
        Returns count of cancelled items.
        """
        now = datetime.now(UTC)
        parsed_lid = _parse_uuid(lead_id)
        conditions = [
            Task.lead_id == parsed_lid,
            Task.organization_id == organization_id,
            Task.status.in_(["pending", "scheduled", "ready"]),
        ]
        if task_types:
            conditions.append(Task.task_type.in_(task_types))

        stmt = select(Task).where(and_(*conditions))
        items = list((await self.db.execute(stmt)).scalars().all())

        for item in items:
            item.status = "cancelled"
            item.cancelled_at = now
            item.reason = (
                item.reason or ""
            ) + f"\n[{now.isoformat()}] Auto-cancelled: {reason}"

        if items:
            await self.db.flush()

        logger.info(
            f"[WorkItem] Cancelled {len(items)} pending items for lead {lead_id} "
            f"in org {organization_id}: {reason}"
        )
        return len(items)

    async def get_active_lead_count_without_next_action(
        self, organization_id: str
    ) -> int:
        """
        Revenue continuity invariant: count active leads with no pending/scheduled work item.
        These are leads silently decaying.
        """
        terminal = {
            "converted",
            "closed_won",
            "closed_lost",
            "won",
            "lost",
            "booked",
            "cancelled",
            "archived",
            "disqualified",
        }

        def same_uuid(left, right):
            # Legacy GUID stores hyphens on SQLite while native UUID stores hex.
            # Keep native PostgreSQL equality indexable.
            if self.db.get_bind().dialect.name == "sqlite":
                return func.replace(cast(left, String), "-", "") == func.replace(
                    cast(right, String), "-", ""
                )
            return left == right

        has_action = exists().where(
            same_uuid(Task.lead_id, Lead.id),
            Task.organization_id == organization_id,
            same_uuid(Task.broker_id, Lead.broker_id),
            Task.status.in_(["pending", "scheduled", "ready", "in_progress"]),
            or_(Task.expires_at.is_(None), Task.expires_at > datetime.now(UTC)),
        )
        return int(
            await self.db.scalar(
                select(func.count())
                .select_from(Lead)
                .where(
                    Lead.organization_id == uuid.UUID(organization_id),
                    Lead.deleted_at.is_(None),
                    or_(
                        Lead.status.is_(None), func.lower(Lead.status).notin_(terminal)
                    ),
                    or_(
                        Lead.pipeline_stage.is_(None),
                        func.lower(Lead.pipeline_stage).notin_(terminal),
                    ),
                    ~has_action,
                )
            )
            or 0
        )

    # ─── Private ───────────────────────────────────────────────────────────────

    async def _validate_parents(
        self, org, broker, lead, assigned, conversation, identity, opportunity
    ):
        org_pk = uuid.UUID(org)
        # Lead-first lock ordering matches the commitment service. Membership
        # and parent locks keep revocation/deletion from racing the insert.
        if lead is not None:
            parent = await self.db.scalar(
                select(Lead.id)
                .where(
                    Lead.id == lead,
                    Lead.organization_id == org_pk,
                    Lead.broker_id == broker,
                    Lead.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if parent is None:
                raise ValueError("Lead is unavailable for this organization and broker")
        available = await self.db.scalar(
            select(Organization.id)
            .where(Organization.id == org_pk, Organization.deleted_at.is_(None))
            .with_for_update(read=True)
        )
        if available is None:
            raise ValueError("Organization is unavailable")
        for owner in sorted({broker, assigned} - {None}, key=str):
            member = await self.db.scalar(
                select(OrganizationMember.broker_id)
                .join(Broker, Broker.id == OrganizationMember.broker_id)
                .where(
                    OrganizationMember.organization_id == org_pk,
                    OrganizationMember.broker_id == owner,
                    Broker.onboarding_status != "SUSPENDED",
                )
                .with_for_update(read=True, of=(OrganizationMember, Broker))
            )
            if member is None:
                raise ValueError(
                    "Broker is not an available member of this organization"
                )
        if conversation is not None:
            from app.models.communication_models import OmnichannelConversation

            if (
                lead is None
                or await self.db.scalar(
                    select(OmnichannelConversation.id).where(
                        OmnichannelConversation.id == conversation,
                        OmnichannelConversation.organization_id == org,
                        OmnichannelConversation.lead_id == str(lead),
                    )
                )
                is None
            ):
                raise ValueError("Conversation is unavailable for this lead")
        if identity is not None:
            from app.models.identity_models import Identity, IdentityLink

            query = select(Identity.id).where(
                Identity.id == identity,
                Identity.organization_id == org,
                Identity.is_merged.is_(False),
            )
            if lead is not None:
                query = query.join(
                    IdentityLink, IdentityLink.identity_id == Identity.id
                ).where(
                    IdentityLink.lead_id == str(lead),
                    IdentityLink.organization_id == org,
                    IdentityLink.is_active.is_(True),
                )
            if await self.db.scalar(query.limit(1)) is None:
                raise ValueError("Identity is unavailable for this task")
        if opportunity is not None:
            from app.models.revenue_autopilot_models import RevenueOpportunity

            if (
                lead is None
                or await self.db.scalar(
                    select(RevenueOpportunity.id).where(
                        RevenueOpportunity.id == _parse_uuid(opportunity),
                        RevenueOpportunity.organization_id == org_pk,
                        RevenueOpportunity.broker_id == broker,
                        RevenueOpportunity.lead_id == lead,
                        RevenueOpportunity.deleted_at.is_(None),
                    )
                )
                is None
            ):
                raise ValueError("Opportunity is unavailable for this task")

    async def _find_by_idempotency_key(
        self, key: str, organization_id: str
    ) -> Task | None:
        stmt = select(Task).where(
            Task.idempotency_key == key,
            Task.organization_id == organization_id,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()
