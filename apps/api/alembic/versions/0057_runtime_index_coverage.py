"""Add missing declared lookup paths with bounded concurrent index builds.

Specifications are frozen, nonunique, plain-column BTree indexes. Existing
valid indexes with the same leading columns are reused, including custom names
and wider composite indexes. A failed concurrent build can be resumed; only an
invalid index with this exact frozen name, table and shape may be rebuilt.
Each index commits independently. Run separately from a caller-owned transaction.
No row writes, uniqueness changes or hosted execution are implied.
"""

import json
import logging

import sqlalchemy as sa
from alembic import op

revision = "0057_runtime_index_coverage"
down_revision = "0056_runtime_schema_integrity"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.runtime.migration")

INDEXES = json.loads(r"""
[
{"table":"compliance_policies","name":"ix_policy_lookup","columns":["category","policy_key","status"]},
{"table":"compliance_policies","name":"ix_policy_org_market","columns":["organization_id","market_id","category"]},
{"table":"consent_records","name":"ix_consent_lead_channel","columns":["lead_id","channel","status"]},
{"table":"deal_commercial_audit_logs","name":"ix_deal_audit_org_event","columns":["organization_id","event_type","created_at"]},
{"table":"holiday_calendars","name":"ix_holiday_calendar_lookup","columns":["market_id","year","is_active"]},
{"table":"provider_configurations","name":"ix_provider_config_org_type","columns":["organization_id","provider_type","is_active"]},
{"table":"translations","name":"ix_translation_lookup","columns":["namespace","locale","status"]},
{"table":"ai_action_outcomes","name":"ix_ai_outcome_override_cat","columns":["organization_id","override_category"]},
{"table":"commitments","name":"ix_commitments_lead_status","columns":["lead_id","status"]},
{"table":"commitments","name":"ix_commitments_org_due","columns":["organization_id","due_at"]},
{"table":"data_quality_issues","name":"ix_dq_org_status","columns":["organization_id","status"]},
{"table":"deal_approval_requests","name":"ix_deal_approvals_deal_action","columns":["deal_id","action_type"]},
{"table":"deal_approval_requests","name":"ix_deal_approvals_org_status","columns":["organization_id","status"]},
{"table":"deal_bookings","name":"ix_deal_bookings_org_status","columns":["organization_id","status"]},
{"table":"deal_closings","name":"ix_deal_closings_org_status","columns":["organization_id","status"]},
{"table":"deal_commercial_audit_logs","name":"ix_deal_audit_deal_created","columns":["deal_id","created_at"]},
{"table":"deal_commercial_audit_logs","name":"ix_deal_audit_idempotency","columns":["organization_id","idempotency_key"]},
{"table":"deal_commissions","name":"ix_deal_commissions_broker_status","columns":["broker_id","status"]},
{"table":"deal_commissions","name":"ix_deal_commissions_org_status","columns":["organization_id","status"]},
{"table":"deal_documents","name":"ix_deal_docs_deal_stage","columns":["deal_id","required_at_stage"]},
{"table":"deal_documents","name":"ix_deal_docs_status","columns":["deal_id","status"]},
{"table":"deal_offers","name":"ix_deal_offers_org_status","columns":["organization_id","status"]},
{"table":"deal_reservations","name":"ix_deal_reservations_org_status","columns":["organization_id","status"]},
{"table":"deal_stage_history","name":"ix_deal_stage_hist_deal","columns":["deal_id","transitioned_at"]},
{"table":"deal_stage_history","name":"ix_deal_stage_hist_org","columns":["organization_id","to_stage"]},
{"table":"deals","name":"ix_deals_broker_stage","columns":["broker_id","current_stage"]},
{"table":"deals","name":"ix_deals_org_stage","columns":["organization_id","current_stage"]},
{"table":"deals","name":"ix_deals_org_status","columns":["organization_id","status"]},
{"table":"holiday_calendars","name":"ix_holiday_calendar_org","columns":["organization_id","year"]},
{"table":"lead_sources","name":"ix_lead_sources_org_channel","columns":["organization_id","channel"]},
{"table":"market_configurations","name":"ix_market_config_org_market","columns":["organization_id","market_id"]},
{"table":"market_rollouts","name":"ix_rollout_org_status","columns":["organization_id","rollout_status"]},
{"table":"omnichannel_conversations","name":"ix_omni_conv_org_identity","columns":["organization_id","identity_id"]},
{"table":"users","name":"ix_users_email_active","columns":["email","is_active"]},
{"table":"agent_memories","name":"ix_agent_memories_is_active","columns":["is_active"]},
{"table":"agent_memories","name":"ix_agent_memories_organization_id","columns":["organization_id"]},
{"table":"agent_sessions","name":"ix_agent_sessions_channel","columns":["channel"]},
{"table":"agent_sessions","name":"ix_agent_sessions_current_state","columns":["current_state"]},
{"table":"agent_sessions","name":"ix_agent_sessions_is_active","columns":["is_active"]},
{"table":"agent_sessions","name":"ix_agent_sessions_lead_id","columns":["lead_id"]},
{"table":"ai_action_outcomes","name":"ix_ai_action_outcomes_agent_id","columns":["agent_id"]},
{"table":"ai_action_outcomes","name":"ix_ai_action_outcomes_override_category","columns":["override_category"]},
{"table":"ai_request_records","name":"ix_ai_request_records_actor_id","columns":["actor_id"]},
{"table":"billing_accounts","name":"ix_billing_accounts_status","columns":["status"]},
{"table":"billing_adjustments","name":"ix_billing_adjustments_invoice_id","columns":["invoice_id"]},
{"table":"billing_periods","name":"ix_billing_periods_period_end","columns":["period_end"]},
{"table":"billing_periods","name":"ix_billing_periods_period_start","columns":["period_start"]},
{"table":"billing_periods","name":"ix_billing_periods_status","columns":["status"]},
{"table":"booking_intents","name":"ix_booking_intents_lead_id","columns":["lead_id"]},
{"table":"booking_intents","name":"ix_booking_intents_project_id","columns":["project_id"]},
{"table":"booking_intents","name":"ix_booking_intents_status","columns":["status"]},
{"table":"booking_intents","name":"ix_booking_intents_unit_id","columns":["unit_id"]},
{"table":"booking_reconciliation_tasks","name":"ix_booking_reconciliation_tasks_inconsistency_type","columns":["inconsistency_type"]},
{"table":"booking_reconciliation_tasks","name":"ix_booking_reconciliation_tasks_status","columns":["status"]},
{"table":"campaign_approvals","name":"ix_campaign_approvals_campaign_id","columns":["campaign_id"]},
{"table":"campaign_audit_logs","name":"ix_campaign_audit_logs_campaign_id","columns":["campaign_id"]},
{"table":"campaign_events","name":"ix_campaign_events_campaign_id","columns":["campaign_id"]},
{"table":"campaign_events","name":"ix_campaign_events_deal_id","columns":["deal_id"]},
{"table":"campaign_events","name":"ix_campaign_events_lead_id","columns":["lead_id"]},
{"table":"campaign_events","name":"ix_campaign_events_unit_id","columns":["unit_id"]},
{"table":"campaign_listing_links","name":"ix_campaign_listing_links_listing_publication_id","columns":["listing_publication_id"]},
{"table":"campaign_listing_links","name":"ix_campaign_listing_links_organization_id","columns":["organization_id"]},
{"table":"canonical_invoices","name":"ix_canonical_invoices_billing_account_id","columns":["billing_account_id"]},
{"table":"canonical_invoices","name":"ix_canonical_invoices_billing_period_id","columns":["billing_period_id"]},
{"table":"canonical_invoices","name":"ix_canonical_invoices_subscription_id","columns":["subscription_id"]},
{"table":"canonical_subscriptions","name":"ix_canonical_subscriptions_plan_version_id","columns":["plan_version_id"]},
{"table":"canonical_subscriptions","name":"ix_canonical_subscriptions_provider_subscription_id","columns":["provider_subscription_id"]},
{"table":"channel_partners","name":"ix_channel_partners_deleted_at","columns":["deleted_at"]},
{"table":"channel_partners","name":"ix_channel_partners_status","columns":["status"]},
{"table":"channel_partners","name":"ix_channel_partners_tier","columns":["tier"]},
{"table":"commitments","name":"ix_commitments_status","columns":["status"]},
{"table":"compliance_policies","name":"ix_compliance_policies_country_id","columns":["country_id"]},
{"table":"compliance_policies","name":"ix_compliance_policies_market_id","columns":["market_id"]},
{"table":"compliance_policies","name":"ix_compliance_policies_organization_id","columns":["organization_id"]},
{"table":"compliance_policies","name":"ix_compliance_policies_policy_key","columns":["policy_key"]},
{"table":"consent_records","name":"ix_consent_records_channel","columns":["channel"]},
{"table":"consent_records","name":"ix_consent_records_status","columns":["status"]},
{"table":"cost_events","name":"ix_cost_events_occurred_at","columns":["occurred_at"]},
{"table":"cost_events","name":"ix_cost_events_service","columns":["service"]},
{"table":"countries","name":"ix_countries_launch_status","columns":["launch_status"]},
{"table":"cp_commissions","name":"ix_cp_commissions_payment_status","columns":["payment_status"]},
{"table":"cp_project_agreements","name":"ix_cp_project_agreements_deleted_at","columns":["deleted_at"]},
{"table":"credit_ledger_entries","name":"ix_credit_ledger_entries_created_at","columns":["created_at"]},
{"table":"credit_ledger_entries","name":"ix_credit_ledger_entries_entry_type","columns":["entry_type"]},
{"table":"customer_payment_proofs","name":"ix_customer_payment_proofs_idempotency_key","columns":["idempotency_key"]},
{"table":"customer_payment_proofs","name":"ix_customer_payment_proofs_lead_id","columns":["lead_id"]},
{"table":"customer_payment_proofs","name":"ix_customer_payment_proofs_status","columns":["status"]},
{"table":"customer_portal_invites","name":"ix_customer_portal_invites_deal_id","columns":["deal_id"]},
{"table":"customer_portal_invites","name":"ix_customer_portal_invites_expires_at","columns":["expires_at"]},
{"table":"customer_portal_invites","name":"ix_customer_portal_invites_lead_id","columns":["lead_id"]},
{"table":"customer_portal_invites","name":"ix_customer_portal_invites_status","columns":["status"]},
{"table":"customer_support_requests","name":"ix_customer_support_requests_assigned_broker_id","columns":["assigned_broker_id"]},
{"table":"customer_support_requests","name":"ix_customer_support_requests_category","columns":["category"]},
{"table":"customer_support_requests","name":"ix_customer_support_requests_deal_id","columns":["deal_id"]},
{"table":"customer_support_requests","name":"ix_customer_support_requests_deleted_at","columns":["deleted_at"]},
{"table":"customer_support_requests","name":"ix_customer_support_requests_status","columns":["status"]},
{"table":"customer_transaction_acknowledgements","name":"ix_customer_transaction_acknowledgements_acknowledgement_type","columns":["acknowledgement_type"]},
{"table":"customer_transaction_acknowledgements","name":"ix_customer_transaction_acknowledgements_lead_id","columns":["lead_id"]},
{"table":"data_quality_issues","name":"ix_data_quality_issues_is_resolved","columns":["is_resolved"]},
{"table":"data_quality_issues","name":"ix_data_quality_issues_issue_type","columns":["issue_type"]},
{"table":"data_quality_issues","name":"ix_data_quality_issues_status","columns":["status"]},
{"table":"decision_records","name":"ix_decision_records_decision_type","columns":["decision_type"]},
{"table":"demo_sessions","name":"ix_demo_sessions_demo_broker_id","columns":["demo_broker_id"]},
{"table":"entitlement_consumptions","name":"ix_entitlement_consumptions_billing_period_id","columns":["billing_period_id"]},
{"table":"entitlement_consumptions","name":"ix_entitlement_consumptions_consumed_at","columns":["consumed_at"]},
{"table":"entitlement_consumptions","name":"ix_entitlement_consumptions_entitlement_key","columns":["entitlement_key"]},
{"table":"entitlement_grants","name":"ix_entitlement_grants_entitlement_key","columns":["entitlement_key"]},
{"table":"escalations","name":"ix_escalations_lead_id","columns":["lead_id"]},
{"table":"escalations","name":"ix_escalations_priority","columns":["priority"]},
{"table":"escalations","name":"ix_escalations_status","columns":["status"]},
{"table":"exchange_rate_snapshots","name":"ix_exchange_rate_snapshots_quote_currency","columns":["quote_currency"]},
{"table":"exchange_rate_snapshots","name":"ix_exchange_rate_snapshots_snapshot_date","columns":["snapshot_date"]},
{"table":"exchange_rates","name":"ix_exchange_rates_quote_currency","columns":["quote_currency"]},
{"table":"experiment_assignments","name":"ix_experiment_assignments_variant_id","columns":["variant_id"]},
{"table":"experiment_conversions","name":"ix_experiment_conversions_converted_at","columns":["converted_at"]},
{"table":"experiment_conversions","name":"ix_experiment_conversions_variant_id","columns":["variant_id"]},
{"table":"follow_up_automation_events","name":"ix_follow_up_automation_events_notification_id","columns":["notification_id"]},
{"table":"follow_up_automation_events","name":"ix_follow_up_automation_events_rule_id","columns":["rule_id"]},
{"table":"follow_up_automation_events","name":"ix_follow_up_automation_events_task_id","columns":["task_id"]},
{"table":"follow_up_rules","name":"ix_follow_up_rules_enabled","columns":["enabled"]},
{"table":"funnel_transition_records","name":"ix_funnel_transition_records_channel","columns":["channel"]},
{"table":"funnel_transition_records","name":"ix_funnel_transition_records_from_stage","columns":["from_stage"]},
{"table":"funnel_transition_records","name":"ix_funnel_transition_records_lead_source","columns":["lead_source"]},
{"table":"funnel_transition_records","name":"ix_funnel_transition_records_to_stage","columns":["to_stage"]},
{"table":"holiday_calendars","name":"ix_holiday_calendars_country_id","columns":["country_id"]},
{"table":"holiday_calendars","name":"ix_holiday_calendars_organization_id","columns":["organization_id"]},
{"table":"holidays","name":"ix_holidays_calendar_id","columns":["calendar_id"]},
{"table":"holidays","name":"ix_holidays_holiday_date","columns":["holiday_date"]},
{"table":"insight_records","name":"ix_insight_records_generated_at","columns":["generated_at"]},
{"table":"insight_records","name":"ix_insight_records_insight_type","columns":["insight_type"]},
{"table":"inventory_availability_snapshots","name":"ix_inventory_availability_snapshots_snapshot_at","columns":["snapshot_at"]},
{"table":"knowledge_chunks","name":"ix_knowledge_chunks_chunk_type","columns":["chunk_type"]},
{"table":"knowledge_chunks","name":"ix_knowledge_chunks_content_hash","columns":["content_hash"]},
{"table":"knowledge_chunks","name":"ix_knowledge_chunks_is_expired","columns":["is_expired"]},
{"table":"knowledge_chunks","name":"ix_knowledge_chunks_knowledge_type","columns":["knowledge_type"]},
{"table":"knowledge_chunks","name":"ix_knowledge_chunks_version_id","columns":["version_id"]},
{"table":"knowledge_citations","name":"ix_knowledge_citations_organization_id","columns":["organization_id"]},
{"table":"knowledge_collection_documents","name":"ix_knowledge_collection_documents_document_id","columns":["document_id"]},
{"table":"knowledge_collection_documents","name":"ix_knowledge_collection_documents_organization_id","columns":["organization_id"]},
{"table":"knowledge_collections","name":"ix_knowledge_collections_project_id","columns":["project_id"]},
{"table":"knowledge_conflicts","name":"ix_knowledge_conflicts_fact_type","columns":["fact_type"]},
{"table":"knowledge_conflicts","name":"ix_knowledge_conflicts_resolution_status","columns":["resolution_status"]},
{"table":"knowledge_deletion_jobs","name":"ix_knowledge_deletion_jobs_document_id","columns":["document_id"]},
{"table":"knowledge_deletion_jobs","name":"ix_knowledge_deletion_jobs_status","columns":["status"]},
{"table":"knowledge_document_versions","name":"ix_knowledge_document_versions_is_active","columns":["is_active"]},
{"table":"knowledge_document_versions","name":"ix_knowledge_document_versions_organization_id","columns":["organization_id"]},
{"table":"knowledge_documents","name":"ix_knowledge_documents_collection_id","columns":["collection_id"]},
{"table":"knowledge_documents","name":"ix_knowledge_documents_country","columns":["country"]},
{"table":"knowledge_documents","name":"ix_knowledge_documents_created_at","columns":["created_at"]},
{"table":"knowledge_documents","name":"ix_knowledge_documents_knowledge_type","columns":["knowledge_type"]},
{"table":"knowledge_documents","name":"ix_knowledge_documents_language","columns":["language"]},
{"table":"knowledge_documents","name":"ix_knowledge_documents_property_id","columns":["property_id"]},
{"table":"knowledge_documents","name":"ix_knowledge_documents_source_id","columns":["source_id"]},
{"table":"knowledge_documents","name":"ix_knowledge_documents_status","columns":["status"]},
{"table":"knowledge_documents","name":"ix_knowledge_documents_visibility","columns":["visibility"]},
{"table":"knowledge_embeddings","name":"ix_knowledge_embeddings_is_active","columns":["is_active"]},
{"table":"knowledge_facts","name":"ix_knowledge_facts_chunk_id","columns":["chunk_id"]},
{"table":"knowledge_facts","name":"ix_knowledge_facts_fact_type","columns":["fact_type"]},
{"table":"knowledge_facts","name":"ix_knowledge_facts_property_id","columns":["property_id"]},
{"table":"knowledge_facts","name":"ix_knowledge_facts_verification_status","columns":["verification_status"]},
{"table":"knowledge_feedback","name":"ix_knowledge_feedback_feedback_type","columns":["feedback_type"]},
{"table":"knowledge_indexes","name":"ix_knowledge_indexes_vector_index_status","columns":["vector_index_status"]},
{"table":"knowledge_permissions","name":"ix_knowledge_permissions_collection_id","columns":["collection_id"]},
{"table":"knowledge_permissions","name":"ix_knowledge_permissions_principal_id","columns":["principal_id"]},
{"table":"knowledge_processing_jobs","name":"ix_knowledge_processing_jobs_chunk_id","columns":["chunk_id"]},
{"table":"knowledge_processing_jobs","name":"ix_knowledge_processing_jobs_created_at","columns":["created_at"]},
{"table":"knowledge_processing_jobs","name":"ix_knowledge_processing_jobs_job_type","columns":["job_type"]},
{"table":"knowledge_processing_jobs","name":"ix_knowledge_processing_jobs_status","columns":["status"]},
{"table":"knowledge_queries","name":"ix_knowledge_queries_created_at","columns":["created_at"]},
{"table":"knowledge_retrievals","name":"ix_knowledge_retrievals_document_id","columns":["document_id"]},
{"table":"knowledge_retrievals","name":"ix_knowledge_retrievals_organization_id","columns":["organization_id"]},
{"table":"knowledge_sources","name":"ix_knowledge_sources_source_type","columns":["source_type"]},
{"table":"knowledge_verifications","name":"ix_knowledge_verifications_reviewer_id","columns":["reviewer_id"]},
{"table":"knowledge_verifications","name":"ix_knowledge_verifications_target_id","columns":["target_id"]},
{"table":"lead_property_interests","name":"ix_lead_property_interests_status","columns":["status"]},
{"table":"learning_events","name":"ix_learning_events_event_type","columns":["event_type"]},
{"table":"learning_events","name":"ix_learning_events_occurred_at","columns":["occurred_at"]},
{"table":"learning_events","name":"ix_learning_events_signal_type","columns":["signal_type"]},
{"table":"listing_distributions","name":"ix_listing_distributions_channel","columns":["channel"]},
{"table":"listing_distributions","name":"ix_listing_distributions_status","columns":["status"]},
{"table":"llm_usage","name":"ix_llm_usage_provider","columns":["provider"]},
{"table":"market_feature_flags","name":"ix_market_feature_flags_flag_key","columns":["flag_key"]},
{"table":"market_feature_flags","name":"ix_market_feature_flags_market_id","columns":["market_id"]},
{"table":"market_rollouts","name":"ix_market_rollouts_market_id","columns":["market_id"]},
{"table":"market_rollouts","name":"ix_market_rollouts_rollout_status","columns":["rollout_status"]},
{"table":"marketing_assets","name":"ix_marketing_assets_asset_type","columns":["asset_type"]},
{"table":"marketing_assets","name":"ix_marketing_assets_campaign_id","columns":["campaign_id"]},
{"table":"marketing_assets","name":"ix_marketing_assets_deleted_at","columns":["deleted_at"]},
{"table":"marketing_assets","name":"ix_marketing_assets_project_id","columns":["project_id"]},
{"table":"marketing_assets","name":"ix_marketing_assets_status","columns":["status"]},
{"table":"marketing_campaigns","name":"ix_marketing_campaigns_deleted_at","columns":["deleted_at"]},
{"table":"marketing_campaigns","name":"ix_marketing_campaigns_lead_campaign_id","columns":["lead_campaign_id"]},
{"table":"marketing_campaigns","name":"ix_marketing_campaigns_owner_id","columns":["owner_id"]},
{"table":"marketing_campaigns","name":"ix_marketing_campaigns_project_id","columns":["project_id"]},
{"table":"marketing_campaigns","name":"ix_marketing_campaigns_status","columns":["status"]},
{"table":"marketing_landing_pages","name":"ix_marketing_landing_pages_campaign_id","columns":["campaign_id"]},
{"table":"marketing_landing_pages","name":"ix_marketing_landing_pages_deleted_at","columns":["deleted_at"]},
{"table":"marketing_landing_pages","name":"ix_marketing_landing_pages_project_id","columns":["project_id"]},
{"table":"marketing_landing_pages","name":"ix_marketing_landing_pages_status","columns":["status"]},
{"table":"markets","name":"ix_markets_launch_status","columns":["launch_status"]},
{"table":"negotiation_rounds","name":"ix_negotiation_rounds_occurred_at","columns":["occurred_at"]},
{"table":"objection_records","name":"ix_objection_records_is_resolved","columns":["is_resolved"]},
{"table":"objection_records","name":"ix_objection_records_objection_type","columns":["objection_type"]},
{"table":"opportunity_stage_history","name":"ix_opportunity_stage_history_changed_at","columns":["changed_at"]},
{"table":"outbox_events","name":"ix_outbox_events_aggregate_id","columns":["aggregate_id"]},
{"table":"outbox_events","name":"ix_outbox_events_aggregate_type","columns":["aggregate_type"]},
{"table":"outbox_events","name":"ix_outbox_events_created_at","columns":["created_at"]},
{"table":"outbox_events","name":"ix_outbox_events_idempotency_key","columns":["idempotency_key"]},
{"table":"outbox_events","name":"ix_outbox_events_next_retry_at","columns":["next_retry_at"]},
{"table":"outcome_events","name":"ix_outcome_events_agent_id","columns":["agent_id"]},
{"table":"outcome_events","name":"ix_outcome_events_channel","columns":["channel"]},
{"table":"outcome_events","name":"ix_outcome_events_entity_type","columns":["entity_type"]},
{"table":"outcome_events","name":"ix_outcome_events_event_type","columns":["event_type"]},
{"table":"outcome_events","name":"ix_outcome_events_opportunity_id","columns":["opportunity_id"]},
{"table":"outcome_events","name":"ix_outcome_events_property_id","columns":["property_id"]},
{"table":"payment_audit_logs","name":"ix_payment_audit_logs_organization_id","columns":["organization_id"]},
{"table":"payment_audit_logs","name":"ix_payment_audit_logs_resource_type","columns":["resource_type"]},
{"table":"payment_refunds","name":"ix_payment_refunds_order_id","columns":["order_id"]},
{"table":"payment_refunds","name":"ix_payment_refunds_organization_id","columns":["organization_id"]},
{"table":"payment_refunds","name":"ix_payment_refunds_status","columns":["status"]},
{"table":"payment_transactions","name":"ix_payment_transactions_organization_id","columns":["organization_id"]},
{"table":"pilot_action_records","name":"ix_pilot_action_records_correlation_id","columns":["correlation_id"]},
{"table":"pilot_action_records","name":"ix_pilot_action_records_lead_id","columns":["lead_id"]},
{"table":"pilot_action_records","name":"ix_pilot_action_records_pilot_id","columns":["pilot_id"]},
{"table":"pilot_approval_items","name":"ix_pilot_approval_items_lead_id","columns":["lead_id"]},
{"table":"pilot_approval_items","name":"ix_pilot_approval_items_pilot_id","columns":["pilot_id"]},
{"table":"pilot_audit_events","name":"ix_pilot_audit_events_organization_id","columns":["organization_id"]},
{"table":"pilot_human_decisions","name":"ix_pilot_human_decisions_lead_id","columns":["lead_id"]},
{"table":"pilot_metric_snapshots","name":"ix_pilot_metric_snapshots_organization_id","columns":["organization_id"]},
{"table":"pilot_observations","name":"ix_pilot_observations_organization_id","columns":["organization_id"]},
{"table":"pilot_observations","name":"ix_pilot_observations_source_event_id","columns":["source_event_id"]},
{"table":"pilot_stage_transitions","name":"ix_pilot_stage_transitions_organization_id","columns":["organization_id"]},
{"table":"pipeline_stage_configs","name":"ix_pipeline_stage_configs_organization_id","columns":["organization_id"]},
{"table":"plans","name":"ix_plans_is_active","columns":["is_active"]},
{"table":"policy_registry_entries","name":"ix_policy_registry_entries_entity_key","columns":["entity_key"]},
{"table":"price_book_entries","name":"ix_price_book_entries_unit_id","columns":["unit_id"]},
{"table":"project_buildings","name":"ix_project_buildings_deleted_at","columns":["deleted_at"]},
{"table":"project_floors","name":"ix_project_floors_organization_id","columns":["organization_id"]},
{"table":"project_launches","name":"ix_project_launches_campaign_id","columns":["campaign_id"]},
{"table":"project_launches","name":"ix_project_launches_deleted_at","columns":["deleted_at"]},
{"table":"project_launches","name":"ix_project_launches_project_id","columns":["project_id"]},
{"table":"project_phases","name":"ix_project_phases_deleted_at","columns":["deleted_at"]},
{"table":"project_phases","name":"ix_project_phases_status","columns":["status"]},
{"table":"project_price_books","name":"ix_project_price_books_deleted_at","columns":["deleted_at"]},
{"table":"project_price_books","name":"ix_project_price_books_status","columns":["status"]},
{"table":"project_units","name":"ix_project_units_booked_by_deal_id","columns":["booked_by_deal_id"]},
{"table":"project_units","name":"ix_project_units_building_id","columns":["building_id"]},
{"table":"project_units","name":"ix_project_units_channel_partner_id","columns":["channel_partner_id"]},
{"table":"project_units","name":"ix_project_units_deleted_at","columns":["deleted_at"]},
{"table":"project_units","name":"ix_project_units_floor_id","columns":["floor_id"]},
{"table":"project_units","name":"ix_project_units_inventory_status","columns":["inventory_status"]},
{"table":"project_units","name":"ix_project_units_last_reservation_idempotency_key","columns":["last_reservation_idempotency_key"]},
{"table":"project_units","name":"ix_project_units_phase_id","columns":["phase_id"]},
{"table":"project_units","name":"ix_project_units_property_listing_id","columns":["property_listing_id"]},
{"table":"project_units","name":"ix_project_units_reserved_by_deal_id","columns":["reserved_by_deal_id"]},
{"table":"prompt_versions","name":"ix_prompt_versions_is_active","columns":["is_active"]},
{"table":"prompt_versions","name":"ix_prompt_versions_organization_id","columns":["organization_id"]},
{"table":"property_fields","name":"ix_property_fields_schema_id","columns":["schema_id"]},
{"table":"property_listing_publications","name":"ix_property_listing_publications_campaign_id","columns":["campaign_id"]},
{"table":"property_listing_publications","name":"ix_property_listing_publications_deleted_at","columns":["deleted_at"]},
{"table":"property_listing_publications","name":"ix_property_listing_publications_project_id","columns":["project_id"]},
{"table":"property_listing_publications","name":"ix_property_listing_publications_property_listing_id","columns":["property_listing_id"]},
{"table":"property_listing_publications","name":"ix_property_listing_publications_status","columns":["status"]},
{"table":"property_listing_publications","name":"ix_property_listing_publications_unit_id","columns":["unit_id"]},
{"table":"property_payment_transactions","name":"ix_property_payment_transactions_booking_id","columns":["booking_id"]},
{"table":"property_payment_transactions","name":"ix_property_payment_transactions_payment_type","columns":["payment_type"]},
{"table":"property_payment_transactions","name":"ix_property_payment_transactions_status","columns":["status"]},
{"table":"property_schemas","name":"ix_property_schemas_country_id","columns":["country_id"]},
{"table":"property_schemas","name":"ix_property_schemas_market_id","columns":["market_id"]},
{"table":"property_schemas","name":"ix_property_schemas_organization_id","columns":["organization_id"]},
{"table":"property_shortlists","name":"ix_property_shortlists_project_id","columns":["project_id"]},
{"table":"property_shortlists","name":"ix_property_shortlists_property_listing_id","columns":["property_listing_id"]},
{"table":"property_shortlists","name":"ix_property_shortlists_status","columns":["status"]},
{"table":"property_shortlists","name":"ix_property_shortlists_unit_id","columns":["unit_id"]},
{"table":"provider_configurations","name":"ix_provider_configurations_market_id","columns":["market_id"]},
{"table":"provider_configurations","name":"ix_provider_configurations_provider_type","columns":["provider_type"]},
{"table":"qualification_profiles","name":"ix_qualification_profiles_lead_id","columns":["lead_id"]},
{"table":"real_estate_developers","name":"ix_real_estate_developers_city","columns":["city"]},
{"table":"real_estate_developers","name":"ix_real_estate_developers_deleted_at","columns":["deleted_at"]},
{"table":"real_estate_developers","name":"ix_real_estate_developers_rera_number","columns":["rera_number"]},
{"table":"real_estate_developers","name":"ix_real_estate_developers_status","columns":["status"]},
{"table":"real_estate_projects","name":"ix_real_estate_projects_deleted_at","columns":["deleted_at"]},
{"table":"real_estate_projects","name":"ix_real_estate_projects_micro_market","columns":["micro_market"]},
{"table":"real_estate_projects","name":"ix_real_estate_projects_project_type","columns":["project_type"]},
{"table":"real_estate_projects","name":"ix_real_estate_projects_rera_number","columns":["rera_number"]},
{"table":"real_estate_projects","name":"ix_real_estate_projects_slug","columns":["slug"]},
{"table":"real_estate_projects","name":"ix_real_estate_projects_status","columns":["status"]},
{"table":"real_estate_projects","name":"ix_real_estate_projects_transaction_type","columns":["transaction_type"]},
{"table":"recommendation_quality_snapshots","name":"ix_recommendation_quality_snapshots_recommendation_type","columns":["recommendation_type"]},
{"table":"regional_pipeline_stages","name":"ix_regional_pipeline_stages_pipeline_id","columns":["pipeline_id"]},
{"table":"regional_pipelines","name":"ix_regional_pipelines_country_id","columns":["country_id"]},
{"table":"regional_pipelines","name":"ix_regional_pipelines_market_id","columns":["market_id"]},
{"table":"regional_pipelines","name":"ix_regional_pipelines_organization_id","columns":["organization_id"]},
{"table":"revenue_events","name":"ix_revenue_events_event_type","columns":["event_type"]},
{"table":"revenue_events","name":"ix_revenue_events_occurred_at","columns":["occurred_at"]},
{"table":"revenue_feedback_logs","name":"ix_revenue_feedback_logs_broker_id","columns":["broker_id"]},
{"table":"revenue_feedback_logs","name":"ix_revenue_feedback_logs_lead_id","columns":["lead_id"]},
{"table":"revenue_feedback_logs","name":"ix_revenue_feedback_logs_property_id","columns":["property_id"]},
{"table":"revenue_funnel_snapshots","name":"ix_revenue_funnel_snapshots_snapshot_date","columns":["snapshot_date"]},
{"table":"revenue_leakage_events","name":"ix_revenue_leakage_events_leakage_reason","columns":["leakage_reason"]},
{"table":"revenue_leakage_events","name":"ix_revenue_leakage_events_lost_at_stage","columns":["lost_at_stage"]},
{"table":"revenue_opportunities","name":"ix_revenue_opportunities_deleted_at","columns":["deleted_at"]},
{"table":"revenue_opportunities","name":"ix_revenue_opportunities_expires_at","columns":["expires_at"]},
{"table":"revenue_opportunities","name":"ix_revenue_opportunities_match_score","columns":["match_score"]},
{"table":"revenue_opportunities","name":"ix_revenue_opportunities_opportunity_score","columns":["opportunity_score"]},
{"table":"revenue_opportunities","name":"ix_revenue_opportunities_opportunity_type","columns":["opportunity_type"]},
{"table":"revenue_opportunities","name":"ix_revenue_opportunities_priority","columns":["priority"]},
{"table":"revenue_opportunities","name":"ix_revenue_opportunities_status","columns":["status"]},
{"table":"revenue_opportunities","name":"ix_revenue_opportunities_urgency","columns":["urgency"]},
{"table":"sales_loop_audit_entries","name":"ix_sales_loop_audit_entries_event_id","columns":["event_id"]},
{"table":"sales_loop_audit_entries","name":"ix_sales_loop_audit_entries_lead_id","columns":["lead_id"]},
{"table":"sales_loop_dead_letters","name":"ix_sales_loop_dead_letters_event_type","columns":["event_type"]},
{"table":"sales_loop_dead_letters","name":"ix_sales_loop_dead_letters_lead_id","columns":["lead_id"]},
{"table":"sales_loop_events","name":"ix_sales_loop_events_broker_id","columns":["broker_id"]},
{"table":"sales_loop_events","name":"ix_sales_loop_events_causation_id","columns":["causation_id"]},
{"table":"sales_loop_events","name":"ix_sales_loop_events_event_type","columns":["event_type"]},
{"table":"sales_outcome_edges","name":"ix_sales_outcome_edges_from_entity_id","columns":["from_entity_id"]},
{"table":"sales_outcome_edges","name":"ix_sales_outcome_edges_to_entity_id","columns":["to_entity_id"]},
{"table":"sales_outcome_edges","name":"ix_sales_outcome_edges_transition_at","columns":["transition_at"]},
{"table":"sales_pipelines","name":"ix_sales_pipelines_deleted_at","columns":["deleted_at"]},
{"table":"site_visits","name":"ix_site_visits_assigned_agent_id","columns":["assigned_agent_id"]},
{"table":"site_visits","name":"ix_site_visits_deleted_at","columns":["deleted_at"]},
{"table":"site_visits","name":"ix_site_visits_lead_id","columns":["lead_id"]},
{"table":"site_visits","name":"ix_site_visits_project_id","columns":["project_id"]},
{"table":"site_visits","name":"ix_site_visits_property_listing_id","columns":["property_listing_id"]},
{"table":"site_visits","name":"ix_site_visits_scheduled_at","columns":["scheduled_at"]},
{"table":"site_visits","name":"ix_site_visits_scheduling_meeting_id","columns":["scheduling_meeting_id"]},
{"table":"site_visits","name":"ix_site_visits_status","columns":["status"]},
{"table":"site_visits","name":"ix_site_visits_unit_id","columns":["unit_id"]},
{"table":"tool_executions","name":"ix_tool_executions_tool_name","columns":["tool_name"]},
{"table":"tracking_links","name":"ix_tracking_links_campaign_id","columns":["campaign_id"]},
{"table":"tracking_links","name":"ix_tracking_links_channel_partner_id","columns":["channel_partner_id"]},
{"table":"tracking_links","name":"ix_tracking_links_landing_page_id","columns":["landing_page_id"]},
{"table":"translations","name":"ix_translations_locale","columns":["locale"]},
{"table":"translations","name":"ix_translations_translation_key","columns":["translation_key"]},
{"table":"unit_economics_snapshots","name":"ix_unit_economics_snapshots_period_end","columns":["period_end"]},
{"table":"unit_economics_snapshots","name":"ix_unit_economics_snapshots_period_start","columns":["period_start"]},
{"table":"unit_holds","name":"ix_unit_holds_booking_intent_id","columns":["booking_intent_id"]},
{"table":"unit_holds","name":"ix_unit_holds_deal_id","columns":["deal_id"]},
{"table":"unit_holds","name":"ix_unit_holds_expires_at","columns":["expires_at"]},
{"table":"unit_holds","name":"ix_unit_holds_idempotency_key","columns":["idempotency_key"]},
{"table":"unit_holds","name":"ix_unit_holds_status","columns":["status"]},
{"table":"usage_aggregates","name":"ix_usage_aggregates_billing_period_id","columns":["billing_period_id"]},
{"table":"usage_aggregates","name":"ix_usage_aggregates_meter_id","columns":["meter_id"]},
{"table":"usage_events","name":"ix_usage_events_billing_period_id","columns":["billing_period_id"]},
{"table":"usage_events","name":"ix_usage_events_event_name","columns":["event_name"]},
{"table":"usage_events","name":"ix_usage_events_meter_id","columns":["meter_id"]},
{"table":"usage_events","name":"ix_usage_events_occurred_at","columns":["occurred_at"]},
{"table":"users","name":"ix_users_deleted_at","columns":["deleted_at"]},
{"table":"users","name":"ix_users_workspace_id","columns":["workspace_id"]}
]
""")

