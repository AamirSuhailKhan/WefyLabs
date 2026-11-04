import asyncio,json,uuid
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from sqlalchemy.engine import make_url
import app.models
from app.database import Base
from app.config import settings
from app.models.organization import Organization,OrganizationMember
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.memory_models import MemoryRecord
from app.modules.lead_acquisition.dto.acquisition_dto import CanonicalLeadIntakeDTO,UniversalSourceType
from app.modules.lead_acquisition.services.universal_intake_service import UniversalIntakeService
async def main():
    assert settings.ENV=='testing'
    target=make_url(settings.DATABASE_URL)
    assert target.get_backend_name()=='sqlite' and target.database==':memory:'
    engine=create_async_engine('sqlite+aiosqlite:///:memory:')
    try:
        async with engine.begin() as conn: await conn.run_sync(Base.metadata.create_all)
        async with async_sessionmaker(engine,expire_on_commit=False)() as db:
            org=Organization(name='Synthetic authority diagnostic',slug='authority-'+uuid.uuid4().hex)
            broker=Broker(name='Synthetic owner',email=uuid.uuid4().hex+'@example.com')
            db.add_all([org,broker]); await db.flush()
            db.add(OrganizationMember(organization_id=org.id,broker_id=broker.id))
            lead=Lead(organization_id=org.id,broker_id=broker.id,name='Synthetic verified customer',phone='+919876500001',budget_max=1000000,property_type='villa')
            db.add(lead); await db.flush()
            memory=MemoryRecord(organization_id=str(org.id),lead_id=str(lead.id),memory_type='BUDGET',key='budget_max',value_json={'budget_max':1000000,'currency':'INR'},value_text='1000000',source_type='CRM_VERIFIED',confidence=0.92,importance=0.9,status='ACTIVE',version_number=1,is_customer_safe=True)
            db.add(memory); await db.commit()
            before={'budget_max':lead.budget_max,'property_type':lead.property_type,'memory_source':memory.source_type,'memory_budget':memory.value_json['budget_max']}
            result=await UniversalIntakeService(db).ingest_lead(str(org.id),CanonicalLeadIntakeDTO(source_type=UniversalSourceType.WEBSITE,phone=lead.phone,budget_max=300000,property_type='apartment'),actor_id=None)
            await db.refresh(lead); await db.refresh(memory)
            after={'budget_max':lead.budget_max,'property_type':lead.property_type,'memory_source':memory.source_type,'memory_budget':memory.value_json['budget_max']}
            evidence={'synthetic_sqlite_only':True,'anonymous_public_source':True,'same_canonical_lead':result.lead_id==str(lead.id),'before':before,'after':after,'authority_bypass_reproduced':after!=before}
            Path('/verification/master-public-intake-authority-diagnostic.json').write_text(json.dumps(evidence,indent=2))
            print(json.dumps(evidence))
    finally: await engine.dispose()
asyncio.run(main())
