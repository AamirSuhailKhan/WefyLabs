"""Native public HTTP validation, exact whole-unit storage and valid parent IDs."""
import uuid

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.database import Base, get_db
from app.infrastructure.events.event_bus import event_bus
from app.models.acquisition_models import LeadAcquisitionEvent, LeadCampaign, LeadSource
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.organization import Organization
from app.models.outbox_models import OutboxEvent
from app.models.property_models import PropertyListing
from app.modules.lead_acquisition.controller.public_capture_controller import router
from app.modules.lead_acquisition.dto.acquisition_dto import CanonicalLeadIntakeDTO
from app.modules.lead_acquisition.services.universal_intake_service import UniversalIntakeService
from tests.master_native_fixture import is_master_postgres_fixture
from tests.test_master_commitment_integrity import fixture


@pytest.mark.asyncio
async def test_native_budget_http_validation_precision_and_valid_parent_references(monkeypatch):
    if not is_master_postgres_fixture(make_url(settings.DATABASE_URL)):
        pytest.skip('Requires exact isolated local PostgreSQL fixture')
    monkeypatch.setattr(event_bus, '_handlers', {})
    monkeypatch.setattr(event_bus, '_wildcard_handlers', [])
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    org_id = broker_id = None
    try:
        async with factory() as db:
            org, broker, _, _ = await fixture(db)
            org_id, broker_id = org.id, broker.id
            token = uuid.uuid4().hex
            source = LeadSource(id='budget-' + uuid.uuid4().hex[:24], organization_id=str(org_id),
                                name='Synthetic budget source', channel='WEBSITE', webhook_url_token=token, is_active=True)
            db.add(source)
            await db.flush()
            campaign = LeadCampaign(id='campaign-' + uuid.uuid4().hex[:22], organization_id=str(org_id),
                                    name='Synthetic own campaign', source_id=source.id)
            prop = PropertyListing(organization_id=org_id, broker_id=broker_id, title='Synthetic own budget listing',
                                   description='Synthetic parent fixture', price=1000000, currency_code='INR', area_value=1000)
            db.add_all([campaign, prop])
            await db.commit()
            source_id, campaign_id, property_id = source.id, campaign.id, prop.id
        app = FastAPI()
        app.include_router(router)

        async def database():
            async with factory() as db:
                yield db

        app.dependency_overrides[get_db] = database
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://synthetic.local') as client:
            for values in [
                {'budget': '-500000'}, {'budget': True}, {'budget': '1e3'}, {'budget': 'garbage500000'},
                {'budget': 'NaN'}, {'budget': 'Infinity'}, {'budget': 2**63}, {'budget': '$500k'},
                {'budget': 'AED2.5M', 'currency': 'INR'}, {'budget_min': 2000000, 'budget_max': 1000000},
            ]:
                denied = await client.post(f'/api/v1/public/lead-capture/{token}', json={'phone': '+971501234597', **values})
                assert denied.status_code == 422, denied.text
            async with factory() as independent:
                assert await independent.scalar(select(func.count()).select_from(LeadAcquisitionEvent).where(LeadAcquisitionEvent.organization_id == str(org_id))) == 0
            expected = [
                ({'budget': 'AED2.5M'}, 2500000, 2500000, 'AED'),
                ({'budget': 5000000, 'budget_min': 0, 'currency': 'INR'}, 0, 5000000, 'INR'),
                ({'budget': '9,007,199,254,740,993', 'currency': 'INR'}, 9007199254740993, 9007199254740993, 'INR'),
            ]
            for index, (values, minimum, maximum, currency) in enumerate(expected):
                accepted = await client.post(f'/api/v1/public/lead-capture/{token}', json={
                    'phone': f'+97150123460{index}', 'campaign_id': campaign_id, **values,
                })
                assert accepted.status_code == 200, accepted.text
                async with factory() as independent:
                    saved = await independent.get(Lead, uuid.UUID(accepted.json()['data']['lead_id']))
                    assert (saved.budget_min, saved.budget_max, saved.budget_currency) == (minimum, maximum, currency)
                    stored_type = await independent.scalar(text('SELECT pg_typeof(budget_max)::text FROM leads WHERE id::text=:lead'), {'lead': str(saved.id)})
                    assert stored_type == 'bigint'
        async with factory() as db:
            accepted = await UniversalIntakeService(db).ingest_lead(str(org_id), CanonicalLeadIntakeDTO(
                source_type='API', phone='+971501234608', source_id=source_id, campaign_id=campaign_id,
                property_id=str(property_id), budget_max=2000000,
            ), actor_id=str(broker_id))
            await db.commit()
            assert accepted.is_new_lead
        async with factory() as independent:
            assert await independent.scalar(select(func.count()).select_from(LeadAcquisitionEvent).where(LeadAcquisitionEvent.organization_id == str(org_id))) == 4
    finally:
        if org_id:
            async with factory() as cleanup:
                for table in reversed(Base.metadata.sorted_tables):
                    if 'organization_id' in table.c:
                        quoted = '"' + table.name.replace('"', '""') + '"'
                        await cleanup.execute(text(f'DELETE FROM public.{quoted} WHERE organization_id::text=:org'), {'org': str(org_id)})
                await cleanup.execute(delete(OutboxEvent).where(OutboxEvent.tenant_id == str(org_id)))
                await cleanup.execute(delete(Organization).where(Organization.id == org_id))
                await cleanup.execute(delete(Broker).where(Broker.id == broker_id))
                await cleanup.commit()
        await engine.dispose()
