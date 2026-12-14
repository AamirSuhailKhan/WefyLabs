"""Compare replay cost with the immutable pre-V11 service on one rolled-back receipt."""
import hashlib
import json
import os
from pathlib import Path
import statistics
import time
import uuid
import zipfile

import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine


@pytest.mark.asyncio
async def test_recorded_receipt_replay():
    if os.getenv("V6_LOCAL_POSTGRES_ALLOWED") != "1":
        pytest.skip("Requires owned loopback PostgreSQL")
    url = make_url(os.environ["DATABASE_URL"])
    assert url.host == "127.0.0.1" and url.database == "wefylabs_v6"
    from app.models.broker import Broker
    from app.models.organization import Organization, OrganizationMember
    from app.models.lead import Lead
    from app.modules.deals.services.deal_service import DealService

    root = Path(__file__).resolve().parents[2]
    evidence = root / "docs/audit/v11-20261212"
    filename = "apps/api/app/modules/deals/services/deal_service.py"
    with zipfile.ZipFile(root / "backups/v11/tree.zip") as archive:
        source = archive.read(filename)
    assert hashlib.sha256(source).hexdigest() == json.loads(
        (evidence / "checkpoint.json").read_text())["sha256"][filename]
    baseline = {"__name__": "v11_original_service"}
    exec(compile(source, filename, "exec"), baseline)
    engine = create_async_engine(url, pool_size=1, max_overflow=0, hide_parameters=True)
    org, actor, lead = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    observations = {"before": [], "after": []}
    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()
            try:
                async with AsyncSession(bind=conn, join_transaction_mode="create_savepoint",
                                        expire_on_commit=False) as db:
                    db.add(Organization(id=org, name="Synthetic replay", slug=org.hex))
                    db.add(Broker(id=actor, name="Synthetic", email=actor.hex+"@example.invalid"))
                    await db.flush()
                    db.add(OrganizationMember(organization_id=org, broker_id=actor, role="admin"))
                    db.add(Lead(id=lead, organization_id=org, broker_id=actor,
                                phone="+12025550199", name="Synthetic"))
                    await db.flush()
                    service = DealService(db)
                    deal = await service.create_deal(str(lead), "Synthetic", str(actor), str(org))
                    args = (str(deal.id), str(org), str(actor))
                    await service.record_commission(*args, str(actor), 1000, "AED", 10, tax_deducted=10)
                    kwargs = dict(settled_amount=90, payment_reference="bench", notes="Verified statement")
                    await service.settle_commission(*args, **kwargs)
                versions = [("before", baseline["DealService"]), ("after", DealService)]
                for n in range(32):
                    for label, cls in (versions if n % 2 else reversed(versions)):
                        start = time.perf_counter()
                        async with AsyncSession(bind=conn, join_transaction_mode="create_savepoint") as db:
                            result = await cls(db).settle_commission(*args, **kwargs)
                            assert result.status == "PAID"
                            if label == "after":
                                assert result._provenance == "MANUAL_REVIEWED"
                        if n >= 2:
                            observations[label].append(round(1000*(time.perf_counter()-start), 3))
            finally:
                await transaction.rollback()
        async with AsyncSession(engine) as db:
            assert await db.get(Organization, org) is None
    finally:
        await engine.dispose()
    summary = {k: dict(samples_ms=v, median=statistics.median(v), p95=sorted(v)[28], maximum=max(v))
               for k, v in observations.items()}
    with (evidence / "replay-cost.json").open("x") as output:
        json.dump(summary, output, indent=2)
