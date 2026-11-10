"""Create real exact-content review evidence for synthetic legacy follow-up cases."""
import uuid

from app.modules.communication.channels import Channel
from app.modules.sales_action.dto import SalesActionDecisionDTO
from app.modules.sales_action.taxonomies import CommunicationChannel,SalesActionStatus,SalesActionType
from tests.test_master_delivery_replay import reviewed


async def reviewed_execution_facts(db,broker,execution):
    if not execution.message_body:return []
    channel=Channel.normalize(execution.channel)
    decision=SalesActionDecisionDTO(action_id=str(uuid.uuid4()),lead_id=execution.lead_id,
        organization_id=execution.organization_id,action_type=SalesActionType.ASK_QUALIFICATION,
        status=SalesActionStatus.HUMAN_REVIEW,reason='Synthetic explicit follow-up review',
        recommended_channel=CommunicationChannel.IN_APP if channel is Channel.WEB else CommunicationChannel(channel.value.upper()),
        draft_message_body=execution.message_body,draft_message_subject=execution.message_subject,
        scheduled_for_utc=execution.scheduled_for_utc)
    decision=await reviewed(db,broker,decision)
    return [{'approved_decision':decision.model_dump(mode='json')}]
