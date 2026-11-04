"""Reconcile runtime model columns missing from historical migrations.

Revision ID: 0053_runtime_column_parity
Revises: 0052_unit_hold_lifecycle

Exact semantic renames preserve data; additive fields use documented model
initial values. Legacy extra columns are retained. Transactional DDL can block
writes; use an authorized migration window and backup. No production execution.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0053_runtime_column_parity"
down_revision = "0052_unit_hold_lifecycle"
branch_labels = None
depends_on = None

# table, column, frozen PostgreSQL type, nullable, former name, backfill value
COLUMNS = [
    ('commitments', 'commitment', 'TEXT', False, 'statement', None),
    ('commitments', 'notes', 'TEXT', True, None, None),
    ('countries', 'address_format', 'JSONB', True, None, None),
    ('markets', 'business_hours', 'JSONB', True, None, None),
    ('market_configurations', 'config_json', 'JSONB', True, None, None),
    ('market_configurations', 'effective_from', 'TIMESTAMP WITH TIME ZONE', False, None, 'now()'),
    ('currencies', 'rounding', 'INTEGER', False, None, '0'),
    ('currencies', 'is_active', 'BOOLEAN', False, 'is_enabled', 'true'),
    ('exchange_rates', 'updated_at', 'TIMESTAMP WITH TIME ZONE', False, None, 'now()'),
    ('holiday_calendars', 'country_id', 'UUID', True, None, None),
    ('holiday_calendars', 'version', 'INTEGER', False, None, '1'),
    ('holidays', 'name_native', 'VARCHAR(100)', True, None, None),
    ('holidays', 'is_full_day', 'BOOLEAN', False, None, 'true'),
    ('holidays', 'is_recurring_annual', 'BOOLEAN', False, None, 'false'),
    ('translations', 'translation_key', 'VARCHAR(255)', False, 'key', None),
    ('translations', 'fallback_locale', 'VARCHAR(10)', True, None, None),
    ('translations', 'version', 'INTEGER', False, None, '1'),
    ('translations', 'status', 'VARCHAR(20)', False, None, "'active'"),
    ('property_fields', 'validation_rules', 'JSONB', True, None, None),
    ('property_fields', 'is_searchable', 'BOOLEAN', False, None, 'false'),
    ('property_fields', 'is_filterable', 'BOOLEAN', False, None, 'false'),
    ('property_fields', 'display_order', 'INTEGER', False, 'sort_order', '0'),
    ('property_fields', 'updated_at', 'TIMESTAMP WITH TIME ZONE', False, None, 'now()'),
    ('provider_health', 'provider_config_id', 'UUID', False, 'provider_configuration_id', None),
    ('provider_health', 'error_count_1h', 'INTEGER', False, None, '0'),
    ('provider_health', 'success_count_1h', 'INTEGER', False, None, '0'),
    ('provider_health', 'last_success_at', 'TIMESTAMP WITH TIME ZONE', True, None, None),
    ('provider_health', 'last_error_at', 'TIMESTAMP WITH TIME ZONE', True, None, None),
    ('provider_health', 'last_error_message', 'TEXT', True, 'error_message', None),
    ('provider_health', 'last_checked_at', 'TIMESTAMP WITH TIME ZONE', True, 'checked_at', None),
    ('provider_health', 'created_at', 'TIMESTAMP WITH TIME ZONE', False, None, 'now()'),
    ('provider_health', 'updated_at', 'TIMESTAMP WITH TIME ZONE', False, None, 'now()'),
    ('compliance_policies', 'owner', 'VARCHAR(255)', True, None, None),
    ('data_residency_policies', 'primary_region', 'VARCHAR(50)', False, 'storage_region', None),
    ('data_residency_policies', 'backup_region', 'VARCHAR(50)', True, None, None),
    ('data_residency_policies', 'allowed_processing_regions', 'JSONB', False, 'allowed_transfer_regions', "'[]'::jsonb"),
    ('data_residency_policies', 'sensitive_data_restrictions', 'JSONB', True, None, None),
    ('data_residency_policies', 'version', 'INTEGER', False, None, '1'),
    ('data_residency_policies', 'updated_at', 'TIMESTAMP WITH TIME ZONE', False, None, 'now()'),
    ('regional_pipelines', 'country_id', 'UUID', True, None, None),
    ('regional_pipelines', 'version', 'INTEGER', False, None, '1'),
    ('regional_pipeline_stages', 'stage_label', 'VARCHAR(100)', False, 'label', None),
    ('regional_pipeline_stages', 'stage_label_native', 'VARCHAR(100)', True, None, None),
    ('regional_pipeline_stages', 'order_index', 'INTEGER', False, 'sort_order', None),
    ('regional_pipeline_stages', 'allowed_next_stage_keys', 'JSONB', False, 'allowed_next_stages', "'[]'::jsonb"),
    ('regional_pipeline_stages', 'required_field_keys', 'JSONB', False, None, "'[]'::jsonb"),
    ('regional_pipeline_stages', 'sla_hours', 'INTEGER', True, None, None),
    ('regional_pipeline_stages', 'forecast_weight', 'NUMERIC(5, 2)', True, None, None),
    ('regional_pipeline_stages', 'stage_type', 'VARCHAR(20)', False, None, "'open'"),
    ('regional_pipeline_stages', 'updated_at', 'TIMESTAMP WITH TIME ZONE', False, None, 'now()'),
    ('market_rollouts', 'notes', 'TEXT', True, None, None),
    ('sales_pipelines', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('site_visits', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('real_estate_developers', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('real_estate_projects', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('project_phases', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('project_buildings', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('project_units', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('project_unit_status_logs', 'source', 'VARCHAR(50)', False, None, "'crm'"),
    ('project_unit_status_logs', 'observed_at', 'TIMESTAMP WITH TIME ZONE', False, None, 'now()'),
    ('project_price_books', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('channel_partners', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('cp_project_agreements', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('marketing_campaigns', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('marketing_assets', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('property_listing_publications', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('marketing_landing_pages', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('project_launches', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('customer_support_requests', 'deleted_by', 'VARCHAR(36)', True, None, None),
    ('ai_action_outcomes', 'override_category', 'VARCHAR(50)', True, None, None),
    ('ai_action_outcomes', 'override_feedback', 'TEXT', True, None, None),
    ('data_quality_issues', 'status', 'VARCHAR(20)', False, None, "'OPEN'"),
    ('data_quality_issues', 'owner', 'VARCHAR(36)', True, None, None),
    ('data_quality_issues', 'suggested_remediation', 'TEXT', True, None, None),
    ('data_quality_issues', 'acknowledged_at', 'TIMESTAMP WITH TIME ZONE', True, None, None),
    ('data_quality_issues', 'acknowledged_by', 'VARCHAR(36)', True, None, None),
    ('data_quality_issues', 'in_review_at', 'TIMESTAMP WITH TIME ZONE', True, None, None),
    ('data_quality_issues', 'in_review_by', 'VARCHAR(36)', True, None, None),
    ('data_quality_issues', 'ignored_reason', 'TEXT', True, None, None),
    ('data_quality_issues', 'reopened_at', 'TIMESTAMP WITH TIME ZONE', True, None, None),
]


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError("Runtime schema reconciliation requires PostgreSQL")
    op.execute("SET LOCAL lock_timeout = '5s'")
    inspector = sa.inspect(bind)
    columns = {table: {c["name"] for c in inspector.get_columns(table)} for table in {row[0] for row in COLUMNS}}
    for table, column, sql_type, nullable, former, default in COLUMNS:
        if column in columns[table]:
            continue
        if former and former in columns[table]:
            former_type = next(c["type"] for c in inspector.get_columns(table) if c["name"] == former)
            op.execute(sa.text(f'ALTER TABLE "{table}" RENAME COLUMN "{former}" TO "{column}"'))
            columns[table].remove(former)
            if sql_type == "JSONB" and isinstance(former_type, ARRAY):
                op.execute(sa.text(f'ALTER TABLE "{table}" ALTER COLUMN "{column}" DROP DEFAULT'))
                op.execute(sa.text(f'ALTER TABLE "{table}" ALTER COLUMN "{column}" TYPE JSONB USING to_jsonb("{column}")'))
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
