"""Periodic prediction jobs are unavailable until their authority/evidence exists."""
from app.celery_app import celery_app


@celery_app.task(name="app.modules.predictive.workers.predictive_tasks.refresh_active_lead_predictions", queue="prediction")
def refresh_active_lead_predictions():
    """No owner impersonation or unbounded lead scan for actorless jobs."""
    return {"status": "UNAVAILABLE", "refreshed_count": 0,
            "reason": "PREDICTIVE_REFRESH_ACTOR_CONTEXT_REQUIRED"}


@celery_app.task(name="app.modules.predictive.workers.predictive_tasks.recalculate_pipeline_revenue_forecasts", queue="forecast")
def recalculate_pipeline_revenue_forecasts():
    """No workspace scan or unvalidated revenue snapshot generation."""
    return {"status": "UNAVAILABLE", "reason": "PREDICTIVE_VALIDATION_EVIDENCE_REQUIRED"}


@celery_app.task(name="app.modules.predictive.workers.predictive_tasks.monitor_prediction_drift", queue="drift-monitoring")
def monitor_prediction_drift():
    """No synthetic baseline comparison presented as observed model drift."""
    return {"status": "UNAVAILABLE", "reason": "PREDICTIVE_VALIDATION_EVIDENCE_REQUIRED"}
