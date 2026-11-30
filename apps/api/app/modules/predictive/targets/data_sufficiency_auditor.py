"""Predictive audit unavailable: counts/proxy labels are not model validation."""
from datetime import datetime
from typing import Any, Dict

from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.predictive.access import require_workspace
from app.modules.predictive.readiness import require_estimate_evidence
from app.modules.predictive.targets.target_definitions import TargetDefinition, PredictionMethod, ModelStatus


class DataSufficiencyGateResult:
    """Result of the data sufficiency gate for a single target."""

    def __init__(
        self,
        target_id: str,
        eligible_rows: int,
        positive_labels: int,
        negative_labels: int,
        gate_passed: bool,
        resolved_method: PredictionMethod,
        resolved_status: ModelStatus,
        reason: str,
        evaluated_at: datetime,
    ):
        self.target_id = target_id
        self.eligible_rows = eligible_rows
        self.positive_labels = positive_labels
        self.negative_labels = negative_labels
        self.class_balance_ratio = (
            positive_labels / eligible_rows if eligible_rows > 0 else 0.0
        )
        self.gate_passed = gate_passed
        self.resolved_method = resolved_method
        self.resolved_status = resolved_status
        self.reason = reason
        self.evaluated_at = evaluated_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target_id": self.target_id,
            "eligible_rows": self.eligible_rows,
            "positive_labels": self.positive_labels,
            "negative_labels": self.negative_labels,
            "class_balance_ratio": round(self.class_balance_ratio, 4),
            "gate_passed": self.gate_passed,
            "resolved_method": self.resolved_method.value,
            "resolved_status": self.resolved_status.value,
            "reason": self.reason,
            "evaluated_at": self.evaluated_at.isoformat(),
        }


class DataSufficiencyAuditor:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def audit_all_targets(self, organization_id: str, *, actor_id=None):
        await require_workspace(self.db, organization_id, actor_id)
        require_estimate_evidence()

    @staticmethod
    def _apply_gate(target: TargetDefinition, eligible: int, positive: int, negative: int,
            evaluated_at: datetime) -> DataSufficiencyGateResult:
        """Legacy explicit-count DTO compatibility; never asserts model readiness.

        These caller-provided counts are not collected observations or evidence
        of fitted calibration, independent labels or a validated model artifact.
        """
        return DataSufficiencyGateResult(target_id=target.target_id, eligible_rows=eligible,
            positive_labels=positive, negative_labels=negative, gate_passed=False,
            resolved_method=PredictionMethod.UNAVAILABLE, resolved_status=ModelStatus.UNAVAILABLE,
            reason=f'Unvalidated input counts: eligible={eligible}, positives={positive}, negatives={negative}. '
                'Independent label, artifact and evaluation evidence is unavailable.', evaluated_at=evaluated_at)
