import asyncio,json,uuid
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.communication_models import OmnichannelConversation,ChannelMessage
from app.models.lead import Lead
async def main():
    async with AsyncSessionLocal() as db:
        org='40e21c9f-6923-4b22-a1f0-422ff37e82a9'
        lead='7936a3c7-a580-4a40-9ef5-7a7a875360cc'
        parent=await db.scalar(select(Lead.id).where(Lead.id==uuid.UUID(lead),Lead.organization_id==uuid.UUID(org)))
        assert parent,'Synthetic lead missing'
        convo=OmnichannelConversation(organization_id=org,lead_id=lead,preferred_channel='webchat')
        db.add(convo);await db.flush()
        msg=ChannelMessage(conversation_id=convo.id,organization_id=org,lead_id=lead,channel='webchat',direction='inbound',sender_identifier='synthetic-storage-verification',content='Attachment verification parent')
        db.add(msg);await db.commit()
        print(json.dumps({'conversation_id':convo.id,'message_id':msg.id,'organization_id':org}))
asyncio.run(main())
