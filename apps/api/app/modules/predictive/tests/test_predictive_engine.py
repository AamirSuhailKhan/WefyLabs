"""
Comprehensive Test Suite for Predictive Analytics & MLOps Engine
=================================================================
Tests:
1. Time-aware feature store & target data leakage prevention
2. Platt scaling calibration, Brier score & ECE evaluation
3. Calibrated conversion prediction & SHAP feature attributions
4. Close date forecasting & realistic range intervals
5. Multi-horizon pipeline revenue & commission forecasting
6. Property demand & inventory shortage detection
7. Non-destructive What-If revenue scenario simulator
8. Ground truth outcome recording & reconciliation
9. Population Stability Index (PSI) drift monitoring
10. Model Registry lifecycle, approval gates & canary rollout
"""

import pytest
import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from app.models.lead import Lead
from app.models.property_models import PropertyListing
from app.modules.predictive.models.calibrated_conversion_model import CalibratedConversionModel
from app.modules.predictive.calibration.calibration_engine import CalibrationEngine
from app.modules.predictive.close_date.close_date_service import CloseDatePredictionService
from app.modules.predictive.revenue.revenue_forecast_service import RevenueForecastService
from app.modules.predictive.demand.demand_forecast_service import DemandForecastService
from app.modules.predictive.scenarios.scenario_simulator import ScenarioSimulator
from app.modules.predictive.drift.drift_monitor import DriftMonitorService
from app.modules.predictive.outcomes.outcome_tracker import OutcomeTrackerService
from app.modules.predictive.model_registry.model_registry_service import ModelRegistryService


@pytest.fixture
def mock_db():
    db = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    return db


class TestCalibrationEngine:
    """Test probability calibration formulas and error metrics."""

    def test_platt_scaling(self):
        # Raw probability of 0.50 with neutral params should return ~0.50
        scaled = CalibrationEngine.platt_scale(0.50, a=1.0, b=0.0)
        assert 0.45 <= scaled <= 0.55

        # Extreme raw probability calibration smoothing
        scaled_high = CalibrationEngine.platt_scale(0.99, a=0.8, b=-0.1)
        assert scaled_high < 0.99

    def test_brier_score_calculation(self):
        # Perfect predictions
        perfect_brier = CalibrationEngine.calculate_brier_score([1.0, 0.0, 1.0], [1.0, 0.0, 1.0])
        assert perfect_brier == 0.0

        # Sub-optimal predictions
        brier = CalibrationEngine.calculate_brier_score([0.8, 0.2, 0.6], [1.0, 0.0, 0.0])
        assert brier > 0.0

    def test_ece_calculation(self):
        preds = [0.1, 0.2, 0.8, 0.9]
        labels = [0.0, 0.0, 1.0, 1.0]
        ece, bins = CalibrationEngine.calculate_ece(preds, labels, num_bins=5)
        assert ece >= 0.0
        assert len(bins) == 5


class TestConversionModelAndSHAP:
    """Test calibrated conversion model and SHAP feature attributions."""

    def test_calibrated_conversion_model_inference(self):
        model = CalibratedConversionModel("v1.0.0")

        feature_vector = {
            "lead_id": str(uuid.uuid4()),
            "attended_viewings_count": 2,
            "cancelled_viewings_count": 0,
            "customer_response_ratio": 0.9,
            "hours_since_last_activity": 6.0,
            "lead_score_points": 85.0,
            "has_budget": True,
            "has_preferred_location": True,
            "activity_count": 8,
            "inbound_message_count": 6,
        }

        res = model.predict(feature_vector, feature_vector["lead_id"])
        assert res.prediction_type == "CONVERSION"
        assert res.calibrated_probability > 0.50  # Highly qualified buyer
        assert res.confidence_level == "HIGH"
        assert len(res.explanation.positive_drivers) >= 1
        assert "viewing" in res.explanation.summary_markdown.lower()

    def test_cold_lead_conversion_inference(self):
        model = CalibratedConversionModel("v1.0.0")

        feature_vector = {
            "lead_id": str(uuid.uuid4()),
            "attended_viewings_count": 0,
            "cancelled_viewings_count": 1,
            "customer_response_ratio": 0.1,
            "hours_since_last_activity": 120.0,  # 5 days inactive
            "lead_score_points": 20.0,
            "has_budget": False,
            "has_preferred_location": False,
            "activity_count": 1,
            "inbound_message_count": 0,
        }

        res = model.predict(feature_vector, feature_vector["lead_id"])
        assert res.calibrated_probability < 0.40  # Cold lead
        assert res.confidence_level == "LOW"
        assert len(res.explanation.negative_drivers) >= 1


