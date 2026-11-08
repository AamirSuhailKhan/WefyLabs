"""Persist distinct buyer/agent visit evidence and truthful calendar sync state."""
from alembic import op
import sqlalchemy as sa

revision = '0060_visit_response_evidence'
down_revision = '0059_unknown_rec_evidence'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('scheduling_meetings',sa.Column('calendar_sync_status',sa.String(40),nullable=False,server_default='UNKNOWN'))
    op.create_table('visit_response_links',
        sa.Column('token_hash',sa.String(64),primary_key=True),
        sa.Column('organization_id',sa.Uuid(),sa.ForeignKey('organizations.id',ondelete='CASCADE'),nullable=False),
        sa.Column('meeting_id',sa.String(36),sa.ForeignKey('scheduling_meetings.id',ondelete='CASCADE'),nullable=False),
        sa.Column('lead_id',sa.Uuid(),sa.ForeignKey('leads.id',ondelete='CASCADE'),nullable=False),
        sa.Column('purpose',sa.String(30),nullable=False),sa.Column('resource_hash',sa.String(64),nullable=False),
        sa.Column('created_by',sa.Uuid(),sa.ForeignKey('brokers.id',ondelete='CASCADE'),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False),sa.Column('used_at',sa.DateTime(timezone=True)))
    op.create_index('ix_visit_link_org_meeting','visit_response_links',['organization_id','meeting_id'])
    op.create_table('visit_evidence',
        sa.Column('id',sa.String(36),primary_key=True),
        sa.Column('organization_id',sa.Uuid(),sa.ForeignKey('organizations.id',ondelete='CASCADE'),nullable=False),
        sa.Column('meeting_id',sa.String(36),sa.ForeignKey('scheduling_meetings.id',ondelete='CASCADE'),nullable=False),
        sa.Column('lead_id',sa.Uuid(),sa.ForeignKey('leads.id',ondelete='CASCADE'),nullable=False),
        sa.Column('kind',sa.String(40),nullable=False),sa.Column('resource_hash',sa.String(64),nullable=False),
        sa.Column('source',sa.String(40),nullable=False),
        sa.Column('actor_id',sa.Uuid(),sa.ForeignKey('brokers.id',ondelete='SET NULL')),
        sa.Column('response_link_hash',sa.String(64),sa.ForeignKey('visit_response_links.token_hash',ondelete='SET NULL')),
        sa.Column('supersedes_id',sa.String(36),sa.ForeignKey('visit_evidence.id',ondelete='SET NULL')),
        sa.Column('note',sa.String(500)),sa.Column('is_simulated',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.Column('observed_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('recorded_at',sa.DateTime(timezone=True),nullable=False))
    op.create_index('ix_visit_evidence_org_meeting_time','visit_evidence',['organization_id','meeting_id','recorded_at'])


def downgrade():
    connection=op.get_bind()
    if connection.scalar(sa.text('SELECT EXISTS (SELECT 1 FROM visit_evidence) OR EXISTS (SELECT 1 FROM visit_response_links)')):
        raise RuntimeError('Visit evidence or response links exist. Preserve them using backup/restore or a forward fix; destructive downgrade refused.')
    if connection.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM scheduling_meetings WHERE calendar_sync_status <> 'UNKNOWN')")):
        raise RuntimeError('Calendar sync evidence exists; destructive downgrade refused.')
    op.drop_table('visit_evidence');op.drop_table('visit_response_links')
    op.drop_column('scheduling_meetings','calendar_sync_status')
