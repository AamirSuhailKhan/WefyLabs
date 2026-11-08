"""Dedicated local PostgreSQL only: concurrent independent loops and committed FK proof."""
import asyncio
import threading
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
import pytest
from sqlalchemy import select, delete
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool
from app.config import settings
from app.models.organization import Organization, OrganizationMember
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.conversation import Conversation
from app.models.follow_up_models import CommunicationConsent, FollowUpExecution, FollowUpDecision, ContactFatigue
from app.models.communication_models import ChannelMessage, OmnichannelConversation, DeliveryStatusRecord
from app.modules.communication.delivery_engine.real_delivery_engine import RealDeliveryEngine
from app.modules.communication.provider_adapters.base_provider import ProviderResponse, DeliveryStatusEnum
from app.modules.sales_action.dto import SalesActionDecisionDTO
from app.modules.sales_action.taxonomies import SalesActionStatus, SalesActionType, CommunicationChannel
from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["sent", "failed", "scheduled"])
async def test_native_delivery_serializes_independent_event_loops_and_keeps_real_parents(monkeypatch, outcome):
    url = make_url(settings.DATABASE_URL)
    if url.host not in ("localhost", "127.0.0.1") or url.port != 55432 or url.database != "wefylabs_master_test":
        pytest.skip("Requires explicitly isolated local PostgreSQL fixture")
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    org_id, broker_id, lead_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    action_id = str(uuid.uuid4())
    calls = []
    call_lock = threading.Lock()
    barrier = threading.Barrier(2)
    async def send(message):
        with call_lock: calls.append(message.conversation_id)
        await asyncio.sleep(0.05)
        return (ProviderResponse(success=True, provider_message_id="synthetic-native-ack") if outcome == "sent" else
                ProviderResponse(success=False, delivery_status=DeliveryStatusEnum.CONFIGURATION_REQUIRED, error_code="CONFIGURATION_REQUIRED"))
    provider = SimpleNamespace(provider_name="synthetic_boundary", send=send)
    manager = SimpleNamespace(get_provider=lambda *args: provider)
    desired = datetime(2030, 1, 1, 9, tzinfo=timezone.utc)
    monkeypatch.setattr(QuietHoursGuard, "evaluate_timing", lambda **kwargs: (outcome != "scheduled", desired, "Asia/Dubai", "Synthetic quiet window"))
    decision = SalesActionDecisionDTO(action_id=action_id, lead_id=str(lead_id), organization_id=str(org_id),
        action_type=SalesActionType.SEND_PROPERTY_DETAILS, recommended_channel=CommunicationChannel.WHATSAPP,
        status=SalesActionStatus.APPROVED, confidence=0.8, reason="Synthetic approved native verification", draft_message_body="Synthetic native delivery content")
    try:
        async with Session() as db:
            db.add(Organization(id=org_id, name="Synthetic native delivery", slug="native-delivery-" + org_id.hex))
            db.add(Broker(id=broker_id, name="Synthetic native broker", email=broker_id.hex + "@example.com"))
            await db.flush()
            db.add(OrganizationMember(organization_id=org_id, broker_id=broker_id, role="owner"))
            db.add(Lead(id=lead_id, broker_id=broker_id, organization_id=org_id, name="Synthetic native lead", phone="+9715" + str(int(lead_id.hex[:7],16)).zfill(7)[-7:], status="active"))
            db.add(CommunicationConsent(lead_id=str(lead_id), organization_id=str(org_id), channel="WHATSAPP", status="OPTED_IN"))
            await db.commit()
        def worker():
            barrier.wait(timeout=10)
            async def run():
                own_engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
                own_session = async_sessionmaker(own_engine, expire_on_commit=False)
                try:
                    async with own_session() as db:
                        lead = await db.get(Lead, lead_id)
                        broker = await db.get(Broker, broker_id)
                        result = await RealDeliveryEngine(db, manager).execute_sales_action_delivery(decision, lead, broker)
                        return result.status
                finally: await own_engine.dispose()
            return asyncio.run(run())
        results = await asyncio.gather(asyncio.to_thread(worker), asyncio.to_thread(worker))
        expected = {"sent": SalesActionStatus.SENT, "failed": SalesActionStatus.FAILED, "scheduled": SalesActionStatus.QUEUED}[outcome]
        assert results == [expected, expected]
        async with Session() as db:
            executions = (await db.execute(select(FollowUpExecution).where(FollowUpExecution.organization_id == str(org_id)))).scalars().all()
            assert len(executions) == 1
            messages = (await db.execute(select(ChannelMessage).where(ChannelMessage.organization_id == str(org_id)))).scalars().all()
            if outcome == "scheduled":
                assert executions[0].status == "SCHEDULED" and executions[0].executed_at is None
                assert calls == [] and messages == []
            else:
                assert len(calls) == len(messages) == 1
                parent = await db.get(OmnichannelConversation, messages[0].conversation_id)
                assert parent.id != str(lead_id) and parent.id == calls[0]
                assert parent.organization_id == str(org_id) and parent.lead_id == str(lead_id)
    finally:
        async with Session() as db:
            execution_ids = select(FollowUpExecution.id).where(FollowUpExecution.organization_id == str(org_id))
            await db.execute(delete(FollowUpDecision).where(FollowUpDecision.execution_id.in_(execution_ids)))
            for model in (DeliveryStatusRecord, ChannelMessage, FollowUpExecution, ContactFatigue, CommunicationConsent, OmnichannelConversation):
                await db.execute(delete(model).where(model.organization_id == str(org_id)))
            await db.execute(delete(Conversation).where(Conversation.lead_id == lead_id))
            await db.execute(delete(Lead).where(Lead.id == lead_id))
            await db.execute(delete(Broker).where(Broker.id == broker_id))
            await db.execute(delete(Organization).where(Organization.id == org_id))
            await db.commit()
        await engine.dispose()
