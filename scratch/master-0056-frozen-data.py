JSONB_COLUMNS = json.loads(r'''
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
''')
WIDEN_COLUMNS = json.loads(r'''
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
''')
NULLABILITY = json.loads(r'''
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
''')
FOREIGN_KEYS = json.loads(r'''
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
''')
UNIQUES = json.loads(r'''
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
''')
UNIQUE_INDEXES = json.loads(r'''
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
''')
