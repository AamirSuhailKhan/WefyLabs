"""Reconcile native types and declared integrity without fabricating legacy data.

Frozen specifications follow 0055. Required values, uniqueness and parent rows
are checked before DDL. Incompatible existing data aborts the upgrade for review.
JSON/array values are preserved as JSONB, string/numeric capacities only widen,
and audit timestamps stay required. Run in a reviewed migration window: these
transactional changes acquire table locks. No hosted execution is implied.
"""

import json
import re

import sqlalchemy as sa
from alembic import op

revision = "0056_runtime_schema_integrity"
down_revision = "0055_native_knowledge_vectors"
branch_labels = None
depends_on = None


JSONB_COLUMNS = json.loads(r"""
[
  {
    "table": "property_listings",
    "column": "marketing_highlights",
    "old_type": "json",
    "array": false
  },
  {
    "table": "conversation_states",
    "column": "tools_called",
    "old_type": "json",
    "array": false
  },
  {
    "table": "conversation_states",
    "column": "metadata_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "qualification_profiles",
    "column": "preferred_locations",
    "old_type": "json",
    "array": false
  },
  {
    "table": "qualification_profiles",
    "column": "preferred_amenities",
    "old_type": "json",
    "array": false
  },
  {
    "table": "conversation_summaries",
    "column": "key_facts_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "conversation_summaries",
    "column": "objections_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "conversation_summaries",
    "column": "buying_signals_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "conversation_summaries",
    "column": "properties_discussed_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "tool_executions",
    "column": "input_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "tool_executions",
    "column": "output_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "prompt_versions",
    "column": "variables_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "decision_records",
    "column": "alternative_actions_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "escalations",
    "column": "qualification_snapshot_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "escalations",
    "column": "conversation_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "escalations",
    "column": "recommended_actions_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "escalations",
    "column": "pending_questions_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "agent_configurations",
    "column": "enabled_channels_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "agent_configurations",
    "column": "strategy_overrides_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_sources",
    "column": "config",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_chunks",
    "column": "table_data",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_embeddings",
    "column": "embedding_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_facts",
    "column": "value_json",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_queries",
    "column": "entities_extracted",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_queries",
    "column": "filters_applied",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_queries",
    "column": "knowledge_types_queried",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_feedback",
    "column": "document_ids_flagged",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_feedback",
    "column": "chunk_ids_flagged",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_providers",
    "column": "config",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_processing_jobs",
    "column": "result_summary",
    "old_type": "json",
    "array": false
  },
  {
    "table": "knowledge_deletion_jobs",
    "column": "audit_metadata",
    "old_type": "json",
    "array": false
  },
  {
    "table": "follow_up_policies",
    "column": "automation_settings",
    "old_type": "json",
    "array": false
  },
  {
    "table": "follow_up_rules",
    "column": "action_config",
    "old_type": "json",
    "array": false
  },
  {
    "table": "follow_up_rules",
    "column": "conditions",
    "old_type": "json",
    "array": false
  },
  {
    "table": "follow_up_automation_events",
    "column": "execution_details",
    "old_type": "json",
    "array": false
  },
  {
    "table": "countries",
    "column": "supported_currency_codes",
    "old_type": "character varying(3)[]",
    "array": true
  },
  {
    "table": "countries",
    "column": "supported_timezones",
    "old_type": "character varying(100)[]",
    "array": true
  },
  {
    "table": "countries",
    "column": "supported_language_codes",
    "old_type": "character varying(10)[]",
    "array": true
  },
  {
    "table": "markets",
    "column": "language_codes",
    "old_type": "character varying(10)[]",
    "array": true
  },
  {
    "table": "markets",
    "column": "weekend_days",
    "old_type": "integer[]",
    "array": true
  },
  {
    "table": "markets",
    "column": "property_type_codes",
    "old_type": "character varying(50)[]",
    "array": true
  },
  {
    "table": "markets",
    "column": "lead_source_codes",
    "old_type": "character varying(50)[]",
    "array": true
  },
  {
    "table": "property_schemas",
    "column": "property_type_codes",
    "old_type": "character varying(50)[]",
    "array": true
  },
  {
    "table": "property_schemas",
    "column": "area_units",
    "old_type": "character varying(20)[]",
    "array": true
  },
  {
    "table": "property_fields",
    "column": "select_options",
    "old_type": "character varying(100)[]",
    "array": true
  },
  {
    "table": "sales_loop_events",
    "column": "payload",
    "old_type": "json",
    "array": false
  },
  {
    "table": "sales_loop_audit_entries",
    "column": "guard_results",
    "old_type": "json",
    "array": false
  },
  {
    "table": "copilot_messages",
    "column": "tool_calls",
    "old_type": "json",
    "array": false
  },
  {
    "table": "copilot_messages",
    "column": "tool_results",
    "old_type": "json",
    "array": false
  },
  {
    "table": "copilot_messages",
    "column": "citations",
    "old_type": "json",
    "array": false
  },
  {
    "table": "copilot_messages",
    "column": "action_preview",
    "old_type": "json",
    "array": false
  },
  {
    "table": "billing_accounts",
    "column": "metadata_payload",
    "old_type": "json",
    "array": false
  },
  {
    "table": "canonical_subscriptions",
    "column": "metadata_payload",
    "old_type": "json",
    "array": false
  },
  {
    "table": "usage_events",
    "column": "metadata_payload",
    "old_type": "json",
    "array": false
  },
  {
    "table": "canonical_invoices",
    "column": "metadata_payload",
    "old_type": "json",
    "array": false
  },
  {
    "table": "cost_events",
    "column": "metadata_payload",
    "old_type": "json",
    "array": false
  },
  {
    "table": "unit_economics_snapshots",
    "column": "data_quality_notes",
    "old_type": "json",
    "array": false
  }
]
""")
WIDEN_COLUMNS = json.loads(r"""
[
  {
    "table": "countries",
    "column": "phone_country_code",
    "type": "VARCHAR(6)"
  },
  {
    "table": "provider_configurations",
    "column": "secret_ref",
    "type": "VARCHAR(500)"
  },
  {
    "table": "compliance_policies",
    "column": "category",
    "type": "VARCHAR(50)"
  },
  {
    "table": "consent_records",
    "column": "purpose",
    "type": "VARCHAR(100)"
  },
  {
    "table": "unit_economics_records",
    "column": "contribution_margin",
    "type": "NUMERIC(20, 4)"
  }
]
""")
NULLABILITY = json.loads(r"""
[
  {
    "table": "commitments",
    "column": "commitment_type",
    "model_nullable": true,
    "database_nullable": false
  },
  {
    "table": "commitments",
    "column": "due_at",
    "model_nullable": true,
    "database_nullable": false
  },
  {
    "table": "webhook_event_claims",
    "column": "organization_id",
    "model_nullable": true,
    "database_nullable": false
  },
  {
    "table": "property_price_history",
    "column": "currency",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "property_price_history",
    "column": "price_type",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "property_price_history",
    "column": "source",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "property_price_history",
    "column": "observed_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_tenants",
    "column": "created_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_tenants",
    "column": "updated_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_stage_transitions",
    "column": "created_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_stage_transitions",
    "column": "updated_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_observations",
    "column": "created_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_observations",
    "column": "updated_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_metric_snapshots",
    "column": "created_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_metric_snapshots",
    "column": "updated_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_evidence_records",
    "column": "created_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_evidence_records",
    "column": "updated_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_audit_events",
    "column": "created_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_audit_events",
    "column": "updated_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_action_records",
    "column": "created_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_action_records",
    "column": "updated_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_human_decisions",
    "column": "created_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_human_decisions",
    "column": "updated_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_approval_items",
    "column": "created_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "pilot_approval_items",
    "column": "updated_at",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "countries",
    "column": "iso_alpha3",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "countries",
    "column": "numeric_code",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "countries",
    "column": "native_name",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "countries",
    "column": "supported_currency_codes",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "countries",
    "column": "supported_timezones",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "countries",
    "column": "supported_language_codes",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "countries",
    "column": "phone_country_code",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "markets",
    "column": "display_name",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "markets",
    "column": "language_codes",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "markets",
    "column": "weekend_days",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "markets",
    "column": "property_type_codes",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "markets",
    "column": "lead_source_codes",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "currencies",
    "column": "native_name",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "currencies",
    "column": "symbol_native",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "currencies",
    "column": "display_unit",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "property_schemas",
    "column": "property_type_codes",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "property_schemas",
    "column": "area_units",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "provider_health",
    "column": "last_checked_at",
    "model_nullable": true,
    "database_nullable": false
  },
  {
    "table": "consent_records",
    "column": "source",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "data_residency_policies",
    "column": "organization_id",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "regional_pipelines",
    "column": "organization_id",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "market_feature_flags",
    "column": "organization_id",
    "model_nullable": false,
    "database_nullable": true
  },
  {
    "table": "lead_sources",
    "column": "channel",
    "model_nullable": false,
    "database_nullable": true
  }
]
""")
FOREIGN_KEYS = json.loads(r"""
[
  {
    "table": "property_listings",
    "columns": [
      "assigned_agent_id"
    ],
    "target": "brokers",
    "targets": [
      "id"
    ],
    "ondelete": "SET NULL",
    "name": "fk_0056_property_listings_assigned_agent_id"
  },
  {
    "table": "market_configurations",
    "columns": [
      "organization_id"
    ],
    "target": "organizations",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_market_configurations_organization_id"
  },
  {
    "table": "holiday_calendars",
    "columns": [
      "organization_id"
    ],
    "target": "organizations",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_holiday_calendars_organization_id"
  },
  {
    "table": "holiday_calendars",
    "columns": [
      "country_id"
    ],
    "target": "countries",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_holiday_calendars_country_id"
  },
  {
    "table": "property_schemas",
    "columns": [
      "organization_id"
    ],
    "target": "organizations",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_property_schemas_organization_id"
  },
  {
    "table": "provider_configurations",
    "columns": [
      "organization_id"
    ],
    "target": "organizations",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_provider_configurations_organization_id"
  },
  {
    "table": "compliance_policies",
    "columns": [
      "country_id"
    ],
    "target": "countries",
    "targets": [
      "id"
    ],
    "ondelete": "SET NULL",
    "name": "fk_0056_compliance_policies_country_id"
  },
  {
    "table": "compliance_policies",
    "columns": [
      "organization_id"
    ],
    "target": "organizations",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_compliance_policies_organization_id"
  },
  {
    "table": "compliance_policies",
    "columns": [
      "market_id"
    ],
    "target": "markets",
    "targets": [
      "id"
    ],
    "ondelete": "SET NULL",
    "name": "fk_0056_compliance_policies_market_id"
  },
  {
    "table": "consent_records",
    "columns": [
      "lead_id"
    ],
    "target": "leads",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_consent_records_lead_id"
  },
  {
    "table": "consent_records",
    "columns": [
      "organization_id"
    ],
    "target": "organizations",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_consent_records_organization_id"
  },
  {
    "table": "data_residency_policies",
    "columns": [
      "organization_id"
    ],
    "target": "organizations",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_data_residency_policies_organization_id"
  },
  {
    "table": "regional_pipelines",
    "columns": [
      "market_id"
    ],
    "target": "markets",
    "targets": [
      "id"
    ],
    "ondelete": "SET NULL",
    "name": "fk_0056_regional_pipelines_market_id"
  },
  {
    "table": "regional_pipelines",
    "columns": [
      "country_id"
    ],
    "target": "countries",
    "targets": [
      "id"
    ],
    "ondelete": "SET NULL",
    "name": "fk_0056_regional_pipelines_country_id"
  },
  {
    "table": "regional_pipelines",
    "columns": [
      "organization_id"
    ],
    "target": "organizations",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_regional_pipelines_organization_id"
  },
  {
    "table": "market_feature_flags",
    "columns": [
      "market_id"
    ],
    "target": "markets",
    "targets": [
      "id"
    ],
    "ondelete": "SET NULL",
    "name": "fk_0056_market_feature_flags_market_id"
  },
  {
    "table": "market_feature_flags",
    "columns": [
      "organization_id"
    ],
    "target": "organizations",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_market_feature_flags_organization_id"
  },
  {
    "table": "market_rollouts",
    "columns": [
      "organization_id"
    ],
    "target": "organizations",
    "targets": [
      "id"
    ],
    "ondelete": "CASCADE",
    "name": "fk_0056_market_rollouts_organization_id"
  }
]
""")
UNIQUES = json.loads(r"""
[
  {
    "table": "countries",
    "columns": [
      "iso_alpha3"
    ],
    "name": "uq_0056_countries_iso_alpha3"
  },
  {
    "table": "exchange_rate_snapshots",
    "columns": [
      "base_currency",
      "quote_currency",
      "snapshot_date",
      "provider"
    ],
    "name": "uq_fx_snapshot_date"
  },
  {
    "table": "consent_records",
    "columns": [
      "organization_id",
      "lead_id",
      "channel",
      "purpose"
    ],
    "name": "uq_consent_lead_channel_purpose"
  }
]
""")
UNIQUE_INDEXES = json.loads(r"""
[
  {
    "table": "provider_health",
    "columns": [
      "provider_config_id"
    ],
    "name": "ix_provider_health_provider_config_id"
  },
  {
    "table": "data_residency_policies",
    "columns": [
      "organization_id"
    ],
    "name": "ix_data_residency_policies_organization_id"
  }
]
""")


