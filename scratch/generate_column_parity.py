import json,sys,enum
from pathlib import Path
sys.path.insert(0,str(Path('apps/api').resolve()))
from sqlalchemy.dialects import postgresql
from app.database import Base
import app.models
missing=json.loads(Path('scratch/master-schema-diff.json').read_text())['missing_columns']
renames={
 'commitments':{'commitment':'statement'},
 'currencies':{'is_active':'is_enabled'},
 'translations':{'translation_key':'key'},
 'provider_health':{'provider_config_id':'provider_configuration_id','last_error_message':'error_message','last_checked_at':'checked_at'},
 'data_residency_policies':{'primary_region':'storage_region','allowed_processing_regions':'allowed_transfer_regions'},
 'regional_pipeline_stages':{'stage_label':'label','order_index':'sort_order','allowed_next_stage_keys':'allowed_next_stages'},
 'property_fields':{'display_order':'sort_order'},
}
rows=[]
for name,cols in missing.items():
 t=Base.metadata.tables[name]
 for desc in cols:
  c=t.c[desc['column']]
  default=None
  if c.default and c.default.is_scalar:
   v=c.default.arg
   if isinstance(v,enum.Enum): v=v.value
   if isinstance(v,bool): default='true' if v else 'false'
   elif isinstance(v,(int,float)): default=str(v)
   elif isinstance(v,str): default="'"+v.replace("'","''")+"'"
  if c.name in {'created_at','updated_at','observed_at','effective_from'}: default='now()'
  if c.name in {'allowed_processing_regions','allowed_next_stage_keys','required_field_keys'}: default="'[]'::jsonb"
  if c.name=='status' and name=='translations': default="'active'"
  rows.append((name,c.name,c.type.compile(dialect=postgresql.dialect()),c.nullable,renames.get(name,{}).get(c.name),default))
header='''"""Reconcile runtime model columns missing from historical migrations.

Revision ID: 0053_runtime_column_parity
Revises: 0052_unit_hold_lifecycle

Exact semantic renames preserve data; additive fields use documented model
initial values. Legacy extra columns are retained. Transactional DDL can block
writes; use an authorized migration window and backup. No production execution.
"""
from alembic import op
import sqlalchemy as sa

revision = "0053_runtime_column_parity"
down_revision = "0052_unit_hold_lifecycle"
branch_labels = None
depends_on = None

# table, column, frozen PostgreSQL type, nullable, former name, backfill value
COLUMNS = '''
body=repr(rows)
footer='''


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError("Runtime schema reconciliation requires PostgreSQL")
    op.execute("SET LOCAL lock_timeout = '5s'")
    inspector = sa.inspect(bind)
    columns = {table: {c["name"] for c in inspector.get_columns(table)} for table, *_ in COLUMNS}
    for table, column, sql_type, nullable, former, default in COLUMNS:
        if column in columns[table]:
            continue
        if former and former in columns[table]:
            op.execute(sa.text(f'ALTER TABLE "{table}" RENAME COLUMN "{former}" TO "{column}"'))
            columns[table].remove(former)
        else:
            op.execute(sa.text(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {sql_type}'))
            if table == "market_configurations" and column == "config_json" and "additional_config" in columns[table]:
                op.execute("UPDATE market_configurations SET config_json = additional_config")
            if default and not nullable:
                op.execute(sa.text(f'UPDATE "{table}" SET "{column}" = {default} WHERE "{column}" IS NULL'))
        if not nullable:
            if default:
                op.execute(sa.text(f'UPDATE "{table}" SET "{column}" = {default} WHERE "{column}" IS NULL'))
            op.execute(sa.text(f'ALTER TABLE "{table}" ALTER COLUMN "{column}" SET NOT NULL'))
        columns[table].add(column)


def downgrade():
    # Keep user/business data. An app rollback is safe with additive columns;
    # schema rollback needs an explicitly reviewed compatibility migration.
    raise RuntimeError("Data-preserving forward recovery required for 0053; restore an authorized backup for full rollback")
'''
# readable one-row-per-column, reviewable frozen values
body='[\n'+''.join('    '+repr(row)+',\n' for row in rows)+']'
Path('apps/api/alembic/versions/0053_runtime_column_parity.py').write_text(header+body+footer,encoding='utf-8')
print('Generated',len(rows),'explicit column reconciliations')
