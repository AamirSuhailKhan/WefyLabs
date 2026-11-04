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
import importlib.util,sys
for module_name,filename in [
 ('app.modules.customer_intelligence.service','customer_intelligence_service.py'),
 ('app.modules.lead_acquisition.services.universal_intake_service','universal_intake_service.py')]:
    spec=importlib.util.spec_from_file_location(module_name,'/verification/intake-authority-draft/'+filename)
    module=importlib.util.module_from_spec(spec)
    sys.modules[module_name]=module
    spec.loader.exec_module(module)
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
            cases=[]
            async def run_case(label,source,actor,amount,kind,expected_amount,expected_kind):
                result=await UniversalIntakeService(db).ingest_lead(str(org.id),CanonicalLeadIntakeDTO(source_type=source,phone=lead.phone,budget_max=amount,property_type=kind,idempotency_key=str(uuid.uuid4())),actor_id=actor)
                await db.refresh(lead); await db.refresh(memory)
                snapshot={'budget_max':lead.budget_max,'property_type':lead.property_type,'memory_source':memory.source_type,'memory_budget':memory.value_json['budget_max']}
                assert lead.budget_max==expected_amount and lead.property_type==expected_kind,(label,snapshot)
                assert lead.last_message_at is None
                cases.append({'case':label,'after':snapshot,'identity_outcome':result.identity_outcome})
            await run_case('anonymous_website_preserves_verified_facts',UniversalSourceType.WEBSITE,None,300000,'apartment',1000000,'villa')
            await run_case('authenticated_csv_cannot_override_higher_provenance',UniversalSourceType.CSV,str(broker.id),300000,'apartment',1000000,'villa')
            await run_case('authenticated_owner_can_record_authorized_crm_edit',UniversalSourceType.API,str(broker.id),600000,'apartment',600000,'apartment')
            other=Broker(name='Synthetic other member',email=uuid.uuid4().hex+'@example.com')
            db.add(other); await db.flush(); db.add(OrganizationMember(organization_id=org.id,broker_id=other.id,role='agent')); await db.commit()
            await run_case('ordinary_member_cannot_edit_another_owner',UniversalSourceType.API,str(other.id),900000,'villa',600000,'apartment')
            evidence={'draft_only':True,'synthetic_sqlite_only':True,'before':before,'cases':cases,'public_authority_bypass_blocked':True}
            Path('/verification/master-public-intake-authority-draft-proof.json').write_text(json.dumps(evidence,indent=2))
            print(json.dumps(evidence))
    finally: await engine.dispose()
asyncio.run(main())