NULL_SCOPE_UNIQUES = [
    (
        "webhook_event_claims",
        "uq_webhook_event_claim_provider_org_event",
        ["provider", "organization_id", "provider_event_id"],
    ),
    (
        "market_feature_flags",
        "uq_market_flag",
        ["organization_id", "market_id", "flag_key"],
    ),
]


def _q(value):
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", value):
        raise ValueError("Unexpected frozen schema identifier")
    return '"' + value + '"'


def _columns(values):
    return ", ".join(_q(value) for value in values)


def _duplicate_exists(bind, table, columns, include_nulls=False):
    fields = _columns(columns)
    where = (
        ""
        if include_nulls
        else " WHERE " + " AND ".join(_q(column) + " IS NOT NULL" for column in columns)
    )
    return (
        bind.execute(
            sa.text(
                f"SELECT 1 FROM {_q(table)}{where} GROUP BY {fields} HAVING count(*) > 1 LIMIT 1"
            )
        ).first()
        is not None
    )


def _preflight(bind):
    if int(bind.execute(sa.text("SHOW server_version_num")).scalar_one()) < 150000:
        raise RuntimeError("Schema integrity migration requires PostgreSQL 15 or newer")
    for row in NULLABILITY:
        if (
            not row["model_nullable"]
            and bind.execute(
                sa.text(
                    f"SELECT 1 FROM {_q(row['table'])} WHERE {_q(row['column'])} IS NULL LIMIT 1"
                )
            ).first()
            is not None
        ):
            raise RuntimeError(
                f"Required field has unresolved NULL data: {row['table']}.{row['column']}"
            )
    for row in UNIQUES + UNIQUE_INDEXES:
        if _duplicate_exists(bind, row["table"], row["columns"]):
            raise RuntimeError(
                f"Duplicate data prevents declared uniqueness: {row['table']}"
            )
    for table, _, columns in NULL_SCOPE_UNIQUES:
        if _duplicate_exists(bind, table, columns, include_nulls=True):
            raise RuntimeError(
                f"Duplicate nullable-scope identities require review: {table}"
            )
    for row in FOREIGN_KEYS:
        child, parent = _q(row["columns"][0]), _q(row["targets"][0])
        query = f"SELECT 1 FROM {_q(row['table'])} child LEFT JOIN {_q(row['target'])} parent ON child.{child}=parent.{parent} WHERE child.{child} IS NOT NULL AND parent.{parent} IS NULL LIMIT 1"
        if bind.execute(sa.text(query)).first() is not None:
            raise RuntimeError(
                f"Orphan data prevents declared parent reference: {row['table']}"
            )


