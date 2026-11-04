"""Add composite index ix_leads_org_deleted_created for tenant lead pagination performance.

Revision ID: 0051_add_leads_org_deleted_created_index
Revises: 0050_broker_subscription_constraint_parity
Create Date: 2026-10-30 18:50:00.000000

Adds composite index on `leads` table:
  - ix_leads_org_deleted_created on (organization_id, deleted_at, created_at)
Optimizes multi-tenant lead queries filtering by organization, soft-delete status, and ordered by creation timestamp.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0051_add_leads_org_deleted_created_index"
down_revision: Union[str, None] = "0050_broker_subscription_constraint_parity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    indexes = [idx["name"] for idx in inspector.get_indexes("leads")]

    if "ix_leads_org_deleted_created" not in indexes:
        op.create_index(
            "ix_leads_org_deleted_created",
            "leads",
            ["organization_id", "deleted_at", "created_at"],
            unique=False
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    indexes = [idx["name"] for idx in inspector.get_indexes("leads")]

    if "ix_leads_org_deleted_created" in indexes:
        op.drop_index("ix_leads_org_deleted_created", table_name="leads")

