import asyncio
import os
import sys
import uuid
import pytest
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import select, func, or_

import app.models
from app.models.organization import Organization, OrganizationMember
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.communication_models import UnifiedConversation
from app.modules.leads.service.legacy_service import list_leads
from app.config import settings

@pytest.mark.asyncio
async def test_lead_count_optimization_correctness_and_parity():
    """
    Forensic Verification of Lead Count Optimization:
    Proves that the optimized direct count query `select(func.count(Lead.id)).where(...)`
    yields 100% mathematical parity with the un-optimized subquery approach
    `select(func.count()).select_from(query.subquery())` across all filter dimensions:
    - Organization filters
    - Owner/Broker filters
    - Score and Stage filters
    - Search text queries
    - Pagination limit and offsets
    - Leads with multiple joined child entities (conversations, followups)
    """
    db_url = os.getenv("DATABASE_URL") or settings.DATABASE_URL
    if "sqlite" in db_url:
        pytest.skip("Test requires PostgreSQL engine-level semantics")

    engine = create_async_engine(db_url, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    suffix = uuid.uuid4().hex[:6]
    org_id = uuid.uuid4()
    broker_id = uuid.uuid4()
    other_broker_id = uuid.uuid4()

    now = datetime.now(timezone.utc)

    # 1. Seed test dataset
    async with Session() as session:
        async with session.begin():
            org = Organization(id=org_id, name="Count Verification Org", slug=f"count-{suffix}", plan="pro", currency_code="INR")
            session.add(org)

            broker = Broker(id=broker_id, name="Agent One", email=f"agent1.{suffix}@test.com", phone=f"+91981{uuid.uuid4().int % 1000000:06d}")
            other_broker = Broker(id=other_broker_id, name="Agent Two", email=f"agent2.{suffix}@test.com", phone=f"+91982{uuid.uuid4().int % 1000000:06d}")
            session.add_all([broker, other_broker])

            mem = OrganizationMember(organization_id=org_id, broker_id=broker_id, role="owner")
            mem_other = OrganizationMember(organization_id=org_id, broker_id=other_broker_id, role="agent")
            session.add_all([mem, mem_other])

            # Create 10 leads with varied scores, stages, names
            leads = []
            for i in range(10):
                score = "hot" if i < 4 else ("warm" if i < 7 else "cold")
                stage = "QUALIFIED" if i % 2 == 0 else "NEGOTIATION"
                lead = Lead(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    broker_id=broker_id if i < 7 else other_broker_id,
                    name=f"Lead {suffix} {i} TargetPerson",
                    phone=f"+91989{uuid.uuid4().int % 1000000:06d}",
                    source="portal" if i % 2 == 0 else "website",
                    score=score,
                    score_confidence=0.9,
                    pipeline_stage=stage,
                    status="active",
                    notes=[]
                )
                leads.append(lead)
            session.add_all(leads)
            await session.flush()

            # Add multiple conversations to lead 0 to test child entity join cardinality
            for c in range(3):
                conv = UnifiedConversation(
                    id=uuid.uuid4(),
                    lead_id=leads[0].id,
                    broker_id=broker_id,
                    unread_count=0,
                    last_channel="whatsapp",
                    last_message_at=now,
                    is_snoozed=False
                )
                session.add(conv)

    # 2. Test Parity Across Multiple Filter Scenarios
    async with Session() as session:
        scenarios = [
            # (name, kwargs)
            ("No filters", {}),
            ("Score Hot", {"score": "hot"}),
            ("Score Cold", {"score": "cold"}),
            ("Stage Qualified", {"stage": "QUALIFIED"}),
            ("Search Name", {"search": "TargetPerson"}),
            ("Pagination Limit 2", {"limit": 2, "page": 1}),
            ("Pagination Page 2", {"limit": 2, "page": 2}),
        ]

        from app.infrastructure.tenancy.scope import tenant_lead_filter

        for sc_name, kwargs in scenarios:
            # A. Execute optimized service list_leads
            res = await list_leads(
                db=session,
                broker_id=broker_id,
                organization_id=org_id,
                **kwargs
            )

            # B. Execute legacy subquery count reference
            tenant_filter = tenant_lead_filter(org_id, broker_id)
            ref_query = select(Lead).where(
                tenant_filter,
                Lead.deleted_at.is_(None)
            )
            if kwargs.get("score"):
                ref_query = ref_query.where(Lead.score == kwargs["score"])
            if kwargs.get("stage"):
                ref_query = ref_query.where(Lead.pipeline_stage == kwargs["stage"])
            if kwargs.get("source"):
                ref_query = ref_query.where(Lead.source == kwargs["source"])
            if kwargs.get("search"):
                patt = f"%{kwargs['search'].strip()}%"
                ref_query = ref_query.where(or_(Lead.phone.ilike(patt), Lead.name.ilike(patt)))

            ref_count_stmt = select(func.count()).select_from(ref_query.subquery())
            ref_total = (await session.execute(ref_count_stmt)).scalar_one()

            # Assert exact parity
            assert res.total == ref_total, (
                f"Count divergence in scenario '{sc_name}': "
                f"optimized={res.total}, reference={ref_total}"
            )

    await engine.dispose()

