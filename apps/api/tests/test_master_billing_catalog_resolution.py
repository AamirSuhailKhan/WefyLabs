"""Checkout resolves active effective INR versions from the persisted catalog."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from app.models.billing_models import Plan, PlanInterval, PlanVersion
from app.modules.billing.services.catalog_service import CatalogService
from app.modules.billing.services.razorpay_service import RazorpayProductionService
from sqlalchemy import select


@pytest.mark.asyncio
async def test_payment_catalog_resolves_monthly_annual_and_custom_intervals_without_provider(
    db_session,
):
    await CatalogService(db_session).ensure_default_catalog_seeded()
    service = RazorpayProductionService(db_session)
    assert await service._resolve_amount_from_catalog("starter_monthly") == 299900
    assert await service._resolve_amount_from_catalog("starter_annual") == 2999900
    assert await service._resolve_amount_from_catalog("pilot_14d") == 499900

    plan = await db_session.scalar(select(Plan).where(Plan.code == "starter"))
    current = await db_session.scalar(
        select(PlanVersion).where(
            PlanVersion.plan_id == plan.id,
            PlanVersion.interval == PlanInterval.MONTHLY.value,
        )
    )
    current.price = Decimal("3123.45")
    await db_session.commit()
    assert await service._resolve_amount_from_catalog("starter_monthly") == 312345
    # Higher versions must not override a current price before their effective
    # time, after retirement, while inactive, or in a different currency.
    now = datetime.now(UTC)
    for number, values in [
        (2, {"effective_from": now + timedelta(days=1)}),
        (3, {"is_active": False}),
        (4, {"currency": "USD"}),
        (5, {"effective_from": now - timedelta(days=2), "effective_to": now - timedelta(days=1)}),
    ]:
        db_session.add(
            PlanVersion(
                plan_id=plan.id,
                version=number,
                interval=PlanInterval.MONTHLY.value,
                price=Decimal(9999),
                **values,
            )
        )
    await db_session.commit()
    assert await service._resolve_amount_from_catalog("starter_monthly") == 312345
