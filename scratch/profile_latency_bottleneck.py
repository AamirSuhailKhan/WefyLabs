import asyncio
import os
import sys
import time
import uuid

sys.path.insert(0, os.path.abspath("apps/api"))

from app.config import settings
settings.REDIS_URL = "redis://127.0.0.1:6379/0"
settings.DATABASE_URL = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload

from app.models.broker import Broker
from app.models.organization import OrganizationMember
from app.models.lead import Lead
from app.infrastructure.tenancy.scope import tenant_lead_filter

async def profile_components():
    print("=" * 80)
    print("PROFILING DATABASE & ENDPOINT COMPONENTS UNDER LOCAL ISOLATED POSTGRES")
    print("=" * 80)

    # Test with standard pool (pool_size=20, max_overflow=20)
    engine = create_async_engine(
        settings.DATABASE_URL,
        pool_size=20,
        max_overflow=20,
        pool_pre_ping=True
    )
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    # Get a broker id from db
    async with Session() as session:
        broker = (await session.execute(select(Broker).limit(1))).scalars().first()
        if not broker:
            print("No broker found!")
            return
        broker_id = broker.id
        print(f"Using Broker ID: {broker_id}")

    iterations = 50

    # 1. Profile Broker lookup by PK vs OR
    t0 = time.time()
    async with Session() as session:
        for _ in range(iterations):
            await session.execute(select(Broker).where(Broker.id == broker_id))
    dt_pk = (time.time() - t0) * 1000 / iterations

    t0 = time.time()
    async with Session() as session:
        for _ in range(iterations):
            await session.execute(select(Broker).where((Broker.email == str(broker_id)) | (Broker.id == broker_id)))
    dt_or = (time.time() - t0) * 1000 / iterations

    print(f"1. Broker Lookup: PK seek = {dt_pk:.3f} ms vs OR condition = {dt_or:.3f} ms")

    # 2. Profile resolve_organization_id_for_broker
    t0 = time.time()
    async with Session() as session:
        for _ in range(iterations):
            await session.execute(
                select(OrganizationMember.organization_id).where(OrganizationMember.broker_id == broker_id)
            )
    dt_org = (time.time() - t0) * 1000 / iterations
    print(f"2. Organization Membership Lookup = {dt_org:.3f} ms")

    # 3. Profile Count query: subquery vs direct count
    t0 = time.time()
    async with Session() as session:
        for _ in range(iterations):
            q = select(Lead).where(Lead.broker_id == broker_id, Lead.deleted_at.is_(None))
            count_stmt = select(func.count()).select_from(q.subquery())
            await session.execute(count_stmt)
    dt_count_sub = (time.time() - t0) * 1000 / iterations

    t0 = time.time()
    async with Session() as session:
        for _ in range(iterations):
            count_stmt = select(func.count(Lead.id)).where(Lead.broker_id == broker_id, Lead.deleted_at.is_(None))
            await session.execute(count_stmt)
    dt_count_direct = (time.time() - t0) * 1000 / iterations
    print(f"3. Count query: Subquery = {dt_count_sub:.3f} ms vs Direct count(id) = {dt_count_direct:.3f} ms")

    # 4. Profile Lead Fetch: With selectinload vs without selectinload
    t0 = time.time()
    async with Session() as session:
        for _ in range(iterations):
            q = select(Lead).where(Lead.broker_id == broker_id, Lead.deleted_at.is_(None)).limit(20)
            q = q.options(selectinload(Lead.conversations), selectinload(Lead.scores), selectinload(Lead.follow_ups))
            res = await session.execute(q)
            _ = res.scalars().all()
    dt_fetch_eager = (time.time() - t0) * 1000 / iterations

    t0 = time.time()
    async with Session() as session:
        for _ in range(iterations):
            q = select(Lead).where(Lead.broker_id == broker_id, Lead.deleted_at.is_(None)).limit(20)
            res = await session.execute(q)
            _ = res.scalars().all()
    dt_fetch_plain = (time.time() - t0) * 1000 / iterations
    print(f"4. Lead Fetch: 3x selectinload = {dt_fetch_eager:.3f} ms vs Plain query = {dt_fetch_plain:.3f} ms")

    total_seq_eager = dt_pk + dt_org + dt_count_sub + dt_fetch_eager
    total_seq_opt = dt_pk + dt_org + dt_count_direct + dt_fetch_plain
    print(f"\nTotal sequential database query time per request:")
    print(f"  Current pipeline:   ~{total_seq_eager:.3f} ms (across 6 SQL round-trips)")
    print(f"  Optimized pipeline: ~{total_seq_opt:.3f} ms (across 3 SQL round-trips)")

    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(profile_components())