INDEX_CATALOG = sa.text("""
SELECT tbl.relname AS table_name, idx.relname AS index_name,
       ind.indisvalid AND ind.indisready AND ind.indislive AS valid,
       ind.indisunique AS is_unique, am.amname AS method,
       pg_get_expr(ind.indpred, ind.indrelid) AS predicate,
       ARRAY(
           SELECT att.attname::text
           FROM unnest(ind.indkey) WITH ORDINALITY AS key(attnum, position)
           LEFT JOIN pg_attribute att
             ON att.attrelid = tbl.oid AND att.attnum = key.attnum
           WHERE key.position <= ind.indnkeyatts ORDER BY key.position
       ) AS columns
FROM pg_index ind
JOIN pg_class idx ON idx.oid = ind.indexrelid
JOIN pg_class tbl ON tbl.oid = ind.indrelid
JOIN pg_namespace ns ON ns.oid = tbl.relnamespace
JOIN pg_am am ON am.oid = idx.relam
WHERE ns.nspname = 'public'
""")


def _covers(actual, expected):
    return (
        actual["valid"]
        and actual["table_name"] == expected["table"]
        and actual["method"] == "btree"
        and actual["predicate"] is None
        and list(actual["columns"][: len(expected["columns"])]) == expected["columns"]
    )


