"""Real synthetic tenant/JWT/SQLite fixture; get_db override only, no auth mock."""
import os
import uuid
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlsplit

import httpx
import jwt
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DB_URL=os.environ.get('DATABASE_URL','')
POSTGRES=(os.environ.get('V6_LOCAL_POSTGRES_ALLOWED')=='1' and urlsplit(DB_URL).hostname=='127.0.0.1'
          and urlsplit(DB_URL).path=='/wefylabs_v6')
if os.environ.get('ENV') != 'testing' or not (DB_URL=='sqlite+aiosqlite:///:memory:' or POSTGRES):
    raise RuntimeError('Use scripts/launch/run_tests.py in the isolated synthetic environment')

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models.broker import Broker
from app.models.inventory_models import ProjectPriceBook, RealEstateProject
from app.models.organization import Organization, OrganizationMember
from app.models.property_models import PropertyListing


async def approve_decision(db, decision, actor_id):
    """Create a real persisted human review for an otherwise synthetic fixture."""
    from app.modules.sales_action.approval_store import ApprovalStore
    store = ApprovalStore(db)
    await store.propose(decision, actor_id)
    await db.commit()
    return await store.approve(decision.organization_id, decision.lead_id, decision.action_id, actor_id)


class TenantFixture:
    def __init__(self, transactional=True, separate_organizations=False):
        self.transactional = transactional
        self.separate_organizations = separate_organizations

    async def setup(self):
        self.engine = create_async_engine(DB_URL)
        if not POSTGRES:
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        if POSTGRES and self.transactional:
            self.connection = await self.engine.connect()
            self.transaction = await self.connection.begin()
            self.db = AsyncSession(bind=self.connection, join_transaction_mode='create_savepoint', expire_on_commit=False)
        else:
            self.db = async_sessionmaker(self.engine, expire_on_commit=False)()
        self.a, self.b = uuid.uuid4(), uuid.uuid4()
        self.org_a, self.org_b = (uuid.uuid4(),uuid.uuid4()) if self.separate_organizations else (self.a,self.b)
        self.project_b, self.book_b = uuid.uuid4(), uuid.uuid4()
        self.properties = [uuid.uuid4(), uuid.uuid4()]
        self.db.add_all([Organization(id=self.org_a,name='Synthetic A',slug=f'a-{self.org_a}'),
                         Organization(id=self.org_b,name='Synthetic B',slug=f'b-{self.org_b}'),
                         Broker(id=self.a,name='Synthetic A',email=f'a-{self.a}@example.invalid'),
                         Broker(id=self.b,name='Synthetic B',email=f'b-{self.b}@example.invalid')])
        await self.db.flush()
        self.db.add_all([OrganizationMember(organization_id=self.org_a,broker_id=self.a,role='owner'),
                         OrganizationMember(organization_id=self.org_b,broker_id=self.b,role='owner')])
        self.db.add(RealEstateProject(id=self.project_b,organization_id=self.org_b,broker_id=self.b,
                                     project_code='B-PRIVATE',project_name='Synthetic B private project'))
        self.db.add(ProjectPriceBook(id=self.book_b,organization_id=self.org_b,project_id=self.project_b,
                                     version=1,title='B private prices',effective_from=date.today()))
        for pid in self.properties:
            self.db.add(PropertyListing(id=pid,organization_id=self.org_b,broker_id=self.b,title='Synthetic B private listing',
                                        description='Synthetic',price=100,area_value=800,currency_code='INR'))
        await self.db.commit()

        async def local_db():
            yield self.db

        app.dependency_overrides[get_db] = local_db
        now = datetime.now(UTC)
        token = jwt.encode({'sub':str(self.a),'iat':now,'exp':now+timedelta(minutes=10),'auth_version':0},
                           settings.SUPABASE_JWT_SECRET,algorithm='HS256')
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://v6.local',
                                        headers={'Authorization':f'Bearer {token}'})

    async def teardown(self):
        app.dependency_overrides.clear()
        if getattr(self, 'client', None) is not None:
            await self.client.aclose()
        if getattr(self, 'db', None) is not None:
            await self.db.close()
        if getattr(self, 'transaction', None) is not None:
            await self.transaction.rollback()
            await self.connection.close()
        if getattr(self, 'engine', None) is not None:
            await self.engine.dispose()
