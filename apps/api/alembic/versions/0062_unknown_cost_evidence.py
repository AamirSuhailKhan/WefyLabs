"""Preserve unknown usage, unpriced costs and incomplete financial evidence."""
from alembic import op
import sqlalchemy as sa

revision='0062_unknown_cost_evidence'
down_revision='0061_quota_reservations'
branch_labels=None
depends_on=None

AI_COLUMNS={
    'ai_request_records':{'input_tokens':sa.Integer(),'output_tokens':sa.Integer(),'latency_ms':sa.Integer(),'cost':sa.Float()},
    'llm_usage':{'prompt_tokens':sa.Integer(),'completion_tokens':sa.Integer(),'total_tokens':sa.Integer(),
        'latency_ms':sa.Integer(),'cost_usd':sa.Float()},
}
SNAPSHOT_MONEY=['mrr','arr','gross_revenue','net_revenue','refunds','credits','payment_fees','ai_cost',
    'messaging_cost','storage_cost','other_cost','total_variable_cost','gross_profit']


def evidence_column(table,name,current_default):
    # Existing numbers keep their values; no historical zero is invented or
    # silently promoted to a verified observation.
    existing={column['name']:column for column in sa.inspect(op.get_bind()).get_columns(table)}
    if name not in existing:
        op.add_column(table,sa.Column(name,sa.String(32),nullable=False,server_default='LEGACY_UNVERIFIED'))
    elif existing[name]['nullable'] or not isinstance(existing[name]['type'],sa.String) or existing[name]['type'].length!=32:
        raise RuntimeError('Existing cost evidence column requires explicit schema reconciliation.')
    op.alter_column(table,name,server_default=current_default)


def upgrade():
    for table,columns in AI_COLUMNS.items():
        for name,type_ in columns.items():
            op.alter_column(table,name,existing_type=type_,nullable=True,server_default=None)
        evidence_column(table,'cost_status','UNKNOWN')
        evidence_column(table,'usage_status','UNKNOWN')
    for name,type_ in [('quantity',sa.Numeric(18,4)),('currency',sa.String(3))]:
        op.alter_column('cost_events',name,existing_type=type_,nullable=True,server_default=None)
    op.alter_column('cost_events','unit_cost',existing_type=sa.Numeric(20,4),type_=sa.Numeric(28,12),
        nullable=True,server_default=None)
    op.alter_column('cost_events','total_cost',existing_type=sa.Numeric(20,4),type_=sa.Numeric(24,8),
        nullable=True,server_default=None)
    evidence_column('cost_events','cost_status','UNKNOWN')
    for name in SNAPSHOT_MONEY:
        op.alter_column('unit_economics_snapshots',name,existing_type=sa.Numeric(20,4),nullable=True,server_default=None)
    op.alter_column('unit_economics_snapshots','gross_margin_pct',existing_type=sa.Numeric(7,4),nullable=True,server_default=None)
    evidence_column('unit_economics_snapshots','evidence_status','RECORDED_ONLY')


def downgrade():
    connection=op.get_bind()
    for table in [*AI_COLUMNS,'cost_events','unit_economics_snapshots']:
        if connection.execute(sa.text(f'SELECT 1 FROM {table} LIMIT 1')).first() is not None:
            raise RuntimeError('Cannot downgrade populated cost/usage evidence; restore a verified backup or fix forward.')
    op.drop_column('unit_economics_snapshots','evidence_status')
    for name in SNAPSHOT_MONEY:
        op.alter_column('unit_economics_snapshots',name,existing_type=sa.Numeric(20,4),nullable=False)
    op.alter_column('unit_economics_snapshots','gross_margin_pct',existing_type=sa.Numeric(7,4),nullable=False)
    op.drop_column('cost_events','cost_status')
    op.alter_column('cost_events','unit_cost',existing_type=sa.Numeric(28,12),type_=sa.Numeric(20,4),nullable=False)
    op.alter_column('cost_events','total_cost',existing_type=sa.Numeric(24,8),type_=sa.Numeric(20,4),nullable=False)
    op.alter_column('cost_events','quantity',existing_type=sa.Numeric(18,4),nullable=False)
    op.alter_column('cost_events','currency',existing_type=sa.String(3),nullable=False)
    for table,columns in AI_COLUMNS.items():
        op.drop_column(table,'usage_status');op.drop_column(table,'cost_status')
        for name,type_ in columns.items():
            op.alter_column(table,name,existing_type=type_,nullable=False)
