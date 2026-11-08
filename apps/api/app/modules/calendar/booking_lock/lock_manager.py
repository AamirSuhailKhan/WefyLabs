"""
Distributed Booking Lock & Slot Hold Manager
============================================
Provides 5-minute atomic temporary slot reservations (MeetingHold) to eliminate
double booking and race conditions during external API latency.
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, update
import uuid

from app.models.calendar_models import MeetingHold

logger = logging.getLogger(__name__)

HOLD_DURATION_SECONDS = 300 # 5 minutes

class BookingLockManager:
    """
    Manages temporary booking holds and prevents slot collisions.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def acquire_hold(
        self,
        broker_id: str,
        lead_id: str,
        slot_start_utc: datetime,
        slot_end_utc: datetime
    ) -> Optional[MeetingHold]:
        """
        Attempts to acquire an exclusive 5-minute hold on a broker time slot.
        Returns MeetingHold object if acquired, or None if already held/booked.
        """
        now = datetime.now(timezone.utc)
        if slot_start_utc.tzinfo is None or slot_end_utc.tzinfo is None or slot_end_utc <= slot_start_utc:
            raise ValueError("A valid timezone-aware slot interval is required")
        if getattr(getattr(self.db.bind, "dialect", None), "name", None) == "postgresql":
            from app.models.broker import Broker
            # Serialize the complete overlap-check/insert transaction per broker.
            # A read-before-insert alone is not safe across processes/connections.
            owner = (await self.db.execute(select(Broker.id).where(
                Broker.id == uuid.UUID(str(broker_id))).with_for_update())).scalar_one_or_none()
            if owner is None:
                return None

        # Check for existing active unreleased holds overlapping this slot
        stmt = select(MeetingHold).where(
            and_(
                MeetingHold.broker_id == str(broker_id),
                MeetingHold.is_released == False,
                MeetingHold.expires_at_utc > now,
                MeetingHold.slot_start_utc < slot_end_utc,
                MeetingHold.slot_end_utc > slot_start_utc
            )
        ).limit(1)
        res = await self.db.execute(stmt)
        active_hold = res.scalar_one_or_none()

        if active_hold:
            logger.warning(
                f"[BOOKING_LOCK] Collision: Slot {slot_start_utc.isoformat()} already held by Lead {active_hold.lead_id}."
            )
            return None

        # Check for existing confirmed or active meetings overlapping this slot
        import uuid as _uuid
        b_uuid = None
        if broker_id:
            try:
                b_uuid = _uuid.UUID(str(broker_id))
            except Exception:
                b_uuid = broker_id

        if b_uuid:
            from app.models.calendar_models import Meeting
            stmt_mtg = select(Meeting).where(
                and_(
                    Meeting.broker_id == b_uuid,
                    Meeting.status.in_(["CONFIRMED", "REQUESTED", "HELD"]),
                    Meeting.start_utc < slot_end_utc,
                    Meeting.end_utc > slot_start_utc
                )
            ).limit(1)
            res_mtg = await self.db.execute(stmt_mtg)
            existing_mtg = res_mtg.scalar_one_or_none()
            if existing_mtg:
                logger.warning(
                    f"[BOOKING_LOCK] Collision: Slot {slot_start_utc.isoformat()} already booked by Meeting {existing_mtg.id}."
                )
                return None

        hold = MeetingHold(
            broker_id=broker_id,
            lead_id=lead_id,
            slot_start_utc=slot_start_utc,
            slot_end_utc=slot_end_utc,
            expires_at_utc=now + timedelta(seconds=HOLD_DURATION_SECONDS),
            is_released=False
        )
        self.db.add(hold)
        await self.db.commit()
        await self.db.refresh(hold)
        logger.info(f"[BOOKING_LOCK] Hold acquired (ID: {hold.id}) for Broker {broker_id} until {hold.expires_at_utc.isoformat()}.")
        return hold

    async def release_hold(self, hold_id: str, *, broker_id: str) -> bool:
        """Releases a temporary hold."""
        stmt = (
            update(MeetingHold)
            .where(MeetingHold.id == hold_id, MeetingHold.broker_id == str(broker_id))
            .values(is_released=True)
        )
        res = await self.db.execute(stmt)
        await self.db.commit()
        return res.rowcount > 0