def _column_state(bind, table, column):
    return (
        bind.execute(
            sa.text("""SELECT format_type(a.atttypid,a.atttypmod) AS data_type,
        pg_get_expr(d.adbin,d.adrelid) AS default_expression
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        JOIN pg_attribute a ON a.attrelid=c.oid
        LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
        WHERE n.nspname='public' AND c.relname=:table AND a.attname=:column AND NOT a.attisdropped"""),
            {"table": table, "column": column},
        )
        .mappings()
        .one()
    )


def _has_unique(bind, table, columns):
    inspector = sa.inspect(bind)
    return any(
        set(row["column_names"]) == set(columns)
        for row in inspector.get_unique_constraints(table)
    ) or any(
        row["unique"]
        and set(row["column_names"]) == set(columns)
        and not row.get("dialect_options", {}).get("postgresql_where")
        for row in inspector.get_indexes(table)
    )


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    _preflight(bind)
    for row in JSONB_COLUMNS:
        table, column = _q(row["table"]), _q(row["column"])
        current = _column_state(bind, row["table"], row["column"])
        if current["data_type"] == "jsonb":
            continue
        if current["data_type"] != row["old_type"]:
            raise RuntimeError(
                f"Unreviewed native type for {row['table']}.{row['column']}"
            )
        old_default = current["default_expression"]
        if old_default is not None:
            op.execute(
                sa.text(f"ALTER TABLE {table} ALTER COLUMN {column} DROP DEFAULT")
            )
        expression = f"to_jsonb({column})" if row["array"] else f"{column}::jsonb"
        op.execute(
            sa.text(
                f"ALTER TABLE {table} ALTER COLUMN {column} TYPE jsonb USING {expression}"
            )
        )
        if old_default is not None:
            converted = (
                f"to_jsonb(({old_default}))"
                if row["array"]
                else f"({old_default})::jsonb"
            )
            op.execute(
                sa.text(
                    f"ALTER TABLE {table} ALTER COLUMN {column} SET DEFAULT {converted}"
                )
            )
    for row in WIDEN_COLUMNS:
        op.execute(
            sa.text(
                f"ALTER TABLE {_q(row['table'])} ALTER COLUMN {_q(row['column'])} TYPE {row['type']}"
            )
        )
    for row in NULLABILITY:
        operation = "DROP NOT NULL" if row["model_nullable"] else "SET NOT NULL"
        op.execute(
            sa.text(
                f"ALTER TABLE {_q(row['table'])} ALTER COLUMN {_q(row['column'])} {operation}"
            )
        )
    for row in FOREIGN_KEYS:
        existing = [
            fk
            for fk in sa.inspect(bind).get_foreign_keys(row["table"])
            if fk["constrained_columns"] == row["columns"]
        ]
        if any(
            fk["referred_table"] == row["target"]
            and fk["referred_columns"] == row["targets"]
            and (fk.get("options", {}).get("ondelete") or "NO ACTION").upper()
            == row["ondelete"]
            for fk in existing
        ):
            continue
        for previous in existing:
            op.drop_constraint(previous["name"], row["table"], type_="foreignkey")
        statement = f"ALTER TABLE {_q(row['table'])} ADD CONSTRAINT {_q(row['name'])} FOREIGN KEY ({_columns(row['columns'])}) REFERENCES {_q(row['target'])} ({_columns(row['targets'])}) ON DELETE {row['ondelete']} NOT VALID"
        op.execute(sa.text(statement))
        op.execute(
            sa.text(
                f"ALTER TABLE {_q(row['table'])} VALIDATE CONSTRAINT {_q(row['name'])}"
            )
        )
    for row in UNIQUES:
        if not _has_unique(bind, row["table"], row["columns"]):
            op.create_unique_constraint(row["name"], row["table"], row["columns"])
    for row in UNIQUE_INDEXES:
        if not _has_unique(bind, row["table"], row["columns"]):
            op.create_index(row["name"], row["table"], row["columns"], unique=True)
    for table, name, columns in NULL_SCOPE_UNIQUES:
        existing = [
            row
            for row in sa.inspect(bind).get_unique_constraints(table)
            if set(row["column_names"]) == set(columns)
        ]
        if any(
            row.get("dialect_options", {}).get("postgresql_nulls_not_distinct")
            for row in existing
        ):
            continue
        for previous in existing:
            op.drop_constraint(previous["name"], table, type_="unique")
        op.execute(
            sa.text(
                f"ALTER TABLE {_q(table)} ADD CONSTRAINT {_q(name)} UNIQUE NULLS NOT DISTINCT ({_columns(columns)})"
            )
        )


def downgrade():
    raise RuntimeError(
        "Preserve reconciled business data; use a reviewed forward migration or an authorized backup restore"
    )
