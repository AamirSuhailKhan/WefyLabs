"""Real personal workspace setup for synthetic legacy qualification fixtures."""
from app.models.organization import Organization,OrganizationMember


async def workspace(db,broker):
    db.add(broker)
    await db.flush()
    if await db.get(Organization,broker.id) is None:
        db.add(Organization(id=broker.id,name='Synthetic qualification workspace',slug='qualification-'+broker.id.hex))
        await db.flush()
    if await db.get(OrganizationMember,(broker.id,broker.id)) is None:
        db.add(OrganizationMember(organization_id=broker.id,broker_id=broker.id,role='owner'))
    await db.flush()
