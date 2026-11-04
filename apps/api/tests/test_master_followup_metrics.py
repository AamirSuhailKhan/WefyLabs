"""Dashboard scope, bounded lists, measured rates and fresh inventory evidence."""

import uuid
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from app.models.crm_intelligence_models import SlaInstance
from app.models.crm_models import Task
from app.models.follow_up_models import ContactFatigue, FollowUpExecution
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember
from app.modules.follow_up.dashboard import dashboard_summary, followup_analytics
from app.modules.follow_up.service import FollowUpOrchestratorService

from tests.test_master_delivery_replay import fixture


@pytest.mark.asyncio
async def test_dashboard_uses_requested_member_tenant_and_counts_tasks_once(db_session):
    org, broker, lead, _ = await fixture(db_session)
    other = Organization(
        name="Synthetic other dashboard tenant",
        slug="dashboard-other-" + uuid.uuid4().hex,
    )
    db_session.add(other)
    await db_session.flush()
    db_session.add_all(
        [
            OrganizationMember(organization_id=org.id, broker_id=broker.id),
            OrganizationMember(organization_id=other.id, broker_id=broker.id),
        ]
    )
    lead.pipeline_stage = "new"
    foreign = Lead(
        organization_id=other.id,
        broker_id=broker.id,
        name="Synthetic other lead",
        phone="+971501234568",
        status="active",
        pipeline_stage="new",
    )
    db_session.add(foreign)
    await db_session.flush()
    for tenant, parent in [(org, lead), (other, foreign)]:
        db_session.add(
            Task(
                organization_id=str(tenant.id),
                broker_id=broker.id,
                lead_id=parent.id,
                title="Synthetic tenant task",
                due_at=datetime.now(UTC),
                status="pending",
            )
        )
    await db_session.commit()
    result = await dashboard_summary(db_session, broker.id, str(org.id))
    assert result["counts"]["due_today"] == result["counts"]["overdue"] == 1
    assert (
        result["counts"]["today_and_overdue"]
        == result["counts"]["awaiting_first_contact"]
        == 1
    )
    assert all(
        task["lead_id"] == str(lead.id)
        for task in result["tasks_due_today"] + result["tasks_overdue"]
    )


@pytest.mark.asyncio
async def test_dashboard_counts_all_rows_while_bounding_display_lists(db_session):
    org, broker, lead, _ = await fixture(db_session)
    db_session.add(OrganizationMember(organization_id=org.id, broker_id=broker.id))
    db_session.add_all(
        [
            Task(
                organization_id=str(org.id),
                broker_id=broker.id,
                lead_id=lead.id,
                title="Synthetic overdue task",
                due_at=datetime.now(UTC) - timedelta(days=1),
                status="pending",
            )
            for _ in range(105)
        ]
    )
    await db_session.commit()
    result = await dashboard_summary(db_session, broker.id, str(org.id))
    assert result["counts"]["overdue"] == 105 and len(result["tasks_overdue"]) == 100
    assert result["list_limits"]["tasks_per_section"] == 100
    with pytest.raises(ValueError):
        await dashboard_summary(db_session, uuid.uuid4(), str(org.id))


@pytest.mark.asyncio
async def test_followup_analytics_uses_real_channels_reasons_and_fatigue(db_session):
    org, broker, lead, _ = await fixture(db_session)
    for channel, state, reason in [
        ("EMAIL", "DELIVERED", None),
        ("WHATSAPP", "SENT", None),
        ("WEB", "DISPATCHED", None),
        ("SMS", "SUPPRESSED", "OPT_OUT"),
    ]:
        db_session.add(
            FollowUpExecution(
                organization_id=str(org.id),
                broker_id=str(broker.id),
                lead_id=str(lead.id),
                channel=channel,
                status=state,
                suppression_reason=reason,
                response_detected=state == "DELIVERED",
                message_body="Synthetic metric row",
                recipient_identifier=lead.phone,
                scheduled_for_utc=datetime.now(UTC),
            )
        )
    db_session.add(
        ContactFatigue(
            organization_id=str(org.id), lead_id=str(lead.id), current_fatigue_score=0.8
        )
    )
    await db_session.commit()
    result = await followup_analytics(db_session, str(org.id))
    assert (
        result.total_evaluations == 4
        and result.total_dispatched == 3
        and result.total_delivery_confirmed == 1
    )
    assert result.delivery_rate_pct == result.response_rate_pct == 33.3
    assert result.channel_distribution == {"EMAIL": 1, "WHATSAPP": 1, "WEB": 1}
    assert result.top_suppression_reasons == {
        "OPT_OUT": 1
    } and result.average_fatigue_score == pytest.approx(0.8)


@pytest.mark.asyncio
async def test_empty_and_running_sla_data_cannot_claim_full_compliance(db_session):
    org, broker, lead, _ = await fixture(db_session)
    service = FollowUpOrchestratorService(db_session)
    empty = await service.get_performance_analytics(str(org.id))
    assert (
        empty["completion_rate_pct"] is None
        and empty["sla_compliance_rate_pct"] is None
    )
    metrics = await followup_analytics(db_session, str(org.id))
    assert (
        metrics.average_fatigue_score
        is metrics.delivery_rate_pct
        is metrics.response_rate_pct
        is None
    )
    for state in ["RUNNING", "MET", "BREACHED"]:
        db_session.add(
            SlaInstance(
                organization_id=str(org.id),
                broker_id=str(broker.id),
                lead_id=str(lead.id),
                sla_type="FIRST_RESPONSE",
                status=state,
                target_deadline_utc=datetime.now(UTC),
            )
        )
    await db_session.commit()
    result = await service.get_performance_analytics(str(org.id))
    assert (
        result["total_slas"] == 3
        and result["evaluated_slas"] == 2
        and result["sla_compliance_rate_pct"] == 50
    )


def test_inventory_sort_handles_missing_naive_and_offset_dates_and_honors_window():
    from app.modules.command_center.inventory_intelligence import (
        InventoryIntelligenceEngine,
    )

    now = datetime.now(UTC)

    def prop(name, created):
        return SimpleNamespace(
            id=uuid.uuid4(),
            property_code=name,
            title=name,
            created_at=created,
            updated_at=None,
            price=100,
            locality=None,
            city=None,
            bedrooms=1,
            property_type="apartment",
            status="available",
        )

    properties = [
        prop("unknown", None),
        prop("old", now - timedelta(days=30)),
        prop("naive", (now - timedelta(hours=1)).replace(tzinfo=None)),
        prop(
            "offset",
            (now - timedelta(hours=2)).astimezone(
                timezone(timedelta(hours=5, minutes=30))
            ),
        ),
        prop("utc", now - timedelta(hours=3)),
    ]
    result = InventoryIntelligenceEngine.identify_new_inventory_opportunities(
        properties, []
    )
    assert [row.property_code for row in result] == ["naive", "offset", "utc"]