class TestCloseDatePrediction:
    """Test expected close date and sales cycle duration forecasting."""

    @pytest.mark.asyncio
    async def test_predict_close_date_hot_lead(self, mock_db):
        service = CloseDatePredictionService(mock_db)
        lead_id = str(uuid.uuid4())

        fake_lead = Lead(
            id=uuid.UUID(lead_id),
            name="Investor Test",
            pipeline_stage="negotiation",
            score="hot",
            budget_max=5_000_000.0,
            created_at=datetime.now(timezone.utc) - timedelta(days=10)
        )

        mock_res = MagicMock()
        mock_res.scalar_one_or_none.return_value = fake_lead
        mock_db.execute.return_value = mock_res

        # Algorithm-only MockDB fixture. Real JWT/PG access is tested separately
        # in tests/audit/test_v6_predictive_boundary.py.
        org_id, actor_id = str(uuid.uuid4()), uuid.uuid4()
        with patch('app.modules.predictive.close_date.close_date_service.require_lead',
                   new=AsyncMock(return_value=fake_lead)) as access:
            pred = await service.predict_close_date(lead_id, org_id, actor_id=actor_id)
        access.assert_awaited_once_with(mock_db, lead_id, org_id, actor_id)
        assert pred.expected_sales_cycle_days <= 10
        assert pred.expected_close_date_utc > datetime.now(timezone.utc)
        assert pred.range_earliest_date_utc <= pred.expected_close_date_utc <= pred.range_latest_date_utc
        assert pred.market_segment == "luxury"
        assert pred.confidence >= 0.85


class TestRevenueForecasting:
    """Test multi-horizon pipeline forecasting and scenario bounds."""

    @pytest.mark.asyncio
    async def test_calculate_revenue_forecast_30d(self, mock_db):
        service = RevenueForecastService(mock_db)

        fake_leads = [
            Lead(id=uuid.uuid4(), pipeline_stage="new", budget_max=1_000_000.0),
            Lead(id=uuid.uuid4(), pipeline_stage="viewing", budget_max=3_000_000.0),
            Lead(id=uuid.uuid4(), pipeline_stage="negotiation", budget_max=5_000_000.0),
        ]

        mock_res = MagicMock()
        mock_res.scalars.return_value.all.return_value = fake_leads
        mock_db.execute.return_value = mock_res

        forecast = await service.calculate_revenue_forecast("org_test", horizon="30_DAYS")
        assert forecast.total_pipeline_value == 9_000_000.0
        assert forecast.expected_revenue > 0
        assert forecast.conservative_revenue < forecast.expected_revenue < forecast.optimistic_revenue
        assert forecast.expected_commission == round(forecast.expected_revenue * 0.02, 2)


class TestWhatIfSimulator:
    """Test non-destructive What-If revenue simulations."""

    @pytest.mark.asyncio
    async def test_simulate_conversion_improvement(self, mock_db):
        simulator = ScenarioSimulator(mock_db)

        fake_leads = [
            Lead(id=uuid.uuid4(), pipeline_stage="qualified", budget_max=4_000_000.0),
            Lead(id=uuid.uuid4(), pipeline_stage="negotiation", budget_max=6_000_000.0),
        ]
        mock_res = MagicMock()
        mock_res.scalars.return_value.all.return_value = fake_leads
        mock_db.execute.return_value = mock_res

        scenario = await simulator.simulate_scenario(
            organization_id="org_test",
            scenario_name="10% Conversion Boost + 50% Faster Response",
            conversion_rate_delta_pct=10.0,
            response_time_reduction_pct=50.0,
            lead_volume_delta_pct=0.0
        )

        assert scenario.simulated_revenue_aed > scenario.baseline_revenue_aed
        assert scenario.revenue_delta_aed > 0
        assert scenario.projected_commission_delta_aed > 0


