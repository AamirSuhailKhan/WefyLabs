"""Prediction estimates unavailable pending validated model/evaluation evidence.

Current actor/workspace/contact access is checked before the availability error.
No old cache, invented fallback or unverified forecast is returned or persisted.
"""
from datetime import datetime
from typing import Any, Dict, List

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.predictive.access import require_lead
from app.modules.predictive.readiness import require_estimate_evidence


class LeadPredictionSurface:
    """
    Complete predictive intelligence surface for a single lead in the CRM.
    This is returned to the CRM and surfaced in the Lead 360 / Kanban card.
    """

    def __init__(
        self,
        lead_id: str,
        organization_id: str,
        conversion_probability: float,
        confidence_level: str,
        explanation_text: str,
        positive_drivers: List[Dict[str, Any]],
        negative_drivers: List[Dict[str, Any]],
        propensity_scores: Dict[str, Dict[str, Any]],
        next_best_actions: Dict[str, Any],
        prediction_id: str,
        model_version_tag: str,
        generated_at: datetime,
        valid_until: datetime,
    ):
        self.lead_id = lead_id
        self.organization_id = organization_id
        self.conversion_probability = conversion_probability
        self.confidence_level = confidence_level
        self.explanation_text = explanation_text
        self.positive_drivers = positive_drivers
        self.negative_drivers = negative_drivers
        self.propensity_scores = propensity_scores
        self.next_best_actions = next_best_actions
        self.prediction_id = prediction_id
        self.model_version_tag = model_version_tag
        self.generated_at = generated_at
        self.valid_until = valid_until

    def to_dict(self) -> Dict[str, Any]:
        return {
            "lead_id": self.lead_id,
            "organization_id": self.organization_id,
            "conversion_probability": self.conversion_probability,
            "conversion_probability_pct": round(self.conversion_probability * 100, 1),
            "confidence_level": self.confidence_level,
            "explanation_text": self.explanation_text,
            "positive_drivers": self.positive_drivers,
            "negative_drivers": self.negative_drivers,
            "propensity_scores": self.propensity_scores,
            "next_best_actions": self.next_best_actions,
            "prediction_id": self.prediction_id,
            "model_version_tag": self.model_version_tag,
            "generated_at": self.generated_at.isoformat(),
            "valid_until": self.valid_until.isoformat(),
        }


class CRMPredictionIntelligenceService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_lead_intelligence(self, lead_id: str, organization_id: str, force_refresh: bool = False, *, actor_id=None):
        await require_lead(self.db, lead_id, organization_id, actor_id)
        require_estimate_evidence()
