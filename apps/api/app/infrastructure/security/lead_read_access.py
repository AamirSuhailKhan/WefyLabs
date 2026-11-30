"""Current workspace and assigned-contact read access shared by read models."""
import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.security.tenant_scope import tenant_owned
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember


def denied(status: int, message: str) -> HTTPException:
    return HTTPException(status, message, headers={"Cache-Control": "no-store"})


def identifier(value) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise denied(403, "Current workspace and actor context required") from None


def organization_filter(model, organization_id):
    column = model.organization_id
    org_id = identifier(organization_id)
    return column == (org_id if column.type.python_type is uuid.UUID else str(org_id))


async def require_workspace(db: AsyncSession, organization_id, actor_id):
    """Require the current actor and membership, including direct service calls."""
    org_id, actor = identifier(organization_id), identifier(actor_id)
    role = await db.scalar(
        select(OrganizationMember.role)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .join(Broker, Broker.id == OrganizationMember.broker_id)
        .where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.broker_id == actor,
            Organization.deleted_at.is_(None),
            Broker.onboarding_status != "SUSPENDED",
        )
        .with_for_update(read=True, of=[OrganizationMember, Organization, Broker])
    )
    if not role or role.lower() not in {"owner", "admin", "manager", "agent"}:
        raise denied(403, "Current workspace membership required")
    return org_id, actor, role.lower()


async def require_lead(db: AsyncSession, lead_id, organization_id, actor_id) -> Lead:
    """Hold current membership, workspace, actor and lead locks through the read."""
    org_id, actor, role = await require_workspace(db, organization_id, actor_id)
    try:
        lead_uuid = uuid.UUID(str(lead_id))
    except (ValueError, TypeError, AttributeError):
        raise denied(404, "Contact unavailable") from None
    lead = await db.scalar(
        select(Lead)
        .where(Lead.id == lead_uuid, Lead.deleted_at.is_(None), tenant_owned(Lead, org_id, actor))
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )
    if lead is None:
        raise denied(404, "Contact unavailable")
    if role == "agent" and lead.broker_id != actor:
        raise denied(403, "Contact unavailable for this assignment")
    return lead
