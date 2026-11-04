"""Honest offline guard for legacy AI_DECISION workflow nodes.

This guard does not invoke a model and cannot establish calibrated confidence,
verified budget, matching inventory or autonomous execution authority.
"""

from dataclasses import dataclass
import math
from typing import Any, Dict, List, Optional


@dataclass
class AIDecisionResult:
    decision: str
    confidence: Optional[float]
    reason_codes: List[str]
    autonomous_allowed: bool
    requires_approval: bool
    requires_fallback: bool
    explanation: str
    evaluation_method: str = "DETERMINISTIC_REVIEW_GUARD"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision": self.decision,
            "confidence": round(self.confidence, 4)
            if self.confidence is not None
            else None,
            "reason_codes": self.reason_codes,
            "autonomous_allowed": self.autonomous_allowed,
            "requires_approval": self.requires_approval,
            "requires_fallback": self.requires_fallback,
            "explanation": self.explanation,
            "evaluation_method": self.evaluation_method,
            "provider_evidence_available": False,
        }


class AIDecisionEngine:
    @classmethod
    def evaluate_ai_decision(
        cls,
        decision_prompt: str,
        context: Dict[str, Any],
        confidence_threshold_auto: float = 0.85,
        confidence_threshold_approval: float = 0.60,
    ) -> AIDecisionResult:
        """Suggest review from supplied inputs, preserving unknown evidence.

        Threshold arguments remain for callers of the legacy interface. They
        cannot enable autonomy without an actual measured provider result.
        """
        nested = context.get("lead") if isinstance(context.get("lead"), dict) else {}
        raw_score = context.get("lead_score", nested.get("score"))
        try:
            score = (
                float(raw_score)
                if raw_score is not None and not isinstance(raw_score, bool)
                else None
            )
        except (TypeError, ValueError):
            score = None
        if score is None or not math.isfinite(score) or not 0 <= score <= 100:
            return AIDecisionResult(
                "INSUFFICIENT_EVIDENCE",
                None,
                ["NUMERIC_SCORE_UNAVAILABLE", "PROVIDER_EVIDENCE_UNAVAILABLE"],
                False,
                False,
                True,
                "No usable numeric score or provider evidence is available. Follow the fallback branch.",
            )
        viewing = "viewing" in decision_prompt.lower()
        if viewing and score >= 75 and context.get("has_budget") is True:
            decision = "REVIEW_VIEWING"
        elif viewing:
            decision = "REQUEST_MORE_DETAILS"
        else:
            decision = "REVIEW_QUALIFICATION" if score >= 70 else "REVIEW_NURTURE"
        return AIDecisionResult(
            decision,
            None,
            ["SUPPLIED_SCORE_RULE", "PROVIDER_EVIDENCE_UNAVAILABLE"],
            False,
            True,
            False,
            "A deterministic rule suggests human review. Budget, inventory and calibrated confidence have not been verified by this guard.",
        )
