"""A reviewed listing snapshot cannot authorize sold/changed/foreign inventory."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch

from v6_fixtures import TenantFixture, approve_decision
from app.models.broker import Broker
from app.models.global_models import ConsentRecord
from app.models.lead import Lead
from app.models.property_models import PropertyListing
from app.modules.communication.delivery_engine.real_delivery_engine import RealDeliveryEngine
from app.modules.communication.provider_adapters.base_provider import DeliveryStatusEnum, ProviderResponse
from app.modules.sales_action.dto import SalesActionDecisionDTO
from app.modules.sales_action.guards.quiet_hours_guard import QuietHoursGuard
from app.modules.sales_action.taxonomies import CommunicationChannel, SalesActionStatus, SalesActionType


class InventoryAtSendTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f = TenantFixture()
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.lead = Lead(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            email='synthetic@example.invalid', phone='+19995550188', source='v6', status='active')
        self.property = PropertyListing(id=uuid.uuid4(), organization_id=self.f.org_a, broker_id=self.f.a,
            title='Synthetic available listing', description='Synthetic inventory snapshot',
            price=100, currency_code='INR', area_value=800, status='available')
        self.f.db.add_all([self.lead, self.property])
        await self.f.db.flush()
        self.f.db.add(ConsentRecord(lead_id=self.lead.id, organization_id=self.f.org_a, channel='EMAIL',
            purpose='marketing', status='GRANTED', source='EXPLICIT'))
        await self.f.db.commit()
        self.summary = {'property_id':str(self.property.id), 'price':100, 'currency':'INR'}
        self.provider = AsyncMock()
        self.provider.provider_name = 'synthetic_transport'
        self.provider.send.return_value = ProviderResponse(success=True, provider_message_id='synthetic-only',
            delivery_status=DeliveryStatusEnum.ACCEPTED)
        decision = SalesActionDecisionDTO(lead_id=str(self.lead.id), organization_id=str(self.f.org_a),
            action_type=SalesActionType.SEND_PROPERTY_DETAILS, status=SalesActionStatus.PROPOSED,
            recommended_channel=CommunicationChannel.EMAIL, reason='Synthetic reviewed inventory',
            matched_properties_summary=[self.summary], draft_message_body='Synthetic only')
        self.reviewed = await approve_decision(self.f.db, decision, self.f.a)

    async def attempt(self, summary):
        decision = self.reviewed.model_copy(deep=True, update={'matched_properties_summary':summary})
        engine = RealDeliveryEngine(self.f.db, Mock(get_provider=Mock(return_value=self.provider)))
        broker = await self.f.db.get(Broker, self.f.a)
        with patch.object(QuietHoursGuard, 'evaluate_timing', return_value=(True, datetime.now(UTC), 'UTC', None)):
            return await engine.execute_sales_action_delivery(decision, self.lead, broker)

    async def test_sold_after_review_blocks_before_transport(self):
        self.property.status = 'sold'
        await self.f.db.commit()
        self.assertEqual((await self.attempt([self.summary])).status, SalesActionStatus.BLOCKED)
        self.provider.send.assert_not_awaited()

    async def test_foreign_inventory_reference_blocks_before_transport(self):
        self.summary['property_id'] = str(self.f.properties[0])
        self.assertEqual((await self.attempt([self.summary])).status, SalesActionStatus.BLOCKED)
        self.provider.send.assert_not_awaited()

    async def test_price_changed_since_review_blocks_before_transport(self):
        self.property.price = 120
        await self.f.db.commit()
        self.assertEqual((await self.attempt([self.summary])).status, SalesActionStatus.BLOCKED)
        self.provider.send.assert_not_awaited()

    async def test_property_claim_without_source_ids_blocks_before_transport(self):
        self.assertEqual((await self.attempt(None)).status, SalesActionStatus.BLOCKED)
        self.provider.send.assert_not_awaited()

    async def test_current_owned_unchanged_listing_can_reach_fake_transport(self):
        self.assertEqual((await self.attempt([self.summary])).status, SalesActionStatus.QUEUED)
        self.provider.send.assert_awaited_once()

    async def test_expired_listing_blocks_before_transport(self):
        self.property.listing_end = datetime.now(UTC)-timedelta(seconds=1)
        await self.f.db.commit()
        self.assertEqual((await self.attempt([self.summary])).status, SalesActionStatus.BLOCKED)
        self.provider.send.assert_not_awaited()

    async def test_currency_changed_since_review_blocks_before_transport(self):
        self.property.currency_code = 'USD'
        await self.f.db.commit()
        self.assertEqual((await self.attempt([self.summary])).status, SalesActionStatus.BLOCKED)
        self.provider.send.assert_not_awaited()
