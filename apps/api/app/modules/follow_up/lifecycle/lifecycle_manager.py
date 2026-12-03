"""
Lead Lifecycle State Transition Engine
======================================
Records known lifecycle graph transitions from current persisted parents.
Caller authority and automation/contact policy are separate contracts.
"""

import logging
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import inspect, select

from app.models.lead import Lead
from app.models.organization import Organization

logger = logging.getLogger(__name__)

VALID_LIFECYCLE_STATES = {
    "NEW",
    "CONTACTING",
    "ENGAGING",
    "QUALIFYING",
    "QUALIFIED",
    "RECOMMENDATION_SENT",
    "VIEWING_PENDING",
    "VIEWING_BOOKED",
    "VIEWING_COMPLETED",
    "NEGOTIATION",
    "CONVERTED",
    "NURTURE",
    "REENGAGEMENT",
    "UNRESPONSIVE",
    "LOST",
    "DO_NOT_CONTACT",
    "HUMAN_HANDOFF",
    "CLOSED",
}

TERMINAL_STATES = {"CONVERTED", "LOST", "DO_NOT_CONTACT", "CLOSED"}

# Valid state transition graph
ALLOWED_TRANSITIONS = {
    "NEW": {"CONTACTING", "ENGAGING", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "CONTACTING": {"ENGAGING", "QUALIFYING", "UNRESPONSIVE", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "ENGAGING": {"QUALIFYING", "QUALIFIED", "RECOMMENDATION_SENT", "UNRESPONSIVE", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "QUALIFYING": {"QUALIFIED", "RECOMMENDATION_SENT", "UNRESPONSIVE", "LOST", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "QUALIFIED": {"RECOMMENDATION_SENT", "VIEWING_PENDING", "VIEWING_BOOKED", "UNRESPONSIVE", "LOST", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "RECOMMENDATION_SENT": {"VIEWING_PENDING", "VIEWING_BOOKED", "ENGAGING", "UNRESPONSIVE", "NURTURE", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "VIEWING_PENDING": {"VIEWING_BOOKED", "RECOMMENDATION_SENT", "UNRESPONSIVE", "LOST", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "VIEWING_BOOKED": {"VIEWING_COMPLETED", "VIEWING_PENDING", "LOST", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "VIEWING_COMPLETED": {"NEGOTIATION", "RECOMMENDATION_SENT", "NURTURE", "LOST", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "NEGOTIATION": {"CONVERTED", "LOST", "NURTURE", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "UNRESPONSIVE": {"NURTURE", "REENGAGEMENT", "ENGAGING", "LOST", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "NURTURE": {"REENGAGEMENT", "ENGAGING", "LOST", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "REENGAGEMENT": {"ENGAGING", "QUALIFYING", "NURTURE", "UNRESPONSIVE", "DO_NOT_CONTACT", "HUMAN_HANDOFF"},
    "HUMAN_HANDOFF": {"ENGAGING", "QUALIFYING", "QUALIFIED", "NEGOTIATION", "CONVERTED", "LOST", "DO_NOT_CONTACT", "CLOSED"},
    "CONVERTED": {"CLOSED", "NURTURE"},
    "LOST": {"REENGAGEMENT", "CLOSED"},
    "DO_NOT_CONTACT": set(),
    "CLOSED": set(),
}


class LeadLifecycleManager:
    """
    Evaluates and enforces lifecycle state transitions.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    def can_transition(self, current_state: str, new_state: str) -> bool:
        """Known graph edges only; an unknown self-edge is not authority."""
        if not isinstance(current_state,str) or not isinstance(new_state,str):
            return False
        cur,target=current_state.strip().upper(),new_state.strip().upper()
        if cur not in VALID_LIFECYCLE_STATES or target not in VALID_LIFECYCLE_STATES:
            return False
        return cur==target or target in ALLOWED_TRANSITIONS.get(cur,set())

    async def transition_lead(
        self,
        lead: Lead,
        new_state: str,
        reason: str = "Automated Event"
    ) -> str:
        """Apply a graph edge from the locked, current persisted parent.

        Callers own actor/resource authority. This helper establishes neither
        outbound permission nor automation activation. Pending row edits must be
        resolved by the caller before requesting a lifecycle transition.
        """
        if not isinstance(new_state,str) or new_state.strip().upper() not in VALID_LIFECYCLE_STATES:
            raise ValueError('Lifecycle transition not permitted')
        target=new_state.strip().upper()
        if not isinstance(lead,Lead):
            raise ValueError('Persisted lifecycle parent required')
        state=inspect(lead)
        if (not state.persistent or state.session is not self.db.sync_session
            or self.db.is_modified(lead,include_collections=False)):
            raise ValueError('A clean managed lifecycle parent is required')
        try:
            lead_id=uuid.UUID(str(lead.id))
            org_id=uuid.UUID(str(lead.organization_id))
        except (ValueError,TypeError,AttributeError):
            raise ValueError('Lifecycle parent unavailable') from None
        parent=select(Organization.id).where(Organization.id==org_id,Organization.deleted_at.is_(None))
        row=select(Lead).where(Lead.id==lead_id,Lead.organization_id==org_id,Lead.deleted_at.is_(None))
        # No-op observations do not retain row locks or flush caller work. A
        # real transition locks and rereads both parents before deciding again.
        with self.db.no_autoflush:
            if await self.db.scalar(parent) is None:
                raise ValueError('Lifecycle parent unavailable')
            current=await self.db.scalar(row.execution_options(populate_existing=True))
            if current is None:
                raise ValueError('Lifecycle parent unavailable')
            if not self.can_transition(current.pipeline_stage,target):
                raise ValueError('Lifecycle transition not permitted')
            observed=current.pipeline_stage.strip().upper()
            if observed==target:
                return target
            if await self.db.scalar(parent.with_for_update(read=True)) is None:
                raise ValueError('Lifecycle parent unavailable')
            current=await self.db.scalar(row.with_for_update().execution_options(populate_existing=True))
        if current is None:
            raise ValueError('Lifecycle parent unavailable')
        if not self.can_transition(current.pipeline_stage,target):
            raise ValueError('Lifecycle transition not permitted')
        cur=current.pipeline_stage.strip().upper()
        if cur!=observed:
            raise ValueError('Lifecycle state changed; refresh and retry')
        current.pipeline_stage=target.lower()
        if target=='DO_NOT_CONTACT':
            current.status='lost'
        elif target=='CONVERTED':
            current.status='converted'
        elif target in {'QUALIFIED','RECOMMENDATION_SENT','VIEWING_BOOKED'}:
            current.status='qualified'
        try:
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        await self.db.refresh(current)
        logger.info('[LIFECYCLE] Recorded state changed %s -> %s',cur,target)
        return target
