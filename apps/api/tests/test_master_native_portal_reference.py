"""Recorded portal HTTP requests with independent local PostgreSQL readback."""
import uuid

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import delete, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.database import Base, get_db
from app.infrastructure.events.event_bus import event_bus
from app.models.acquisition_models import LeadAcquisitionEvent, LeadSource
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember
from app.models.outbox_models import OutboxEvent
from app.models.property_models import PropertyListing
from app.modules.lead_acquisition.controller.acquisition_controller import router
from tests.master_native_fixture import is_master_postgres_fixture
from tests.test_master_commitment_integrity import fixture


@pytest.mark.asyncio
async def test_native_portal_http_maps_own_listing_and_preserves_unresolved_foreign_reference(monkeypatch):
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
            tenants.append(org.id)
            brokers.append(broker.id)
            other, other_broker, _, _ = await fixture(db)
            tenants.append(other.id)
            brokers.append(other_broker.id)
            db.add(OrganizationMember(organization_id=other.id, broker_id=broker.id, role='agent'))
            token, key = uuid.uuid4().hex, uuid.uuid4().hex
            db.add(LeadSource(organization_id=str(org.id), name='Synthetic recorded portal', channel='WEBHOOK',
                              webhook_url_token=token, configuration={'portal_key': key}, is_active=True))
            own = PropertyListing(organization_id=org.id, broker_id=broker.id, property_code='RECORDED-OWN',
                                  title='Synthetic own portal listing', description='Recorded local HTTP fixture', price=1000000, area_value=1000)
            foreign = PropertyListing(organization_id=other.id, broker_id=broker.id, property_code='RECORDED-FOREIGN',
                                      title='Synthetic foreign portal listing', description='Recorded local HTTP fixture', price=1000000, area_value=1000)
            db.add_all([own, foreign])
            await db.commit()
            org_id, own_id = org.id, own.id

        app = FastAPI()
        app.include_router(router)

        async def database():
            async with factory() as db:
                yield db

        app.dependency_overrides[get_db] = database
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://synthetic.local') as client:
            for index, (reference, expected_id) in enumerate([
                ('RECORDED-OWN', str(own_id)), ('RECORDED-FOREIGN', None), ('RECORDED-UNKNOWN', None),
            ]):
                external_id = uuid.uuid4().hex
                payload = {'enquiry_id': external_id, 'name': 'Synthetic portal inquiry',
                           'phone': f'+97150123461{index}', 'property_id': reference, 'portal_key': key}
                response = await client.post(f'/api/v1/lead-acquisition/webhooks/99acres?token={token}', json=payload)
                assert response.status_code == 200, response.text
                lead_id = response.json()['data']['lead_id']
                async with factory() as independent:
                    lead = await independent.get(Lead, uuid.UUID(lead_id))
                    assert lead.organization_id == org_id
                    event = await independent.scalar(select(LeadAcquisitionEvent).where(
                        LeadAcquisitionEvent.organization_id == str(org_id), LeadAcquisitionEvent.external_id == external_id,
                    ))
                    assert event is not None and event.status == 'processed'
                    outbox = await independent.scalar(select(OutboxEvent).where(
                        OutboxEvent.tenant_id == str(org_id), OutboxEvent.idempotency_key == f'outbox:{event.id}',
                    ))
                    assert outbox is not None
                    assert outbox.payload['property_interest'] == reference
                    assert outbox.payload['property_id'] == expected_id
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
