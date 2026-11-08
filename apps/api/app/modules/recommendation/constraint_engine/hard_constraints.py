"""
Hard Constraint Engine
======================
Applies deterministic pre-filtering on candidate properties.
Properties violating hard constraints are eliminated before scoring.
"""

import logging
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple
from app.models.property_models import PropertyListing
from app.models.recommendation_models import BuyerProfile
from app.modules.recommendation.scoring.FX_converter import FXConverter

logger = logging.getLogger(__name__)

class HardConstraintEngine:
    """
    Evaluates hard safety and eligibility constraints.
    """

    def __init__(self, fx_converter: Optional[FXConverter] = None):
        self.fx_converter = fx_converter or FXConverter()

    def filter_candidates(
        self,
        candidates: List[PropertyListing],
        buyer_profile: BuyerProfile,
        override_budget: Optional[float] = None
    ) -> Tuple[List[PropertyListing], List[Dict[str, Any]]]:
        """
        Filters out non-compliant listings.
        Returns: (valid_candidates, rejected_log)
        """
        valid_candidates: List[PropertyListing] = []
        rejected_log: List[Dict[str, Any]] = []

        target_max_budget = override_budget if override_budget is not None else buyer_profile.max_budget
        # A declared hard maximum is not expanded by a default flexibility heuristic.
        hard_max_budget = Decimal(str(target_max_budget or 0))

        for prop in candidates:
            reasons = []

            # 1. Availability Status Check
            if (prop.status or "").lower() != "available":
                reasons.append(f"Status is '{prop.status}', expected 'available'")

            # 2. Budget Ceiling Check (using FX converted AED value)
            try:
                price, _ = self.fx_converter.convert_money(prop.price, prop.currency, buyer_profile.currency)
                if not hard_max_budget.is_finite() or hard_max_budget <= 0 or not price.amount.is_finite() or price.amount <= 0:
                    reasons.append("PRICE_OR_BUDGET_UNKNOWN: positive finite amounts required")
                elif price.amount > hard_max_budget:
                    reasons.append("Price exceeds stated hard budget ceiling")
            except Exception:
                reasons.append("FX_UNAVAILABLE: affordability cannot be established")

            # 3. Bedroom Constraint Check
            if prop.bedrooms < buyer_profile.min_bedrooms:
                reasons.append(f"Bedrooms ({prop.bedrooms}) below required minimum ({buyer_profile.min_bedrooms})")
            if prop.bedrooms > buyer_profile.max_bedrooms + 1:
                reasons.append(f"Bedrooms ({prop.bedrooms}) exceeds maximum acceptable ({buyer_profile.max_bedrooms + 1})")

            # 4. Excluded Developer / Location Check
            if prop.project_name and prop.project_name in buyer_profile.excluded_developers:
                reasons.append(f"Project '{prop.project_name}' is in excluded developers list")
            if prop.locality and prop.locality in buyer_profile.excluded_locations:
                reasons.append(f"Locality '{prop.locality}' is in excluded locations list")

            if reasons:
                rejected_log.append({
                    "property_id": str(prop.id),
                    "title": prop.title,
                    "reasons": reasons
                })
            else:
                valid_candidates.append(prop)

        logger.info(
            f"[HARD_CONSTRAINTS] Evaluated {len(candidates)} candidates → "
            f"{len(valid_candidates)} passed, {len(rejected_log)} rejected."
        )

        return valid_candidates, rejected_log
