"""Server-derived query scope for organization records and legacy owner-only rows."""
import uuid

from sqlalchemy import and_, or_


def tenant_owned(model, organization_id, broker_id):
    """NULL workspace is usable only in its owner's coalesced personal namespace."""
    if not organization_id or not broker_id:
        raise ValueError('Tenant context is required')

    def typed(column, value):
        return uuid.UUID(str(value)) if column.type.python_type is uuid.UUID else str(value)

    organization = model.organization_id
    broker = model.broker_id
    if str(organization_id).lower() != str(broker_id).lower():
        return organization == typed(organization, organization_id)
    return or_(organization == typed(organization, organization_id),
               and_(organization.is_(None), broker == typed(broker, broker_id)))
