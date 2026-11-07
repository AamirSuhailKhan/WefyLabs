"""Real synthetic tenant/JWT/SQLite fixture; get_db override only, no auth mock."""
import os
import uuid
from datetime import UTC, date, datetime, timedelta

import httpx
import jwt
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

if os.environ.get('ENV') != 'testing' or os.environ.get('DATABASE_URL') != 'sqlite+aiosqlite:///:memory:':
    raise RuntimeError('Use scripts/launch/run_tests.py in the isolated synthetic environment')

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models.broker import Broker
from app.models.inventory_models import ProjectPriceBook, RealEstateProject
from app.models.organization import Organization
from app.models.property_models import PropertyListing


class TenantFixture:
    async def setup(self):
        self.engine = create_async_engine('sqlite+aiosqlite:///:memory:')
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.db = async_sessionmaker(self.engine, expire_on_commit=False)()
        self.a, self.b = uuid.uuid4(), uuid.uuid4()
        self.project_b, self.book_b = uuid.uuid4(), uuid.uuid4()
        self.properties = [uuid.uuid4(), uuid.uuid4()]
        self.db.add_all([Organization(id=self.a,name='Synthetic A',slug=f'a-{self.a}'),
                         Organization(id=self.b,name='Synthetic B',slug=f'b-{self.b}'),
                         Broker(id=self.a,name='Synthetic A',email='a@example.invalid'),
                         Broker(id=self.b,name='Synthetic B',email='b@example.invalid')])
        await self.db.flush()
        self.db.add(RealEstateProject(id=self.project_b,organization_id=self.b,broker_id=self.b,
                                     project_code='B-PRIVATE',project_name='Synthetic B private project'))
        self.db.add(ProjectPriceBook(id=self.book_b,organization_id=self.b,project_id=self.project_b,
                                     version=1,title='B private prices',effective_from=date.today()))
        for pid in self.properties:
            self.db.add(PropertyListing(id=pid,organization_id=self.b,broker_id=self.b,title='Synthetic B private listing',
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
        await self.client.aclose()
        await self.db.close()
        await self.engine.dispose()
