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


async def require_advanced_unavailable(db: AsyncSession, organization_id, actor_id):
    """Check current authority before withholding an unreviewed advanced surface."""
    await require_report(db, organization_id, actor_id)
    raise denied(503, "Advanced revenue analytics unavailable: source authority, currency, lineage and outcome contracts are not validated.")


class UnavailableWorkspaceReport(WorkspaceReport):
    """Bound server actor only; event actor metadata never grants authority."""

    async def _unavailable(self, organization_id):
        await require_advanced_unavailable(self.db, organization_id, self.actor_id)
