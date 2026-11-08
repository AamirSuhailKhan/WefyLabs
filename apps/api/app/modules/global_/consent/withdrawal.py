"""Persist withdrawal before any reply/AI work, serialized against dispatch."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update

from app.models.communication_models import ChannelMessage, OutboundQueue
from app.models.follow_up_models import CommunicationConsent
from app.models.global_models import ConsentRecord
from app.models.lead import Lead


async def suppress_contact(db, lead_id, organization_id):
    lead_pk, org_pk = uuid.UUID(str(lead_id)), uuid.UUID(str(organization_id))
    lead = await db.scalar(select(Lead).where(Lead.id == lead_pk, Lead.organization_id == org_pk)
                           .with_for_update().execution_options(populate_existing=True))
    if lead is None:
        raise ValueError("Withdrawal parent is unavailable.")
    now = datetime.now(timezone.utc)
    lead.pipeline_stage = "do_not_contact"
    records = (await db.execute(select(CommunicationConsent).where(
        CommunicationConsent.lead_id == str(lead_pk), CommunicationConsent.organization_id == str(org_pk),
    ))).scalars().all()
    for record in records:
        record.status = "OPTED_OUT"
        record.withdrawn_timestamp = now
    if not any(row.channel == "ALL" and row.purpose == "ALL" for row in records):
        db.add(CommunicationConsent(lead_id=str(lead_pk), organization_id=str(org_pk), channel="ALL",
            purpose="ALL", status="OPTED_OUT", source="CUSTOMER_REQUEST", withdrawn_timestamp=now))
    await db.execute(update(ConsentRecord).where(ConsentRecord.lead_id == lead_pk,
        ConsentRecord.organization_id == org_pk).values(status="WITHDRAWN", withdrawn_at=now))
    message_ids = select(ChannelMessage.id).where(ChannelMessage.lead_id == str(lead_pk),
        ChannelMessage.organization_id == str(org_pk), ChannelMessage.direction == "outbound")
    await db.execute(update(OutboundQueue).where(OutboundQueue.organization_id == str(org_pk),
        OutboundQueue.message_id.in_(message_ids), OutboundQueue.status.in_(["pending", "retry", "processing"]))
        .values(status="failed", last_error="CUSTOMER_WITHDRAWAL"))
    await db.execute(update(ChannelMessage).where(ChannelMessage.id.in_(message_ids),
        ChannelMessage.delivery_status.in_(["queued", "sending"]))
        .values(delivery_status="blocked", failure_reason="CUSTOMER_WITHDRAWAL"))
    await db.flush()
