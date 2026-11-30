"""Explicitly unavailable operations until evidence contracts are implemented."""
from fastapi import HTTPException
from sqlalchemy import select

from app.config import settings
from app.models.broker import Broker
from app.models.predictive_models import PredictionInferenceRecord
from app.modules.predictive.access import denied, identifier, require_lead, require_workspace


def unavailable(code: str, message: str) -> HTTPException:
    return HTTPException(503, {'code': code, 'message': message}, headers={'Cache-Control': 'no-store'})


def require_estimate_evidence():
    """No flag or historical numeric row substitutes for validated estimates."""
    raise unavailable('PREDICTIVE_VALIDATION_EVIDENCE_REQUIRED',
        'Prediction estimates are unavailable because validated model and evaluation evidence is not established.')


async def require_platform_actor(db, actor_id):
    """Global registry authority cannot come from a tenant role or body label."""
    actor = identifier(actor_id)
    broker = await db.scalar(select(Broker).where(Broker.id == actor,
        Broker.onboarding_status != 'SUSPENDED').with_for_update(read=True)
        .execution_options(populate_existing=True))
    allowed = {email.strip().casefold() for email in settings.SUPER_ADMIN_EMAILS if email.strip()}
    if broker is None or not broker.email or broker.email.casefold() not in allowed:
        raise denied(403, 'Current platform authority is required for the global predictive registry')
    return broker


async def require_prediction(db, prediction_id, organization_id, actor_id):
    org, _, _ = await require_workspace(db, organization_id, actor_id)
    record = await db.scalar(select(PredictionInferenceRecord).where(
        PredictionInferenceRecord.id == str(prediction_id),
        PredictionInferenceRecord.organization_id == str(org),
        PredictionInferenceRecord.entity_type == 'LEAD',
    ).with_for_update(read=True).execution_options(populate_existing=True))
    if record is None:
        raise denied(404, 'Predictive contact unavailable')
    await require_lead(db, record.entity_id, org, actor_id)
    return record


async def require_registry_evidence(db, actor_id):
    await require_platform_actor(db, actor_id)
    # Existing rows and caller-supplied metric values have no validated artifact
    # or evaluation/approval provenance contract. A status string is insufficient.
    raise unavailable('PREDICTIVE_REGISTRY_EVIDENCE_REQUIRED',
        'Model registration, governance and registry results are unavailable pending validated artifact and evaluation evidence.')
