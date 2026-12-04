"""Current database workspace authority and authenticated workspace discovery."""
from sqlalchemy import func,select

from app.infrastructure.security.lead_read_access import denied,identifier,require_workspace
from app.models.broker import Broker
from app.models.organization import Organization,OrganizationMember


async def current_workspace(db,organization_id,actor_id,*,exclusive=False):
    org_id,actor=identifier(organization_id),identifier(actor_id)
    if exclusive:
        # Importers must not both take SHARE then attempt an exclusive upgrade.
        org=await db.scalar(select(Organization).where(Organization.id==org_id,Organization.deleted_at.is_(None))
            .with_for_update().execution_options(populate_existing=True))
        if org is None:raise denied(403,'Current workspace membership required')
    org_id,actor,role=await require_workspace(db,org_id,actor)
    if not exclusive:
        org=await db.scalar(select(Organization).where(Organization.id==org_id)
            .execution_options(populate_existing=True))
    return org,actor,role


async def list_current_workspaces(db,actor_id,*,page=1,page_size=50):
    actor=identifier(actor_id)
    if type(page) is not int or type(page_size) is not int or not 1<=page<=10000 or not 1<=page_size<=50:
        raise denied(422,'Invalid workspace page')
    current=await db.scalar(select(Broker.id).where(Broker.id==actor,Broker.onboarding_status!='SUSPENDED')
        .with_for_update(read=True))
    if current is None:raise denied(403,'Current actor required')
    rows=(await db.execute(select(Organization.id,Organization.name,OrganizationMember.role)
        .join(OrganizationMember,OrganizationMember.organization_id==Organization.id)
        .where(OrganizationMember.broker_id==actor,Organization.deleted_at.is_(None),
            func.lower(OrganizationMember.role).in_(['owner','admin','manager','agent']))
        .order_by(Organization.name,Organization.id).offset((page-1)*page_size).limit(page_size+1)
        .with_for_update(read=True,of=[Organization,OrganizationMember]))).all()
    return {'items':[{'id':str(row.id),'name':row.name,'role':row.role.upper()} for row in rows[:page_size]],
        'page':page,'page_size':page_size,'has_more':len(rows)>page_size,
        'selection_basis':'CURRENT_ACTIVE_MEMBERSHIP','outreach_permission':'NOT_ESTABLISHED_BY_WORKSPACE_SELECTION'}
