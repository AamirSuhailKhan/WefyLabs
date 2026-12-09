import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_optional_tenant
from app.models.broker import Broker
from app.models.organization import Organization, OrganizationMember


@pytest.mark.asyncio
async def test_optional_tenant_no_credentials_returns_none(db: AsyncSession):
    assert await get_optional_tenant(current_broker=None, db=db, requested_organization_id=None) is None


@pytest.mark.asyncio
async def test_optional_tenant_rejects_foreign_selected_org(db: AsyncSession):
    broker = Broker(
        email="tenant-user@example.com",
        phone="+919911111111",
        name="Tenant User",
        whatsapp_number="+919911111111",
        subscription_status="trial",
        onboarding_status="ONBOARDED",
    )
    org = Organization(
        id=uuid.uuid4(),
        name="Allowed Org",
        slug=f"allowed-{uuid.uuid4().hex[:8]}",
        plan="pro",
        country_code="IN",
    )
    foreign_org_id = uuid.uuid4()

    db.add(broker)
    db.add(org)
    await db.flush()

    db.add(OrganizationMember(
        organization_id=org.id,
        broker_id=broker.id,
        role="agent",
    ))
    await db.commit()
    await db.refresh(broker)

    with pytest.raises(HTTPException) as exc:
        await get_optional_tenant(
            current_broker=broker,
            db=db,
            requested_organization_id=str(foreign_org_id),
        )

    assert exc.value.status_code == 403
