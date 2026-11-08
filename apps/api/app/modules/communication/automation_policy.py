"""Current persisted policy checks shared by scheduling and provider dispatch."""

import uuid

from app.models.communication_models import ConversationControl, OmnichannelConversation
from app.models.follow_up_models import FollowUpPolicy
from app.models.lead import Lead
from app.modules.communication.channels import Channel
from app.modules.sales_action.guards.consent_guard import ConsentGuard
from app.modules.sales_action.guards.fatigue_guard import FatigueGuard
from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard
from sqlalchemy import or_, select


async def validate_automated_contact(
    db, lead_id, organization_id, channel, broker_id=None
):
    """Return current lead and allowed time; raise on unsafe or foreign state.

    No transaction commit occurs here: the caller retains its execution lease.
    """
    try:
        lead_pk, org_pk = uuid.UUID(str(lead_id)), uuid.UUID(str(organization_id))
    except ValueError:
        raise ValueError("Follow-up parent identifiers are invalid.") from None
    lead = await db.scalar(
        select(Lead)
        .where(
            Lead.id == lead_pk,
            Lead.organization_id == org_pk,
            Lead.deleted_at.is_(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if lead is None:
        raise ValueError("Lead is not available in this organization.")
    if broker_id is not None and str(lead.broker_id) != str(broker_id):
        raise ValueError("Follow-up lead owner does not match execution.")
    states = {(lead.status or "").upper(), (lead.pipeline_stage or "").upper()}
    if states.intersection(
        {
            "CONVERTED",
            "LOST",
            "CLOSED",
            "WON",
            "CLOSED_WON",
            "CLOSED_LOST",
            "ARCHIVED",
            "DO_NOT_CONTACT",
            "HUMAN_HANDOFF",
            "PAUSED",
        }
    ):
        raise ValueError("Follow-up blocked by current lead lifecycle state.")
    controlled = await db.scalar(
        select(OmnichannelConversation.id)
        .outerjoin(
            ConversationControl,
            ConversationControl.conversation_id == OmnichannelConversation.id,
        )
        .where(
            OmnichannelConversation.organization_id == str(organization_id),
            OmnichannelConversation.lead_id == str(lead.id),
            OmnichannelConversation.status == "active",
            or_(
                OmnichannelConversation.control_mode.in_(["human", "paused"]),
                ConversationControl.control_mode.in_(["human", "paused"]),
            ),
        )
        .limit(1)
    )
    if controlled:
        raise ValueError("Follow-up blocked by current conversation ownership.")
    canonical = Channel.normalize(channel)
    permitted, _, reason = await ConsentGuard(db).evaluate_consent(
        str(lead.id), str(organization_id), canonical
    )
    if not permitted:
        raise ValueError(reason or "Follow-up consent is not available.")
    policy = await db.scalar(
        select(FollowUpPolicy).where(
            FollowUpPolicy.organization_id == str(organization_id)
        )
    )
    if policy and canonical is not Channel.WEB and canonical not in {
        Channel.normalize(value) for value in policy.allowed_channels
    }:
        raise ValueError("Follow-up channel is not allowed by organization policy.")
    permitted, next_time, _, _ = QuietHoursGuard.evaluate_timing(
        lead=lead, policy=policy
    )
    if permitted:
        blocked, _, reason, _ = await FatigueGuard(db).evaluate_fatigue(
            str(lead.id), str(organization_id), policy
        )
        if blocked:
            raise ValueError(reason or "Follow-up blocked by contact frequency policy.")
    return lead, permitted, next_time
