"""
Part 21.3 — Hard Constraint Engine
===================================
Applies deterministic pre-filtering to eliminate non-compliant properties.
Enforces:
- Active availability
- Hard budget ceiling with Decimal-safe Money comparisons
- Bedroom count thresholds
- Excluded developers/locations
"""
from decimal import Decimal
from datetime import datetime, timezone
import logging
from typing import List, Dict, Any, Tuple, Optional

from app.models.property_models import PropertyListing
from app.modules.property_recommendation.dto import NormalizedRequirementsDTO
from app.modules.property_recommendation.currency_converter import DecimalCurrencyConverter
from app.modules.global_.currencies.money import Money

logger = logging.getLogger(__name__)


class HardConstraintEngine:
    """
    Evaluates hard safety and eligibility constraints.
    """

    def __init__(self, fx_service: Optional[DecimalCurrencyConverter] = None):
        self.fx_service = fx_service or DecimalCurrencyConverter()

    def filter_candidates(
        self,
        candidates: List[PropertyListing],
        requirements: NormalizedRequirementsDTO,
        flexibility_pct: float = 10.0,
    ) -> Tuple[List[PropertyListing], List[Dict[str, Any]]]:
        """
        Filters out non-compliant listings.
        Returns: (valid_candidates, rejected_log)
        """
        valid_candidates: List[PropertyListing] = []
        rejected_log: List[Dict[str, Any]] = []

        max_budget = requirements.max_budget
        target_currency = requirements.currency.upper()

        # Hard budget ceiling using Decimal
        hard_ceiling_decimal = Decimal(str(max_budget or 0))
        if requirements.hard_budget_ceiling is not None:
            hard_ceiling_decimal = min(hard_ceiling_decimal, Decimal(str(requirements.hard_budget_ceiling)))

        for prop in candidates:
            reasons = []

            # 1. Availability Status Check
            prop_status = (prop.status or "").lower()
            if prop_status != "available":
                reasons.append(f"Status is '{prop.status}', expected active/available")
            now = datetime.now(timezone.utc)
            start, end = getattr(prop, 'listing_start', None), getattr(prop, 'listing_end', None)
            start = start.replace(tzinfo=timezone.utc) if start and start.tzinfo is None else start
            end = end.replace(tzinfo=timezone.utc) if end and end.tzinfo is None else end
            if (start and start > now) or (end and end <= now):
                reasons.append("LISTING_NOT_CURRENT: publication period unavailable")
            location = ' '.join(str(getattr(prop, key, '') or '') for key in ('locality', 'city', 'address')).lower()
            if any(area.lower() in location for area in requirements.excluded_areas):
                reasons.append("EXCLUDED_LOCATION: explicit buyer exclusion")
            if requirements.exclude_ground_floor and (prop.floor_number is None or prop.floor_number == 0):
                reasons.append("GROUND_FLOOR_EXCLUDED: floor unavailable or explicitly excluded")
            if requirements.require_furnished and (prop.furnishing or '').lower() not in {'furnished', 'fully_furnished'}:
                reasons.append("FURNISHING_REQUIRED: explicit furnishing requirement unavailable")
            if requirements.parking_mandatory and not (prop.parking_spaces or any(
                'parking' in str(a).lower() for a in (prop.amenities or []))):
                reasons.append("PARKING_REQUIRED: explicit parking requirement unavailable")
            if not hard_ceiling_decimal.is_finite() or hard_ceiling_decimal <= 0:
                reasons.append("PRICE_OR_BUDGET_UNKNOWN: positive finite budget required")
            if prop.price is None or not Decimal(str(prop.price)).is_finite() or Decimal(str(prop.price)) <= 0:
                reasons.append("PRICE_OR_BUDGET_UNKNOWN: positive finite price required")

            # 2. Decimal-safe Budget Ceiling Check
            if hard_ceiling_decimal.is_finite() and hard_ceiling_decimal > Decimal("0") and prop.price:
                try:
                    prop_curr = (getattr(prop, "currency_code", None) or "UNKNOWN").upper()
                    prop_money = Money.of(prop.price, prop_curr)

                    # Convert property price into target currency if different
                    converted_price = self.fx_service.convert(prop_money, target_currency).amount

                    if converted_price > hard_ceiling_decimal:
                        reasons.append(
                            f"Price ({prop.price:,.0f} {prop_curr} ~ {converted_price:,.0f} {target_currency}) "
                            f"exceeds budget ceiling ({hard_ceiling_decimal:,.0f} {target_currency})"
                        )
                except Exception as fx_err:
                    logger.warning(f"[HARD_FILTER] FX conversion check failed for property {prop.id}: {fx_err}")
                    reasons.append("FX_UNAVAILABLE: affordability cannot be established")

            # 3. Bedroom Threshold Check
            if requirements.min_bedrooms and getattr(prop, "bedrooms", None) is not None:
                if prop.bedrooms < requirements.min_bedrooms:
                    reasons.append(f"Bedrooms ({prop.bedrooms}) below required minimum ({requirements.min_bedrooms})")
                if prop.bedrooms > requirements.max_bedrooms + 2:
                    reasons.append(f"Bedrooms ({prop.bedrooms}) far exceeds required range ({requirements.max_bedrooms})")

            # 4. Excluded Locations / Developers Check
            if prop.locality and any(exc.lower() in prop.locality.lower() for exc in requirements.excluded_areas):
                reasons.append(f"Locality '{prop.locality}' is explicitly excluded by prospect")
            if prop.project_name and any(exc.lower() in prop.project_name.lower() for exc in requirements.excluded_developers):
                reasons.append(f"Developer/Project '{prop.project_name}' is explicitly excluded")

            if reasons:
                rejected_log.append({
                    "property_id": str(prop.id),
                    "title": prop.title,
                    "reasons": reasons,
                })
            else:
                valid_candidates.append(prop)

        logger.info(
            f"[HARD_CONSTRAINTS] Evaluated {len(candidates)} candidates → "
            f"{len(valid_candidates)} passed, {len(rejected_log)} rejected."
        )

        return valid_candidates, rejected_log
