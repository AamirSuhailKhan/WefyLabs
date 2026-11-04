"""External portal codes resolve only against unique, explicitly owned inventory."""
import uuid
import pytest
from app.models.organization import OrganizationMember
from app.models.property_models import PropertyListing
from app.modules.lead_acquisition.services.property_reference_service import resolve_property_reference
from tests.test_master_commitment_integrity import fixture


@pytest.mark.asyncio
async def test_portal_reference_mapping_cannot_graft_shared_broker_foreign_inventory(db_session):
    org, broker, _, _ = await fixture(db_session)
    other, _, _, _ = await fixture(db_session)
    db_session.add(OrganizationMember(organization_id=other.id, broker_id=broker.id))
    foreign = PropertyListing(organization_id=other.id, broker_id=broker.id, property_code='PORTAL-123',
                              title='Synthetic foreign portal listing', description='Synthetic scope fixture', price=1000000, area_value=1000)
    db_session.add(foreign)
    await db_session.commit()
    unresolved = await resolve_property_reference(db_session, str(org.id), 'PORTAL-123')
    assert unresolved.status == 'unresolved' and unresolved.property_id is None
    assert unresolved.submitted_reference == 'PORTAL-123'
    by_foreign_id = await resolve_property_reference(db_session, str(org.id), str(foreign.id))
    assert by_foreign_id.status == 'unresolved' and by_foreign_id.property_id is None
    own = PropertyListing(organization_id=org.id, broker_id=broker.id, property_code='PORTAL-123',
                          title='Synthetic own portal listing', description='Synthetic scoped inventory', price=1000000, area_value=1000)
    db_session.add(own)
    await db_session.commit()
    matched = await resolve_property_reference(db_session, str(org.id), 'PORTAL-123')
    assert matched.status == 'matched' and matched.property_id == str(own.id)
    by_id = await resolve_property_reference(db_session, str(org.id), str(own.id))
    assert by_id.property_id == str(own.id)
    duplicate = PropertyListing(organization_id=org.id, broker_id=broker.id, property_code='PORTAL-123',
                                title='Synthetic ambiguous listing', description='Synthetic ambiguity fixture', price=1000000, area_value=1000)
    db_session.add(duplicate)
    await db_session.commit()
    ambiguous = await resolve_property_reference(db_session, str(org.id), 'PORTAL-123')
    assert ambiguous.status == 'ambiguous' and ambiguous.property_id is None
    own.deleted_at = own.created_at
    duplicate.deleted_at = duplicate.created_at
    await db_session.commit()
    deleted = await resolve_property_reference(db_session, str(org.id), 'PORTAL-123')
    assert deleted.status == 'unresolved'


@pytest.mark.asyncio
async def test_portal_missing_and_invalid_references_never_create_ids(db_session):
    org, _, _, _ = await fixture(db_session)
    for value in [None, '', '  ']:
        missing = await resolve_property_reference(db_session, str(org.id), value)
        assert missing.status == 'missing' and missing.property_id is None
    for value in [True, {'id': str(uuid.uuid4())}]:
        invalid = await resolve_property_reference(db_session, str(org.id), value)
        assert invalid.status == 'invalid' and invalid.property_id is None
    oversized = await resolve_property_reference(db_session, str(org.id), 'P' * 1000)
    assert oversized.status == 'unresolved' and oversized.property_id is None
    assert len(oversized.submitted_reference) == 255
