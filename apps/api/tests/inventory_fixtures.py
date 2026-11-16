"""Persist positive inventory-test parents; production authorization stays enabled."""
import uuid

from app.models.broker import Broker
from app.models.deal_models import Deal
from app.models.inventory_models import RealEstateProject
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember


async def inventory_context(db, organization_id, broker_id, project_id=None, deal_id=None):
    await db.flush()
    if await db.get(Organization, organization_id) is None:
        db.add(Organization(id=organization_id, name='Synthetic inventory', slug=f'inventory-{organization_id}'))
    if await db.get(Broker, broker_id) is None:
        db.add(Broker(id=broker_id, name='Synthetic inventory actor', email=f'{broker_id}@example.invalid'))
    await db.flush()
    if await db.get(OrganizationMember, (organization_id, broker_id)) is None:
        db.add(OrganizationMember(organization_id=organization_id, broker_id=broker_id, role='owner'))
    if project_id and await db.get(RealEstateProject, project_id) is None:
        db.add(RealEstateProject(id=project_id, organization_id=organization_id, broker_id=broker_id,
            project_name='Synthetic inventory project', project_code=f'SYNTH-{uuid.uuid4().hex[:12]}'))
    if deal_id and await db.get(Deal, deal_id) is None:
        lead=Lead(organization_id=organization_id, broker_id=broker_id, phone='+19995550199')
        db.add(lead)
        await db.flush()
        db.add(Deal(id=deal_id, organization_id=organization_id, broker_id=broker_id, lead_id=lead.id,
            deal_reference=f'SYNTH-{uuid.uuid4().hex[:12]}', deal_title='Synthetic inventory deal'))
    await db.flush()
