"""Current authority for workspace-wide legacy revenue reports."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.security.lead_read_access import denied, require_workspace
from app.infrastructure.security.rbac import Permission, Role, has_permission


async def require_report(db: AsyncSession, organization_id, actor_id):
    organization_id, actor_id, role = await require_workspace(db, organization_id, actor_id)
    if not has_permission(Role(role), Permission.AUDIT_READ):
        raise denied(403, "Workspace report permission required")
    return organization_id, actor_id


class WorkspaceReport:
    """Bind server actor context; recheck its current authority at each operation."""

    def __init__(self, db: AsyncSession, *, actor_id=None):
        self.db = db
        self.actor_id = actor_id

    async def _require_report(self, organization_id):
        return await require_report(self.db, organization_id, self.actor_id)