class TestDemandForecast:
    """Test locality property demand and shortage detection."""

    @pytest.mark.asyncio
    async def test_demand_forecast_surging_market(self, mock_db):
        service = DemandForecastService(mock_db)

        fake_leads = [
            Lead(id=uuid.uuid4(), pipeline_stage="qualified", preferred_locations=["Dubai Marina", "Downtown"])
            for _ in range(8)
        ]
        fake_props = [
            PropertyListing(
                id=uuid.uuid4(),
                broker_id=uuid.uuid4(),
                title="Apt",
                description="Luxury Marina Apt",
                price=2_500_000.0,
                built_up_area_sqft=1200.0,
                locality="Dubai Marina",
                status="available"
            )
            for _ in range(2)
        ]

        def exec_side_effect(stmt):
            m = MagicMock()
            sql_str = str(stmt).lower()
            if "from leads" in sql_str:
                m.scalars.return_value.all.return_value = fake_leads
            elif "from property_listings" in sql_str:
                m.scalars.return_value.all.return_value = fake_props
            return m

        mock_db.execute.side_effect = exec_side_effect

        demand = await service.calculate_demand_forecast("org_test", "Dubai Marina")
        assert demand.demand_supply_ratio >= 2.0
        assert demand.shortage_risk_detected is True
        assert demand.predicted_demand_trend == "SURGING"


class TestDriftMonitoring:
    """Test Population Stability Index (PSI) drift monitoring."""

    def test_psi_calculation(self):
        base = [0.20, 0.30, 0.30, 0.20]
        # Identical distribution -> PSI = 0
        assert DriftMonitorService.calculate_psi(base, base) == 0.0

        # Substantial shift
        shifted = [0.05, 0.15, 0.40, 0.40]
        psi = DriftMonitorService.calculate_psi(base, shifted)
        assert psi > 0.10

    @pytest.mark.asyncio
    async def test_drift_monitor_service(self, mock_db):
        service = DriftMonitorService(mock_db)
        record = await service.evaluate_prediction_drift("v1.0.0")
        assert record.model_version_tag == "v1.0.0"
        assert record.psi_score >= 0.0
        assert mock_db.commit.called


class TestOutcomeTracker:
    """Legacy outcome assertions cannot create verified observations."""

    @pytest.mark.asyncio
    async def test_actorless_outcome_is_denied_before_effects(self, mock_db):
        from fastapi import HTTPException
        service = OutcomeTrackerService(mock_db)
        with pytest.raises(HTTPException) as error:
            await service.record_prediction_outcome(str(uuid.uuid4()), "CONVERTED", 3_000_000.0)
        assert error.value.status_code == 403
        mock_db.execute.assert_not_awaited()
        mock_db.commit.assert_not_awaited()
        mock_db.add.assert_not_called()


class TestModelRegistry:
    """Unavailable legacy governance must not manufacture metrics or effects."""

    @pytest.mark.asyncio
    async def test_actorless_model_lifecycle_is_denied_before_effects(self, mock_db):
        from fastapi import HTTPException
        registry = ModelRegistryService(mock_db)
        for operation, args in [
            (registry.list_models, ()),
            (registry.register_model_version, ("lead_conversion", "synthetic", "UNVALIDATED", {})),
            (registry.approve_model_version, (str(uuid.uuid4()), "Untrusted caller label")),
            (registry.deploy_model_version, (str(uuid.uuid4()), "CANARY", 15.0)),
        ]:
            with pytest.raises(HTTPException) as error:
                await operation(*args)
            assert error.value.status_code == 403
        mock_db.execute.assert_not_awaited()
        mock_db.commit.assert_not_awaited()
        mock_db.add.assert_not_called()
