import os
import sys
import uuid
import asyncio
from datetime import datetime, timezone, timedelta
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import text, select

# Ensure apps/api is in sys.path
sys.path.insert(0, os.path.abspath("apps/api"))

os.environ["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"

from app.models.organization import Organization, OrganizationMember
from app.models.broker import Broker
from app.models.lead import Lead

async def main():
    engine = create_async_engine(os.environ["DATABASE_URL"], echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    
    org_id = uuid.uuid4()
    broker_id = uuid.uuid4()
    tag = org_id.hex[:6]
    
    print(f"Seeding benchmark data for Org: {org_id}")
    async with Session() as session:
        org = Organization(
            id=org_id,
            name="Benchmark Realty Corp",
            slug=f"benchmark-{tag}",
            plan="agency",
            business_type="agency",
            is_demo=False
        )
        broker = Broker(
            id=broker_id,
            name="Benchmark Broker",
            email=f"bench.{tag}@wefylabs.com",
            phone=f"+9198{tag}12",
            subscription_status="active"
        )
        mem = OrganizationMember(
            organization_id=org_id,
            broker_id=broker_id,
            role="admin"
        )
        session.add_all([org, broker, mem])
        
        # Add 1,000 leads
        now = datetime.now(timezone.utc)
        leads = []
        for i in range(1000):
            created_at = now - timedelta(minutes=i)
            l = Lead(
                id=uuid.uuid4(),
                organization_id=org_id,
                broker_id=broker_id,
                name=f"Lead {i}",
                email=f"lead{i}@{tag}.com",
                phone=f"+9199{i:08d}",
                source="website",
                score="hot" if i % 3 == 0 else "warm",
                score_confidence=0.85,
                status="active",
                pipeline_stage="QUALIFIED",
                created_at=created_at,
                updated_at=created_at,
                deleted_at=None if i % 10 != 0 else (created_at + timedelta(hours=1)) # 10% soft deleted
            )
            leads.append(l)
        session.add_all(leads)
        await session.commit()
        print("Seeded 1,000 benchmark leads via ORM.")

    # Run EXPLAIN (ANALYZE, BUFFERS)
    async with Session() as session:
        explain_sql = text(f"""
            EXPLAIN (ANALYZE, BUFFERS)
            SELECT id, name, email, phone, status, pipeline_stage, score, score_confidence, created_at
            FROM leads
            WHERE organization_id = '{org_id}'
              AND deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT 25;
        """)
        res = await session.execute(explain_sql)
        lines = [r[0] for r in res.fetchall()]
        print("\n=== EXPLAIN (ANALYZE, BUFFERS) REPORT ===")
        print("\n".join(lines))
        print("=========================================\n")

    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
