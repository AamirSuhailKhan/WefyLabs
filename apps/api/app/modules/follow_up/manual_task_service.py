"""Record an internal task and its history under current contact authority."""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, StringConstraints, ValidationError

from app.infrastructure.security.lead_read_access import require_lead
from app.models.crm_models import Activity, Task


class ManualFollowupTaskInput(BaseModel):
    title: Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=255)]
    description: str | None = Field(default=None,max_length=2000)
    priority: Literal['low','normal','high','urgent'] = 'normal'
    days_delay: int = Field(default=1,strict=True,ge=0,le=365)


async def record_manual_followup(db,organization_id,actor_id,args):
    lead=await require_lead(db,args.get('lead_id'),organization_id,actor_id)
    org_id=str(uuid.UUID(str(organization_id)))
    lead_name=lead.name
    try:
        value=ManualFollowupTaskInput.model_validate(args)
    except ValidationError:
        raise HTTPException(422,'Invalid manual follow-up details',headers={'Cache-Control':'no-store'}) from None
    actor=uuid.UUID(str(actor_id))
    task=Task(id=str(uuid.uuid4()),organization_id=org_id,broker_id=actor,
        assigned_broker_id=actor,lead_id=lead.id,title=value.title,
        description=value.description,due_at=datetime.now(timezone.utc)+timedelta(days=value.days_delay),
        priority=value.priority,status='pending')
    try:
        db.add(task)
        await db.flush()
        db.add(Activity(organization_id=org_id,actor_id=actor,lead_id=lead.id,
            activity_type='followup_task_recorded',title='Follow-up task recorded',
            activity_data={'task_id':task.id,'origin':'COPILOT_CREATE_FOLLOWUP','actor_type':'AI_AGENT',
                'outreach_status':'NOT_REQUESTED','contact_permission':'NOT_ESTABLISHED'}))
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    await db.refresh(task)
    return {'task_id':task.id,'title':task.title,'due_at':task.due_at.isoformat() if task.due_at else None,
        'lead_name':lead_name,'outreach_status':'NOT_REQUESTED','_citation':f'Created Task #{task.id[:8]}'}
