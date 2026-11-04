"""Exact-local PostgreSQL proof: foreign attribution parents cannot enter intake."""
import uuid

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.database import Base
from app.infrastructure.events.event_bus import event_bus
from app.infrastructure.tenancy.scope import TenantIsolationError
from app.models.acquisition_models import LeadAcquisitionEvent, LeadCampaign, LeadSource
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember
from app.models.outbox_models import OutboxEvent
from app.models.property_models import PropertyListing
from app.modules.lead_acquisition.dto.acquisition_dto import CanonicalLeadIntakeDTO
from app.modules.lead_acquisition.services.universal_intake_service import UniversalIntakeService
from tests.master_native_fixture import is_master_postgres_fixture
from tests.test_master_commitment_integrity import fixture


@pytest.mark.asyncio
@pytest.mark.parametrize('parent', ['source_id', 'campaign_id', 'property_id', 'campaign_foreign_source'])
async def test_native_foreign_parent_rejected_before_lead_or_acquisition_event(monkeypatch, parent):
    if not is_master_postgres_fixture(make_url(settings.DATABASE_URL)):
        pytest.skip('Requires exact isolated local PostgreSQL fixture')
    monkeypatch.setattr(event_bus, '_handlers', {})
    monkeypatch.setattr(event_bus, '_wildcard_handlers', [])
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    tenants, brokers = [], []
    try:
        async with factory() as db:
            org, broker, _, _ = await fixture(db)
            tenants.append(org.id); brokers.append(broker.id)
            other, other_broker, _, _ = await fixture(db)
            tenants.append(other.id); brokers.append(other_broker.id)
            member = await db.get(OrganizationMember, (org.id, broker.id))
            member.role = 'owner'
            db.add(OrganizationMember(organization_id=other.id, broker_id=broker.id, role='agent'))
            source = LeadSource(organization_id=str(other.id), name='Synthetic foreign source', channel='WEBSITE')
            db.add(source)
            await db.flush()
            campaign = LeadCampaign(organization_id=str(other.id), name='Synthetic foreign campaign', source_id=source.id)
            mismatched_campaign = LeadCampaign(organization_id=str(org.id), name='Synthetic mismatched campaign', source_id=source.id)
            prop = PropertyListing(organization_id=other.id, broker_id=broker.id, title='Synthetic foreign listing',
                                   description='Synthetic parent-scope fixture', price=1000000, currency_code='INR', area_value=1000)
            db.add_all([campaign, mismatched_campaign, prop])
            await db.commit()
            ids = {'source_id': source.id, 'campaign_id': campaign.id, 'property_id': str(prop.id), 'campaign_foreign_source': mismatched_campaign.id}
            submitted_parent = 'campaign_id' if parent == 'campaign_foreign_source' else parent
            org_id, actor_id = org.id, broker.id
            baseline = await db.scalar(select(func.count()).select_from(Lead).where(Lead.organization_id == org_id))
            with pytest.raises(TenantIsolationError) as denied:
                await UniversalIntakeService(db).ingest_lead(str(org_id), CanonicalLeadIntakeDTO(
                    source_type='API', phone='+971501234596', idempotency_key=uuid.uuid4().hex, **{submitted_parent: ids[parent]},
                ), actor_id=str(actor_id))
            assert denied.value.status_code == 403
            await db.rollback()
        async with factory() as independent:
            assert await independent.scalar(select(func.count()).select_from(Lead).where(Lead.organization_id == org_id)) == baseline
            assert await independent.scalar(select(func.count()).select_from(LeadAcquisitionEvent).where(LeadAcquisitionEvent.organization_id == str(org_id))) == 0
    finally:
        if tenants:
            async with factory() as cleanup:
                for org_id in tenants:
                    for table in reversed(Base.metadata.sorted_tables):
                        if 'organization_id' in table.c:
                            quoted = '"' + table.name.replace('"', '""') + '"'
                            await cleanup.execute(text(f'DELETE FROM public.{quoted} WHERE organization_id::text=:org'), {'org': str(org_id)})
                    await cleanup.execute(delete(OutboxEvent).where(OutboxEvent.tenant_id == str(org_id)))
                    await cleanup.execute(delete(Organization).where(Organization.id == org_id))
                for broker_id in brokers:
                    await cleanup.execute(delete(Broker).where(Broker.id == broker_id))
                await cleanup.commit()
        await engine.dispose()
