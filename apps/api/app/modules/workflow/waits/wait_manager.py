"""
Durable Wait State & Timer Management Engine
============================================
Manages durable pauses for workflow instances waiting for durations, specific dates,
or asynchronous domain events (e.g. CustomerResponse, PropertyViewed).
"""

import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, update

from app.models.workflow_models import (
    WorkflowWaitState,
    WorkflowInstance,
    WorkflowDefinition,
)
from app.models.organization import Organization
from app.infrastructure.tenancy.scope import (
    require_organization_id,
    TenantIsolationError,
)

logger = logging.getLogger(__name__)


class WaitManager:
    """
    Creates and resolves durable wait records.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_wait_state(
        self,
        instance_id: str,
        node_id: str,
        wait_type: str,  # DURATION | DATE | EVENT_WAIT
        duration_minutes: Optional[int] = None,
        deadline_utc: Optional[datetime] = None,
        expected_event: Optional[str] = None,
    ) -> WorkflowWaitState:
        """
        Creates a persisted wait record and transitions WorkflowInstance status to 'WAITING'.
        """
        now = datetime.now(timezone.utc)
        wait_type = wait_type.strip().upper()
        if wait_type not in {"DURATION", "DATE", "EVENT_WAIT"}:
            raise ValueError("Unsupported workflow wait type.")
        if wait_type == "EVENT_WAIT" and (
            not expected_event or not expected_event.strip()
        ):
            raise ValueError("Event wait requires an expected event.")
        if wait_type == "DURATION":
            if (
                isinstance(duration_minutes, bool)
                or not isinstance(duration_minutes, int)
                or not 1 <= duration_minutes <= 43200
            ):
                raise ValueError("Workflow duration must be 1 to 43200 minutes.")
            resume_time = now + timedelta(minutes=duration_minutes)
        elif deadline_utc:
            if deadline_utc.tzinfo is None or deadline_utc.utcoffset() is None:
                raise ValueError("Workflow deadline must include a timezone.")
            resume_time = deadline_utc
        elif wait_type == "DATE":
            raise ValueError("Date wait requires an explicit deadline.")
        else:
            resume_time = now + timedelta(hours=24)
        instance = await self.db.scalar(
            select(WorkflowInstance)
            .join(WorkflowDefinition)
            .where(
                WorkflowInstance.id == instance_id,
                WorkflowDefinition.organization_id == WorkflowInstance.organization_id,
            )
            .with_for_update(of=WorkflowInstance)
            .execution_options(populate_existing=True)
        )
        if instance is None or instance.status not in {"RUNNING", "WAITING"}:
            raise ValueError("Workflow instance is unavailable for a wait.")
        org_uuid = require_organization_id(instance.organization_id)
        if (
            await self.db.scalar(
                select(Organization.id).where(
                    Organization.id == org_uuid, Organization.deleted_at.is_(None)
                )
            )
            is None
        ):
            raise ValueError("Workflow organization is unavailable.")
        existing = await self.db.scalar(
            select(WorkflowWaitState).where(
                WorkflowWaitState.workflow_instance_id == instance_id,
                WorkflowWaitState.node_id == node_id,
                WorkflowWaitState.is_resumed.is_(False),
            )
        )
        if existing is not None:
            return existing

        wait_state = WorkflowWaitState(
            id=str(uuid.uuid4()),
            workflow_instance_id=instance_id,
            node_id=node_id,
            wait_type=wait_type,
            expected_event=expected_event,
            resume_deadline_utc=resume_time,
            is_resumed=False,
        )
        self.db.add(wait_state)

        instance.status = "WAITING"
        instance.current_node_id = node_id
        await self.db.commit()
        await self.db.refresh(wait_state)
        logger.info(
            f"[WAIT_MANAGER] WorkflowInstance {instance_id} paused at node {node_id} (Resume at {resume_time.isoformat()})."
        )
        return wait_state

    async def resolve_due_waits(
        self, organization_id: Optional[str] = None
    ) -> List[WorkflowWaitState]:
        """
        Queries all expired timer wait records and marks them as resumed.
        """
        now = datetime.now(timezone.utc)
        stmt = (
            select(WorkflowWaitState, WorkflowInstance)
            .join(WorkflowInstance)
            .join(WorkflowDefinition)
            .where(
                and_(
                    WorkflowWaitState.is_resumed.is_(False),
                    WorkflowWaitState.resume_deadline_utc <= now,
                    WorkflowWaitState.wait_type.in_(["DURATION", "DATE"]),
                    WorkflowInstance.status == "WAITING",
                    WorkflowInstance.current_node_id == WorkflowWaitState.node_id,
                    WorkflowDefinition.organization_id
                    == WorkflowInstance.organization_id,
                )
            )
            .order_by(WorkflowWaitState.resume_deadline_utc, WorkflowWaitState.id)
            .limit(100)
            .with_for_update(of=WorkflowInstance, skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if organization_id is not None:
            stmt = stmt.where(
                WorkflowInstance.organization_id
                == str(require_organization_id(organization_id))
            )
        res = await self.db.execute(stmt)
        due_waits = []

        for w, instance in res.all():
            try:
                org_uuid = require_organization_id(instance.organization_id)
            except TenantIsolationError:
                continue
            if (
                await self.db.scalar(
                    select(Organization.id).where(
                        Organization.id == org_uuid, Organization.deleted_at.is_(None)
                    )
                )
                is None
            ):
                continue
            w.is_resumed = True
            w.resumed_at = now
            instance.status = "RUNNING"
            due_waits.append(w)

        if due_waits:
            await self.db.commit()
            logger.info(
                f"[WAIT_MANAGER] Resumed {len(due_waits)} due workflow wait state(s)."
            )
        return due_waits
