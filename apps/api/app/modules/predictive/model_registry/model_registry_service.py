"""Global predictive registry is unavailable pending validated artifact governance.

Retains the legacy call signatures so existing callers receive a bounded error.
No registration, approval, deployment, invented metric or traffic write occurs.
"""
from typing import Any, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.predictive.readiness import require_registry_evidence


class ModelRegistryService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_models(self, *, actor_id=None):
        await require_registry_evidence(self.db, actor_id)

    async def register_model_version(self, model_key: str, version_tag: str,
            algorithm_type: str, weights: Dict[str, Any], roc_auc: Optional[float] = None,
            brier_score: Optional[float] = None, *, actor_id=None):
        await require_registry_evidence(self.db, actor_id)

    async def approve_model_version(self, version_id: str, approved_by: Optional[str] = None,
            approval_notes: Optional[str] = None, *, actor_id=None):
        await require_registry_evidence(self.db, actor_id)

    async def deploy_model_version(self, version_id: str, deployment_mode: str = "PRODUCTION",
            traffic_pct: float = 100.0, *, actor_id=None):
        await require_registry_evidence(self.db, actor_id)
