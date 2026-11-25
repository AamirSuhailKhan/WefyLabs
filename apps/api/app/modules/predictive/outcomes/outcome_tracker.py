"""Predictive outcomes cannot turn caller assertions into verified ground truth."""
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.predictive.readiness import require_prediction, unavailable


class OutcomeTrackerService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def record_prediction_outcome(self, prediction_id: str, actual_outcome: str,
            outcome_revenue_aed: Optional[float] = None, *, organization_id=None, actor_id=None):
        await require_prediction(self.db, prediction_id, organization_id, actor_id)
        # Neither an arbitrary outcome label nor a completed meeting is independent
        # evidence. This legacy schema cannot retain the required proof/correction
        # provenance and explicit money/currency contract. Preserve history unchanged.
        raise unavailable('PREDICTIVE_OUTCOME_EVIDENCE_REQUIRED',
            'Prediction outcome recording is unavailable pending scoped outcome evidence and provenance support.')
