"""Actual worker SQL selection on PostgreSQL, with only provider processing doubled."""
import asyncio
import unittest
import uuid
from unittest.mock import Mock,patch

from sqlalchemy.ext.asyncio import async_sessionmaker,create_async_engine
from sqlalchemy.pool import NullPool

from v6_fixtures import DB_URL,POSTGRES,TenantFixture
from app.models.lead import Lead
from app.models.communication_models import ChannelMessage,OmnichannelConversation,OutboundQueue
from app.modules.communication.delivery_engine.engine import DeliveryEngine
from app.modules.communication.workers.delivery_tasks import process_outbound_queue_task


@unittest.skipUnless(POSTGRES,'Actual worker connection requires PostgreSQL')
class WorkerScopeTests(unittest.IsolatedAsyncioTestCase):
    async def test_scoped_worker_poll_cannot_claim_other_workspace_rows(self):
        fixture=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(fixture.teardown);await fixture.setup()
        queues=[]
        for org,broker in [(fixture.org_a,fixture.a),(fixture.org_b,fixture.b)]:
            lead=Lead(organization_id=org,broker_id=broker,email='worker@example.invalid',phone='+19995550667',source='v6',status='active')
            fixture.db.add(lead);await fixture.db.flush()
            conversation=OmnichannelConversation(organization_id=str(org),lead_id=str(lead.id))
            fixture.db.add(conversation);await fixture.db.flush()
            message=ChannelMessage(organization_id=str(org),lead_id=str(lead.id),conversation_id=conversation.id,
                content='Synthetic worker-selection probe',direction='outbound',channel='email',provider_name='synthetic_scope',
                sender_identifier='synthetic-agent',recipient_identifier=lead.email,sender_type='AGENT',delivery_status='queued')
            fixture.db.add(message);await fixture.db.flush()
            queue=OutboundQueue(organization_id=str(org),message_id=message.id,provider_name='synthetic_scope',
                channel='email',recipient_identifier=lead.email,payload={},idempotency_key='synthetic-worker-scope:'+uuid.uuid4().hex)
            fixture.db.add(queue);queues.append(queue)
        await fixture.db.commit()
        worker_engine=create_async_engine(DB_URL,poolclass=NullPool)
        self.addAsyncCleanup(worker_engine.dispose)
        sessions=async_sessionmaker(worker_engine,expire_on_commit=False)
        processed=[]
        async def process(_engine,item,session):
            processed.append(item.id);item.status='cancelled'  # Explicit no-provider processing double.
        with patch('app.modules.communication.workers.delivery_tasks._get_async_session',side_effect=sessions),patch(
            'app.modules.communication.channel_manager.manager.get_channel_manager',return_value=Mock()),patch.object(
                DeliveryEngine,'process_queue_item',new=process):
            result=await asyncio.to_thread(process_outbound_queue_task.run,batch_size=20,organization_id=str(fixture.org_a))
        self.assertEqual(result['processed_count'],1)
        self.assertEqual(processed,[queues[0].id])
        await fixture.db.refresh(queues[1]);self.assertEqual(queues[1].status,'pending')
