"""Current contact authority before withholding unvalidated legacy automation."""
from typing import NoReturn
from fastapi import HTTPException
from app.infrastructure.security.lead_read_access import require_lead


async def unavailable_legacy_automation(db,organization_id,actor_id,lead_id) -> NoReturn:
    await require_lead(db,lead_id,organization_id,actor_id)
    raise HTTPException(503,{
        'code':'LEGACY_AUTOMATION_UNAVAILABLE',
        'message':'Automation state and legacy controls are unavailable. Use supervised Recovery to review actions and recorded outcomes.',
        'automation_status':'UNKNOWN','evaluation_status':'UNAVAILABLE','queued_work_status':'NOT_EVALUATED',
    },headers={'Cache-Control':'no-store'})


async def unavailable_legacy_stop(db,organization_id,actor_id,lead_id) -> NoReturn:
    """An operator tool call is not evidence of a customer's withdrawal request."""
    await require_lead(db,lead_id,organization_id,actor_id)
    raise HTTPException(503,{
        'code':'LEGACY_STOP_UNAVAILABLE',
        'message':'This legacy control is unavailable. No customer withdrawal or queue cancellation was recorded by this endpoint.',
        'withdrawal_status':'NOT_RECORDED_BY_THIS_ENDPOINT','queued_work_status':'NOT_EVALUATED',
    },headers={'Cache-Control':'no-store'})
