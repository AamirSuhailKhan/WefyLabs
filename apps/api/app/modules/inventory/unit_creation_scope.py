"""Current actor and locked, tenant-consistent parent graph for unit creation."""
import uuid

from fastapi import HTTPException
from sqlalchemy import select

from app.infrastructure.security.tenant_scope import tenant_owned
from app.models.broker import Broker
from app.models.inventory_models import RealEstateProject,ProjectPhase,ProjectBuilding,ProjectFloor
from app.models.organization import Organization,OrganizationMember
from app.models.property_models import PropertyListing
from app.modules.inventory.unit_amounts import creation_amounts


def identifier(value,name,*,optional=False):
    if value is None and optional:
        return None
    try:
        return uuid.UUID(str(value))
    except (ValueError,TypeError,AttributeError):
        raise HTTPException(422,f'{name} must be a UUID') from None


async def creation_scope(db,organization_id,actor_id,data):
    if not isinstance(data,dict):
        raise HTTPException(422,'Unit data must be an object')
    values=creation_amounts(data)
    organization_id=identifier(organization_id,'organization_id')
    actor_id=identifier(actor_id,'actor_id')
    values['project_id']=identifier(values.get('project_id'),'project_id')
    for name in ['phase_id','building_id','floor_id','property_listing_id']:
        values[name]=identifier(values.get(name),name,optional=True)
    for name,limit in [('unit_number',50),('unit_type',50),('unit_code',100)]:
        value=values.get(name)
        if name=='unit_code' and value is None:
            continue
        if not isinstance(value,str) or not value.strip() or len(value)>limit:
            raise HTTPException(422,f'{name.replace("_"," ").capitalize()} must contain 1 to {limit} characters')

    role=await db.scalar(select(OrganizationMember.role).join(Organization,
        Organization.id==OrganizationMember.organization_id).join(Broker,
        Broker.id==OrganizationMember.broker_id).where(
            OrganizationMember.organization_id==organization_id,OrganizationMember.broker_id==actor_id,
            Organization.deleted_at.is_(None),Broker.onboarding_status!='SUSPENDED',
        ).with_for_update(read=True,of=OrganizationMember))
    if not role or role.lower() not in {'owner','admin','manager','agent'}:
        raise HTTPException(403,'Current inventory write permission required')
    project=await db.scalar(select(RealEstateProject).where(
        RealEstateProject.id==values['project_id'],RealEstateProject.organization_id==organization_id,
        RealEstateProject.deleted_at.is_(None),
    ).with_for_update(key_share=True).execution_options(populate_existing=True))
    if project is None:
        raise HTTPException(404,'Unit project unavailable')
    if role.lower()=='agent' and project.broker_id!=actor_id:
        raise HTTPException(403,'Project is assigned to another agent')

    # Discover the chain without locks, then re-read and lock it in one order:
    # project -> phase -> building -> floor. Never trust a supplied parent ID or
    # the ORM identity map to establish a current relationship.
    phase_id,building_id,floor_id=(values[key] for key in ['phase_id','building_id','floor_id'])
    if floor_id:
        floor=await db.scalar(select(ProjectFloor).where(ProjectFloor.id==floor_id,
            ProjectFloor.organization_id==organization_id).execution_options(populate_existing=True))
        if floor is None:
            raise HTTPException(404,'Unit floor unavailable')
        if building_id is not None and building_id!=floor.building_id:
            raise HTTPException(409,'Unit hierarchy conflicts; reload inventory')
        building_id=floor.building_id
    if building_id:
        building=await db.scalar(select(ProjectBuilding).where(ProjectBuilding.id==building_id,
            ProjectBuilding.organization_id==organization_id,ProjectBuilding.deleted_at.is_(None),
        ).execution_options(populate_existing=True))
        if building is None:
            raise HTTPException(404,'Unit building unavailable')
        if phase_id is not None and phase_id!=building.phase_id:
            raise HTTPException(409,'Unit hierarchy conflicts; reload inventory')
        phase_id=building.phase_id
    if phase_id:
        phase=await db.scalar(select(ProjectPhase).where(ProjectPhase.id==phase_id,
            ProjectPhase.organization_id==organization_id,ProjectPhase.project_id==project.id,
            ProjectPhase.deleted_at.is_(None),
        ).with_for_update(read=True).execution_options(populate_existing=True))
        if phase is None:
            raise HTTPException(404,'Unit phase unavailable')
    if building_id:
        building=await db.scalar(select(ProjectBuilding).where(ProjectBuilding.id==building_id,
            ProjectBuilding.organization_id==organization_id,ProjectBuilding.phase_id==phase_id,
            ProjectBuilding.deleted_at.is_(None),
        ).with_for_update(read=True).execution_options(populate_existing=True))
        if building is None:
            raise HTTPException(409,'Unit hierarchy changed; reload inventory')
    if floor_id:
        floor=await db.scalar(select(ProjectFloor).where(ProjectFloor.id==floor_id,
            ProjectFloor.organization_id==organization_id,ProjectFloor.building_id==building_id,
        ).with_for_update(read=True).execution_options(populate_existing=True))
        if floor is None:
            raise HTTPException(409,'Unit hierarchy changed; reload inventory')
    values.update(phase_id=phase_id,building_id=building_id,floor_id=floor_id)

    if values['property_listing_id']:
        listing=await db.scalar(select(PropertyListing).where(
            PropertyListing.id==values['property_listing_id'],PropertyListing.deleted_at.is_(None),
            tenant_owned(PropertyListing,organization_id,actor_id),
        ).with_for_update(read=True).execution_options(populate_existing=True))
        if listing is None:
            raise HTTPException(404,'Unit listing unavailable')
        if role.lower()=='agent' and listing.broker_id!=actor_id:
            raise HTTPException(403,'Listing is assigned to another agent')
    return values
