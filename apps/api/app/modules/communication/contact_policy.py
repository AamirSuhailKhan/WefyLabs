"""Dispatch-time safety shared by human replies and automated messages."""
import uuid

from sqlalchemy import or_, select

from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember
from app.models.broker import Broker
from app.modules.communication.channels.enums import Channel
from app.modules.sales_action.guards.consent_guard import ConsentGuard


async def validate_contact(db, lead_id, organization_id, channel, *, actor_id=None, recipient=None):
    try:
        org_pk, lead_pk = uuid.UUID(str(organization_id)), uuid.UUID(str(lead_id))
    except (TypeError, ValueError):
        raise ValueError("Contact parent identifiers are invalid.") from None
    lead = await db.scalar(select(Lead).where(
        Lead.id == lead_pk, Lead.deleted_at.is_(None),
        or_(Lead.organization_id == org_pk,
            (Lead.organization_id.is_(None) & (Lead.broker_id == org_pk))),
    ).with_for_update().execution_options(populate_existing=True))
    if lead is None:
        raise ValueError("Contact parent is unavailable.")
    actor = uuid.UUID(str(actor_id or lead.broker_id))
    member = await db.scalar(select(OrganizationMember.role).join(Organization,
        Organization.id == OrganizationMember.organization_id).join(Broker,
        Broker.id == OrganizationMember.broker_id).where(
        OrganizationMember.organization_id == org_pk, OrganizationMember.broker_id == actor,
        Organization.deleted_at.is_(None), Broker.onboarding_status != "SUSPENDED",
    ).with_for_update(of=OrganizationMember))
    if member is None or member.lower() not in {'owner','admin','manager','agent'}:
        raise ValueError("Contact actor no longer belongs to this organization.")
    if actor != lead.broker_id and member.lower() not in {"owner", "admin", "manager"}:
        raise ValueError("Contact actor cannot message another agent's contact.")
    if (lead.pipeline_stage or "").upper() in {"DO_NOT_CONTACT", "ARCHIVED"}:
        raise ValueError("Contact is suppressed by current lifecycle state.")
    canonical = Channel.normalize(channel)
    allowed, _, reason = await ConsentGuard(db).evaluate_consent(str(lead.id), str(org_pk), canonical)
    if not allowed:
        raise ValueError(reason or "Contact consent is unavailable.")
    expected = lead.email if canonical is Channel.EMAIL else lead.phone if canonical in (Channel.WHATSAPP, Channel.SMS) else recipient
    if recipient is not None and (not expected or expected != recipient):
        raise ValueError("Recipient does not match the current contact.")
    return lead
