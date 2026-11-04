"""Allow hold history, enforce exclusive active holds, and scope retry keys.

Revision ID: 0052_unit_hold_lifecycle
Revises: 0051_add_leads_org_deleted_created_index

Transactional migration: takes write locks while replacing constraints/indexes.
Schedule an authorized maintenance window for large tables; no zero-downtime claim.
Conflicting active holds abort the transaction without deleting business records.
"""
from alembic import op
import sqlalchemy as sa

revision = "0052_unit_hold_lifecycle"
down_revision = "0051_add_leads_org_deleted_created_index"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    with op.batch_alter_table("unit_holds") as batch:
        batch.drop_constraint("uq_unit_hold_active_per_unit", type_="unique")
        for constraint in inspector.get_unique_constraints("unit_holds"):
            if constraint["column_names"] == ["idempotency_key"]:
                batch.drop_constraint(constraint["name"], type_="unique")
        batch.create_unique_constraint(
            "uq_unit_hold_idempotency_per_org", ["organization_id", "idempotency_key"]
        )
    # Metadata-created databases historically used a unique index for this key.
    for index in inspector.get_indexes("unit_holds"):
        if index["column_names"] == ["idempotency_key"] and index["unique"]:
            op.drop_index(index["name"], table_name="unit_holds")
            op.create_index(index["name"], "unit_holds", ["idempotency_key"])
    op.create_index(
        "uq_unit_hold_active_per_unit", "unit_holds", ["unit_id"], unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
        sqlite_where=sa.text("status = 'ACTIVE'"),
    )


def downgrade():
    # Restoring the former uniqueness rules can fail if new legitimate history
    # or cross-organization retry keys exist. Keep those records and fail safely.
    op.drop_index("uq_unit_hold_active_per_unit", table_name="unit_holds")
    with op.batch_alter_table("unit_holds") as batch:
        batch.drop_constraint("uq_unit_hold_idempotency_per_org", type_="unique")
        batch.create_unique_constraint("uq_unit_hold_active_per_unit", ["organization_id", "unit_id", "status"])
        batch.create_unique_constraint("unit_holds_idempotency_key_key", ["idempotency_key"])
