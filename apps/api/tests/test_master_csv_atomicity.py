"""Whole-batch persistence and deferred event evidence, using real rows."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.infrastructure.events.event_bus import DomainEvent, event_bus
from app.infrastructure.outbox.domain_events import (
    TransactionalEventPublisher,
    dispatch_domain_events,
)
from app.infrastructure.tenancy.scope import TenantIsolationError
from app.models.acquisition_models import LeadAcquisitionEvent
from app.models.crm_models import Activity
from app.models.identity_models import Identity
from app.models.infrastructure_models import EventHistory
from app.models.lead import Lead
from app.models.memory_models import MemoryRecord
from app.models.organization import OrganizationMember
from app.models.outbox_models import OutboxEvent
from app.models.property_models import PropertyListing
from app.modules.customer_intelligence.service import CustomerIntelligenceService
from app.modules.onboarding.csv_import_service import OnboardingCsvImportService
from app.modules.onboarding.dto import CsvImportCommitDTO
from sqlalchemy import func, select

from tests.test_master_commitment_integrity import fixture


async def counts(db):
    return [
        await db.scalar(select(func.count()).select_from(model))
        for model in (
            Lead,
            Identity,
            Activity,
            LeadAcquisitionEvent,
            OutboxEvent,
            PropertyListing,
        )
    ]


@pytest.mark.asyncio
async def test_later_invalid_lead_rolls_back_earlier_committing_services(
    db_session, monkeypatch
):
    _, broker, _, _ = await fixture(db_session)
    baseline = await counts(db_session)
    published = []

    async def observe(event):
        published.append(event.event_id)

    monkeypatch.setattr(event_bus, "_handlers", {})
    monkeypatch.setattr(event_bus, "_wildcard_handlers", [observe])
    with pytest.raises(ValueError, match="phone or email"):
        await OnboardingCsvImportService(db_session).commit_import(
            broker,
            CsvImportCommitDTO(
                items=[
                    {"name": "Synthetic valid first row", "phone": "+971501234574"},
                    {"name": "Synthetic invalid later row"},
                ]
            ),
        )
    assert await counts(db_session) == baseline
    assert published == []


@pytest.mark.asyncio
async def test_property_stage_can_be_rolled_back_by_its_caller(db_session):
    org, broker, _, _ = await fixture(db_session)
    member = await db_session.get(OrganizationMember, (org.id, broker.id))
    member.role = "owner"
    await db_session.commit()
    baseline = await counts(db_session)
    result = await OnboardingCsvImportService(db_session).commit_import(
        broker,
        CsvImportCommitDTO(
            entity_type="properties",
            items=[
                {
                    "title": "Synthetic atomic property",
                    "price": 200000,
                    "area_value": 1000,
                    "bedrooms": 2,
                    "bathrooms": 2,
                }
            ],
        ),
    )
    assert result.imported_count == 1
    assert (
        await db_session.get(PropertyListing, uuid.UUID(result.imported_ids[0]))
        is not None
    )
    await db_session.rollback()
    assert await counts(db_session) == baseline


@pytest.mark.asyncio
async def test_committed_import_has_durable_events_and_truthful_dispatch_retry(
    db_session,
):
    org, broker, _, _ = await fixture(db_session)
    org_id = str(org.id)
    result = await OnboardingCsvImportService(db_session).commit_import(
        broker,
        CsvImportCommitDTO(
            items=[
                {"name": "Synthetic committed CSV lead", "phone": "+971501234575"},
            ]
        ),
    )
    await db_session.commit()
    assert result.imported_count == 1
    pending = list(
        (
            await db_session.scalars(
                select(OutboxEvent).where(
                    OutboxEvent.tenant_id == org_id,
                    OutboxEvent.event_type == "domain_event.dispatch",
                )
            )
        ).all()
    )
    assert pending and all(row.status == "PENDING" for row in pending)
    event_ids = {row.payload["event_id"] for row in pending}
    attempts = []

    class Publisher:
        async def publish(self, event, *, raise_errors):
            assert raise_errors is True
            attempts.append(event.event_id)
            raise RuntimeError("synthetic secret must not persist")

    failed = await dispatch_domain_events(
        db_session, organization_id=org_id, publisher=Publisher()
    )
    assert failed == {"processed": 0, "failed": len(pending)}
    pending = list(
        (
            await db_session.scalars(
                select(OutboxEvent)
                .where(
                    OutboxEvent.tenant_id == org_id,
                    OutboxEvent.event_type == "domain_event.dispatch",
                )
                .execution_options(populate_existing=True)
            )
        ).all()
    )
    for row in pending:
        assert row.status == "FAILED" and row.last_error == "RuntimeError"
        assert row.processed_at is None
        row.next_retry_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()

    class Accept:
        async def publish(self, event, *, raise_errors):
            attempts.append(event.event_id)

    delivered = await dispatch_domain_events(
        db_session, organization_id=org_id, publisher=Accept()
    )
    assert delivered == {"processed": len(pending), "failed": 0}
    assert await db_session.scalar(
        select(func.count())
        .select_from(EventHistory)
        .where(EventHistory.organization_id == org_id)
    ) == len(pending)
    assert await dispatch_domain_events(
        db_session, organization_id=org_id, publisher=Accept()
    ) == {"processed": 0, "failed": 0}
    assert len(attempts) == len(pending) * 2 and set(attempts) == event_ids


@pytest.mark.asyncio
async def test_transactional_event_publisher_rejects_foreign_envelope(db_session):
    org, _, _, _ = await fixture(db_session)
    with pytest.raises(ValueError, match="organization"):
        await TransactionalEventPublisher(db_session, str(org.id)).publish(
            DomainEvent(
                organization_id=str(uuid.uuid4()),
                event_type="master.synthetic",
            )
        )
    assert await db_session.scalar(select(func.count()).select_from(OutboxEvent)) == 0


@pytest.mark.asyncio
async def test_csv_requirement_memory_uses_supplied_facts_imported_source_and_owner(
    db_session,
):
    org, broker, _, _ = await fixture(db_session)
    result = await OnboardingCsvImportService(db_session).commit_import(
        broker,
        CsvImportCommitDTO(
            items=[
                {
                    "name": "Synthetic stated import requirements",
                    "phone": "+971501234579",
                    "budget_min": 300000,
                    "budget_max": 400000,
                    "property_type": "apartment",
                    "preferred_locations": ["Synthetic location"],
                }
            ]
        ),
    )
    await db_session.commit()
    records = list(
        (
            await db_session.scalars(
                select(MemoryRecord).where(
                    MemoryRecord.organization_id == str(org.id),
                    MemoryRecord.lead_id == result.imported_ids[0],
                )
            )
        ).all()
    )
    assert records and all(row.source_type == "IMPORTED" for row in records)
    facts = {row.key: row.value_json for row in records}
    assert facts["budget_max"]["budget_max"] == 400000
    assert "transaction_type" not in facts and "timeline" not in facts
    profile = await CustomerIntelligenceService(db_session).get_requirement_profile(
        str(org.id),
        result.imported_ids[0],
        expected_broker_id=str(broker.id),
    )
    assert profile.budget_max == 400000 and profile.locations == ["Synthetic location"]
    with pytest.raises(KeyError):
        await CustomerIntelligenceService(db_session).get_requirement_profile(
            str(org.id),
            result.imported_ids[0],
            expected_broker_id=str(uuid.uuid4()),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("entity", ["leads", "properties"])
async def test_readonly_member_cannot_import_records(db_session, entity):
    org, broker, _, _ = await fixture(db_session)
    member = await db_session.get(OrganizationMember, (org.id, broker.id))
    member.role = "read_only"
    await db_session.commit()
    baseline = await counts(db_session)
    item = (
        {"name": "Synthetic forbidden lead", "phone": "+971501234580"}
        if entity == "leads"
        else {
            "title": "Synthetic forbidden listing",
            "price": 200000,
            "area_value": 1000,
            "bedrooms": 2,
            "bathrooms": 2,
        }
    )
    with pytest.raises(TenantIsolationError) as denied:
        await OnboardingCsvImportService(db_session).commit_import(
            broker, CsvImportCommitDTO(entity_type=entity, items=[item])
        )
    assert denied.value.status_code == 403
    assert await counts(db_session) == baseline