def _owned_shape(actual, expected):
    return (
        actual["table_name"] == expected["table"]
        and actual["index_name"] == expected["name"]
        and actual["method"] == "btree"
        and actual["predicate"] is None
        and not actual["is_unique"]
        and list(actual["columns"]) == expected["columns"]
    )


def upgrade():
    context = op.get_context()
    if context.as_sql:
        raise RuntimeError("0057 requires online inspection of existing index coverage")
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError("0057 requires PostgreSQL concurrent index support")
    if context._in_external_transaction:
        raise RuntimeError("Run 0057 outside a caller-owned transaction")

    existing = [dict(row) for row in bind.execute(INDEX_CATALOG).mappings()]
    names = {row["index_name"]: row for row in existing}
    relations = set(
        bind.scalars(
            sa.text("""SELECT c.relname FROM pg_class c
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public'""")
        )
    )
    # Inspect every name before the first independently committed DDL operation.
    for spec in INDEXES:
        if any(_covers(row, spec) for row in existing):
            continue
        same_name = names.get(spec["name"])
        if same_name is not None:
            if same_name["valid"] or not _owned_shape(same_name, spec):
                raise RuntimeError(f"Index name/shape conflict: {spec['name']}")
        elif spec["name"] in relations:
            raise RuntimeError(
                f"Existing relation conflicts with index: {spec['name']}"
            )

    quote = bind.dialect.identifier_preparer.quote_identifier
    original_limits = {
        name: int(
            bind.scalar(
                sa.text("SELECT setting FROM pg_settings WHERE name=:name"),
                {"name": name},
            )
        )
        for name in ("lock_timeout", "statement_timeout")
    }
    created = 0
    with context.autocommit_block():
        try:
            for name, maximum in (
                ("lock_timeout", 5000),
                ("statement_timeout", 900000),
            ):
                configured = original_limits[name]
                value = min(configured, maximum) if configured else maximum
                bind.execute(
                    sa.text("SELECT set_config(:name,:value,false)"),
                    {"name": name, "value": str(value)},
                )
            for spec in INDEXES:
                if any(_covers(row, spec) for row in existing):
                    continue
                same_name = names.get(spec["name"])
                if same_name is not None:
                    bind.execute(
                        sa.text(
                            f"DROP INDEX CONCURRENTLY {quote('public')}.{quote(spec['name'])}"
                        )
                    )
                    existing.remove(same_name)
                columns = ", ".join(quote(column) for column in spec["columns"])
                bind.execute(
                    sa.text(
                        f"CREATE INDEX CONCURRENTLY {quote(spec['name'])} "
                        f"ON {quote('public')}.{quote(spec['table'])} ({columns})"
                    )
                )
                actual = next(
                    (
                        dict(row)
                        for row in bind.execute(INDEX_CATALOG).mappings()
                        if row["index_name"] == spec["name"]
                    ),
                    None,
                )
                if (
                    actual is None
                    or not _owned_shape(actual, spec)
                    or not _covers(actual, spec)
                ):
                    raise RuntimeError(
                        f"Concurrent index did not become valid: {spec['name']}"
                    )
                existing.append(actual)
                names[spec["name"]] = actual
                created += 1
        finally:
            for name, value in original_limits.items():
                bind.execute(
                    sa.text("SELECT set_config(:name,:value,false)"),
                    {"name": name, "value": str(value)},
                )
    logger.info(
        "0057: created %s indexes; reused coverage for %s plans",
        created,
        len(INDEXES) - created,
    )


def downgrade():
    raise RuntimeError(
        "0057 uses forward recovery; restore a reviewed backup for rollback"
    )
