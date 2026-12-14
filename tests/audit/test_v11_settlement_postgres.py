"""Run via scripts/neon/verify.py --postgres after the V11 local restore."""
import asyncio
import json
import os
from pathlib import Path
import re
import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest.mark.asyncio
async def test_competing_settlements_on_restored_postgres():
    if os.getenv("V6_LOCAL_POSTGRES_ALLOWED") != "1":
        pytest.skip("Requires explicitly owned local PostgreSQL")
    url = make_url(os.environ["DATABASE_URL"])
    assert url.host == "127.0.0.1" and url.database == "wefylabs_v6"
    root = Path(__file__).resolve().parents[2]
    report = json.loads((root / "docs/neon/evidence/v12-rehearsal-result.json").read_text())
    assert report["status"] == "PASS"
    template = report["restored_database"]
    assert re.fullmatch(r"neon_restored_[0-9a-f]{32}", template)
    name = "v11_race_" + uuid.uuid4().hex
    admin = create_async_engine(url, isolation_level="AUTOCOMMIT")
    try:
        async with admin.connect() as connection:
            await connection.execute(text(f'CREATE DATABASE "{name}" TEMPLATE "{template}"'))
        engine = create_async_engine(url.set(database=name), hide_parameters=True)
        try:
            async with engine.connect() as connection:
                assert await connection.scalar(text("select current_database()")) == name
                assert await connection.scalar(text("select version_num from alembic_version")) == report["migration_head"]
            await asyncio.wait_for(exercise(async_sessionmaker(engine, expire_on_commit=False)), 60)
        finally:
            await engine.dispose()
            async with admin.connect() as connection:
                await connection.execute(text(f'DROP DATABASE "{name}"'))
    finally:
        await admin.dispose()


async def exercise(factory):
    import app.models
    from app.models.broker import Broker
    from app.models.lead import Lead
    from app.models.organization import Organization, OrganizationMember
    from app.models.deal_models import Deal, DealCommission, DealCommercialAuditLog
    from app.models.outbox_models import OutboxEvent
    from app.models.sales_pipeline_models import RevenueEvent
    from app.modules.deals.services.deal_service import DealService, DealServiceError

    org, actor, lead = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    deals = [uuid.uuid4() for _ in range(4)]
    async with factory() as db:
        db.add(Organization(id=org, name="Race", slug=org.hex))
        db.add(Broker(id=actor, name="Race", email=actor.hex+"@example.invalid"))
        await db.flush()
        db.add(OrganizationMember(organization_id=org, broker_id=actor, role="admin"))
        db.add(Lead(id=lead, broker_id=actor, organization_id=org, phone="+12025550122", name="Synthetic"))
        await db.flush()
        for key in deals:
            db.add(Deal(id=key, organization_id=org, broker_id=actor, lead_id=lead,
                        deal_reference=key.hex, deal_title="Synthetic"))
            await db.flush()
            db.add(DealCommission(deal_id=key, organization_id=org, broker_id=actor,
                                  transaction_price=1000, commission_percentage=10,
                                  gross_commission=100, net_commission=90))
        await db.commit()

    async def race(keys, reference):
        barrier = asyncio.Barrier(2)
        async def submit(key, pasted):
            async with factory() as db:
                # Both snapshots predate the winning write. Retain ORM identity.
                old = await db.scalar(select(DealCommission).where(DealCommission.deal_id == key))
                assert old.status == "PENDING"
                await barrier.wait()
                try:
                    result = await DealService(db).settle_commission(
                        str(key), str(org), str(actor), settled_amount=90,
                        payment_reference=f"\u00a0{reference}\t" if pasted else reference, notes="Verified statement",
                        idempotency_key=str(key))
                    assert result.payment_reference == reference
                    return result.status, result._provenance
                except DealServiceError as exc:
                    assert "already been used" in str(exc)
                    return "duplicate"
        return await asyncio.gather(*(submit(key, index == 1) for index, key in enumerate(keys)))

    paid = ("PAID", "MANUAL_REVIEWED")
    assert await race([deals[0], deals[0]], "same") == [paid, paid]
    results = await race(deals[1:3], "shared")
    assert results.count(paid) == results.count("duplicate") == 1

    async with factory() as db:
        service = DealService(db)
        def interrupted(*args, **kwargs):
            raise RuntimeError("synthetic outbox interruption")
        service._write_outbox = interrupted
        with pytest.raises(RuntimeError, match="synthetic outbox"):
            await service.settle_commission(str(deals[3]), str(org), str(actor),
                                            settled_amount=90, payment_reference="abort")
        await db.rollback()
    async with factory() as db:
        for model, condition in (
            (DealCommission, (DealCommission.organization_id == org) & (DealCommission.status == "PAID")),
            (RevenueEvent, RevenueEvent.organization_id == org),
            (DealCommercialAuditLog, DealCommercialAuditLog.organization_id == org),
            (OutboxEvent, OutboxEvent.tenant_id == str(org)),
        ):
            assert await db.scalar(select(func.count()).select_from(model).where(condition)) == 2
        assert await db.scalar(select(DealCommission.status).where(DealCommission.deal_id == deals[3])) == "PENDING"


    # The same actor can own a lead in another workspace. Explicit ownership wins.
    async with factory() as db:
        service = DealService(db)
        with pytest.raises(DealServiceError, match="not found"):
            await service.create_deal(str(lead), "Wrong workspace", str(actor), str(uuid.uuid4()))
        await db.rollback()
        created = await service.create_deal(str(lead), "Scoped", str(actor), str(org))
        deal_id = str(created.id)

    gate = asyncio.Barrier(2)

    async def record():
        async with factory() as db:
            await db.execute(text("select 1"))
            await gate.wait()
            commission = await DealService(db).record_commission(
                deal_id, str(org), str(actor), str(actor), 1000, "AED", 10,
                tax_deducted=10, idempotency_key="same-record",
            )
            return commission.id

    first, second = await asyncio.gather(record(), record())
    assert first == second
    async with factory() as db:
        for model, condition in (
            (DealCommission, DealCommission.deal_id == created.id),
            (DealCommercialAuditLog, (DealCommercialAuditLog.deal_id == created.id)
             & (DealCommercialAuditLog.event_type == "commission.recorded")),
            (OutboxEvent, (OutboxEvent.aggregate_id == deal_id)
             & (OutboxEvent.event_type == "deal.commission.recorded")),
        ):
            assert await db.scalar(select(func.count()).select_from(model).where(condition)) == 1
