"""Reconcile legacy broker-keyed derived prospect records to their lead tenant.

Only the proven broker-id to organization-id legacy mapping is eligible.
No records are deleted and ambiguous ownership is left for explicit review.
"""
from alembic import op

revision = "0054_prospect_profile_tenancy"
down_revision = "0053_runtime_column_parity"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("""
        UPDATE prospect_intelligence_profiles AS profile
        SET organization_id = lead.organization_id::text, content_hash = NULL
        FROM leads AS lead
        WHERE profile.lead_id = lead.id::text
          AND lead.organization_id IS NOT NULL
          AND profile.organization_id = lead.broker_id::text
          AND profile.organization_id <> lead.organization_id::text
    """)
    op.execute("""
        UPDATE prospect_intelligence_history AS history
        SET organization_id = lead.organization_id::text
        FROM leads AS lead
        WHERE history.lead_id = lead.id::text
          AND lead.organization_id IS NOT NULL
          AND history.organization_id = lead.broker_id::text
          AND history.organization_id <> lead.organization_id::text
    """)


def downgrade():
    raise RuntimeError("Legacy tenant ambiguity must not be restored; use forward recovery")
