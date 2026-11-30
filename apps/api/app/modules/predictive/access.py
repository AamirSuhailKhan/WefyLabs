"""Compatibility exports for the shared current-contact read boundary."""
from app.infrastructure.security.lead_read_access import (
    denied, identifier, organization_filter, require_lead, require_workspace,
)

__all__ = ['denied', 'identifier', 'organization_filter', 'require_lead', 'require_workspace', 'route_lead_access']


async def route_lead_access(request, db, tenant):
    lead_id = request.path_params.get('lead_id')
    if lead_id is not None:
        await require_lead(db, lead_id, tenant.organization_id, tenant.broker_id)
    else:
        await require_workspace(db, tenant.organization_id, tenant.broker_id)
