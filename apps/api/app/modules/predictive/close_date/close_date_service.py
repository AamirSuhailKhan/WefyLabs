"""Prediction estimates unavailable pending validated model/evaluation evidence.

Current actor/workspace/contact access is checked before the availability error.
No old cache, invented fallback or unverified forecast is returned or persisted.
"""
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.predictive.access import require_lead
from app.modules.predictive.readiness import require_estimate_evidence


class CloseDatePredictionService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def predict_close_date(self, lead_id: str, organization_id: str, *, actor_id=None):
        await require_lead(self.db, lead_id, organization_id, actor_id)
        require_estimate_evidence()
