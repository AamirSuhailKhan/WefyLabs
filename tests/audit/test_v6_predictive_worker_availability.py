"""Unvalidated periodic predictions must stop before even opening a session."""
import unittest
from unittest.mock import patch

from app.modules.predictive.workers import predictive_tasks


class PredictiveWorkerAvailabilityTests(unittest.TestCase):
    def assert_no_database_or_estimate(self, task):
        with patch.object(predictive_tasks, 'async_session_factory',
                side_effect=AssertionError('Unsupported prediction job attempted a database session'), create=True) as local_factory, \
                patch('app.database.async_session_factory', side_effect=AssertionError('Unsupported prediction job attempted a database session')) as database_factory:
            result=task.run()
        local_factory.assert_not_called()
        database_factory.assert_not_called()
        self.assertEqual(result,{'status':'UNAVAILABLE','reason':'PREDICTIVE_VALIDATION_EVIDENCE_REQUIRED'})

    def test_revenue_job_cannot_scan_workspaces_or_store_unvalidated_forecasts(self):
        self.assert_no_database_or_estimate(predictive_tasks.recalculate_pipeline_revenue_forecasts)

    def test_drift_job_cannot_store_an_unvalidated_baseline_comparison(self):
        self.assert_no_database_or_estimate(predictive_tasks.monitor_prediction_drift)
