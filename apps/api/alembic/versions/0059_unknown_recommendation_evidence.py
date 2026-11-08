"""Allow unknown recommendation confidence and verification timestamps.

Existing rows are retained as historical, unvalidated legacy markers. New
recommendations record NULL unless there is actual supporting evidence.
"""
from alembic import op
import sqlalchemy as sa

revision = '0059_unknown_rec_evidence'
down_revision = '0058_explicit_schema_defaults'
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column('recommendation_items', 'recommendation_confidence', existing_type=sa.Float(),
                    nullable=True, server_default=None)
    op.alter_column('recommendation_items', 'inventory_verified_at', existing_type=sa.DateTime(timezone=True),
                    nullable=True, server_default=None)


def downgrade():
    unknown = op.get_bind().execute(sa.text('SELECT count(*) FROM recommendation_items WHERE '
        'recommendation_confidence IS NULL OR inventory_verified_at IS NULL')).scalar_one()
    if unknown:
        raise RuntimeError('Downgrade would invent evidence for unknown rows. Restore the pre-migration '
                           'backup or retain the nullable schema; no automatic backfill is permitted.')
    op.alter_column('recommendation_items', 'recommendation_confidence', existing_type=sa.Float(), nullable=False)
    op.alter_column('recommendation_items', 'inventory_verified_at', existing_type=sa.DateTime(timezone=True), nullable=False)
