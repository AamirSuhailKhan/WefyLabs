"""Preserve bounded quota holds and uncertain provider handoffs."""
from alembic import op
import sqlalchemy as sa

revision='0061_quota_reservations'
down_revision='0060_visit_response_evidence'
branch_labels=None
depends_on=None


def upgrade():
    op.create_table('entitlement_reservations',
        sa.Column('id',sa.Uuid(),primary_key=True),
        sa.Column('organization_id',sa.Uuid(),sa.ForeignKey('organizations.id',ondelete='RESTRICT'),nullable=False),
        sa.Column('entitlement_key',sa.String(100),nullable=False),
        sa.Column('action_reference',sa.String(255),nullable=False),
        sa.Column('request_fingerprint',sa.String(64),nullable=False),
        sa.Column('billing_period_id',sa.Uuid(),sa.ForeignKey('billing_periods.id',ondelete='RESTRICT')),
        sa.Column('quantity',sa.Integer(),nullable=False),sa.Column('actual_quantity',sa.Integer()),
        sa.Column('status',sa.String(20),nullable=False,server_default='RESERVED'),
        sa.Column('consumption_id',sa.Uuid(),sa.ForeignKey('entitlement_consumptions.id',ondelete='RESTRICT')),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('submitted_at',sa.DateTime(timezone=True)),sa.Column('uncertain_at',sa.DateTime(timezone=True)),
        sa.Column('settled_at',sa.DateTime(timezone=True)),
        sa.Column('resolution_reason',sa.String(255)),
        sa.UniqueConstraint('organization_id','entitlement_key','action_reference',name='uq_entitlement_reservation_action'),
        sa.UniqueConstraint('consumption_id',name='uq_entitlement_reservation_consumption'),
        sa.CheckConstraint('quantity > 0',name='ck_entitlement_reservation_quantity'),
        sa.CheckConstraint('actual_quantity IS NULL OR (actual_quantity >= 0 AND actual_quantity <= quantity)',name='ck_entitlement_reservation_actual'),
        sa.CheckConstraint("status IN ('RESERVED','SUBMITTED','UNKNOWN','COMMITTED','RELEASED','EXPIRED')",name='ck_entitlement_reservation_state'),
        sa.CheckConstraint("(status = 'COMMITTED' AND actual_quantity IS NOT NULL AND consumption_id IS NOT NULL) OR (status <> 'COMMITTED' AND actual_quantity IS NULL AND consumption_id IS NULL)",name='ck_entitlement_reservation_settlement'),
        sa.CheckConstraint("status NOT IN ('SUBMITTED','UNKNOWN','COMMITTED') OR submitted_at IS NOT NULL",name='ck_entitlement_reservation_handoff'),
        sa.CheckConstraint('expires_at > created_at',name='ck_entitlement_reservation_expiry'))
    op.create_index('ix_entitlement_reservation_pressure','entitlement_reservations',
        ['organization_id','entitlement_key','billing_period_id','status','expires_at'])


def downgrade():
    if op.get_bind().scalar(sa.text('SELECT EXISTS (SELECT 1 FROM entitlement_reservations)')):
        raise RuntimeError('Quota reservation/handoff evidence exists; preserve it with backup/restore or a forward fix. Destructive downgrade refused.')
    op.drop_index('ix_entitlement_reservation_pressure',table_name='entitlement_reservations')
    op.drop_table('entitlement_reservations')
