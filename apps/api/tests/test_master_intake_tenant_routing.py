"""Membership and explicit tenant ownership bound contact lookup and routing."""
import uuid

import pytest
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember
from app.modules.lead_acquisition.services.assignment_service import LeadAssignmentService
from app.modules.lead_acquisition.services.universal_intake_service import UniversalIntakeService

from tests.test_master_commitment_integrity import fixture


@pytest.mark.asyncio
@pytest.mark.parametrize("contact", ["phone", "email"])
async def test_contact_lookup_rejects_foreign_lead_owned_by_shared_member(db_session, contact):
    org, broker, local_lead, _ = await fixture(db_session)
    local_lead.phone = "+971501234590"
    other, _, lead, _ = await fixture(db_session)
    lead.broker_id = broker.id
    lead.email = "shared-contact@example.com"
    db_session.add(OrganizationMember(organization_id=other.id, broker_id=broker.id))
    await db_session.commit()
    intake = UniversalIntakeService(db_session)
    lookup = getattr(intake, "_find_lead_by_" + contact)
    assert await lookup(str(org.id), getattr(lead, contact)) is None
    assert (await lookup(str(other.id), getattr(lead, contact))).id == lead.id


@pytest.mark.asyncio
async def test_equal_org_and_broker_ids_do_not_replace_membership(db_session):
    _, broker, _, _ = await fixture(db_session)
    org = Organization(id=broker.id, name="Synthetic coincidental UUID", slug=uuid.uuid4().hex)
    db_session.add(org)
    await db_session.commit()
    service = LeadAssignmentService(db_session)
    assert await service.get_eligible_brokers(str(org.id)) == []
    with pytest.raises(ValueError, match="No active, eligible brokers"):
        await service.assign_lead(str(org.id))


@pytest.mark.asyncio
async def test_assignment_workload_ignores_another_organization(db_session):
    org, first, original, _ = await fixture(db_session)
    other, second, _, _ = await fixture(db_session)
    original.deleted_at = original.created_at
    db_session.add(OrganizationMember(organization_id=org.id, broker_id=second.id))
    db_session.add(Lead(organization_id=other.id, broker_id=first.id, phone="+971501234592"))
    db_session.add(Lead(organization_id=other.id, broker_id=first.id, phone="+971501234593"))
    await db_session.commit()
    service = LeadAssignmentService(db_session)
    # Both agents have zero active leads here; the stable input order breaks the tie.
    assert await service._assign_by_workload(str(org.id), [first, second]) == first.id


@pytest.mark.asyncio
async def test_deleted_organization_cannot_receive_assigned_leads(db_session):
    org, _, _, _ = await fixture(db_session)
    org.deleted_at = org.created_at
    await db_session.commit()
    assert await LeadAssignmentService(db_session).get_eligible_brokers(str(org.id)) == []
