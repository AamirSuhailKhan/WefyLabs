"""Align insert defaults with explicit inputs and unmeasured runtime state.

Adds the 32 declared timestamp defaults missing from the native schema. Removes
six defaults where inputs must be explicit or a provider check has not happened;
aligns five scalar defaults and starts provider health as UNKNOWN. This changes
future inserts only. Existing evidence and business rows are never rewritten.
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0058_explicit_schema_defaults"
down_revision = "0057_runtime_index_coverage"
branch_labels = None
depends_on = None

DEFAULTS = json.loads(r"""
[
  {
    "table": "pilot_tenants",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_tenants",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_stage_transitions",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_stage_transitions",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_observations",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_observations",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_metric_snapshots",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_metric_snapshots",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_evidence_records",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_evidence_records",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_audit_events",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_audit_events",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_action_records",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_action_records",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_human_decisions",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_human_decisions",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_approval_items",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "pilot_approval_items",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "agent_configurations",
    "column": "agent_name",
    "old": "'BeetleLabs AI Agent'::character varying",
    "new": "'WefyLabs AI Agent'"
  },
  {
    "table": "countries",
    "column": "default_language_code",
    "old": "'en'::character varying",
    "new": null
  },
  {
    "table": "exchange_rates",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "property_fields",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "provider_health",
    "column": "last_checked_at",
    "old": "now()",
    "new": null
  },
  {
    "table": "provider_health",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "provider_health",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "compliance_policies",
    "column": "effective_from",
    "old": "now()",
    "new": null
  },
  {
    "table": "consent_records",
    "column": "purpose",
    "old": "'marketing'::character varying",
    "new": null
  },
  {
    "table": "data_residency_policies",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "regional_pipeline_stages",
    "column": "order_index",
    "old": "0",
    "new": null
  },
  {
    "table": "regional_pipeline_stages",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "lead_sources",
    "column": "channel",
    "old": "'WEBSITE'::character varying",
    "new": null
  },
  {
    "table": "sales_loop_events",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "sales_loop_events",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "sales_loop_audit_entries",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "sales_loop_audit_entries",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "sales_loop_dead_letters",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "sales_loop_dead_letters",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "lead_automation_states",
    "column": "created_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "lead_automation_states",
    "column": "updated_at",
    "old": null,
    "new": "now()"
  },
  {
    "table": "attribution_touchpoints",
    "column": "actor_type",
    "old": "'lead'::character varying",
    "new": "'SYSTEM'"
  },
  {
    "table": "forecast_snapshots_v2",
    "column": "method_version",
    "old": "'v2'::character varying",
    "new": "'v1'"
  },
  {
    "table": "forecast_snapshots_v2",
    "column": "quality",
    "old": "'GOOD'::character varying",
    "new": "'UNKNOWN'"
  },
  {
    "table": "revenue_leakage_events_v2",
    "column": "owner_type",
    "old": "'broker'::character varying",
    "new": "'AGENT'"
  },
  {
    "table": "provider_health",
    "column": "status",
    "old": null,
    "new": "'UNKNOWN'"
  }
]
""")


def _default(bind, row):
    return bind.execute(
        sa.text("""SELECT pg_get_expr(d.adbin,d.adrelid)
        FROM pg_attribute a
        JOIN pg_class c ON c.oid=a.attrelid
        JOIN pg_namespace n ON n.oid=c.relnamespace
        LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
        WHERE n.nspname='public' AND c.relname=:table AND a.attname=:column
          AND NOT a.attisdropped"""),
        row,
    ).scalar_one()


def _matches(actual, expected):
    if actual is None or expected is None:
        return actual is expected
    # PostgreSQL adds this cast to our frozen scalar string defaults. Avoid
    # evaluating an unexpected catalog expression while checking for drift.
    return actual in (expected, expected + "::character varying")


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    changes = []
    for row in DEFAULTS:
        current = _default(bind, row)
        if _matches(current, row["new"]):
            continue
        if not _matches(current, row["old"]):
            raise RuntimeError(f"Unreviewed default: {row['table']}.{row['column']}")
        changes.append(row)
    quote = bind.dialect.identifier_preparer.quote_identifier
    for row in changes:
        operation = (
            "DROP DEFAULT" if row["new"] is None else f"SET DEFAULT {row['new']}"
        )
        op.execute(
            sa.text(
                f"ALTER TABLE {quote('public')}.{quote(row['table'])} ALTER COLUMN {quote(row['column'])} {operation}"
            )
        )


def downgrade():
    raise RuntimeError(
        "Preserve explicit insert semantics; use a reviewed forward migration"
    )
