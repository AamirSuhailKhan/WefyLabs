# Current schema triage

8 December 2026. The existing catalog inspector completed a repeatable-read **READ ONLY** transaction. No migration, default expression, application-row query or DDL was executed. Full application tests remain at the unchanged source recorded in the main report.

## Reconciled counts

| Finding | Count | Meaning |
| --- | ---: | --- |
| Model / database tables | 413 / 414 | Extra database table includes Alembic revision tracking |
| Missing model tables / columns | 0 / 0 | Every mapped table and column exists |
| Structural operations | 490 | Preserved review candidates |
| Database-only server defaults | 543 | Need caller/domain review, not bulk removal |
| Combined earlier comparison entries | 1033 | 490 +543; no new drift inferred |
| Other textual default representations | 23 | 22 literal/cast representations;1 time expression |

The older 1,033-entry rehearsal and this 490-operation catalog use different default-comparison modes. They reconcile; the reduction is not a schema fix. Current catalog values match the older read-only inventory counts. No automatic reconciliation is authorized.

## Default review

Database-only defaults grouped by client-side default kind: {"CALLABLE_NOT_EXECUTED": 114, "ScalarElementColumnDefault": 429}. Client-side defaults do not automatically apply to raw SQL writers. Their presence is not semantic approval.

| Field | Database default | Model server default | Review |
| --- | --- | --- | --- |
| ai_request_records.cost_status | `'UNKNOWN'::character varying` | `UNKNOWN` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| ai_request_records.usage_status | `'UNKNOWN'::character varying` | `UNKNOWN` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| brokers.subscription_status | `'trial'::character varying` | `'trial'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| brokers.onboarding_status | `'AUTHENTICATED_NOT_ONBOARDED'::character varying` | `'AUTHENTICATED_NOT_ONBOARDED'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| brokers.trial_ends_at | `(now() + '7 days'::interval)` | `now() + interval '7 days'` | TIME_EXPRESSION_REVIEW; business meaning OPEN |
| conversations.message_type | `'text'::character varying` | `'text'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| cost_events.cost_status | `'UNKNOWN'::character varying` | `UNKNOWN` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| entitlement_reservations.status | `'RESERVED'::character varying` | `RESERVED` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| follow_ups.status | `'scheduled'::character varying` | `'scheduled'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| leads.source | `'manual'::character varying` | `'manual'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| leads.score | `'pending'::character varying` | `'pending'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| leads.preferred_locations | `'{}'::character varying[]` | `'{}'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| leads.status | `'pending'::character varying` | `'pending'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| leads.pipeline_stage | `'new'::character varying` | `'new'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| leads.country_confidence | `'0'::double precision` | `0.0` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| leads.notes | `'[]'::jsonb` | `'[]'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| llm_usage.cost_status | `'UNKNOWN'::character varying` | `UNKNOWN` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| llm_usage.usage_status | `'UNKNOWN'::character varying` | `UNKNOWN` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| scheduling_meetings.calendar_sync_status | `'UNKNOWN'::character varying` | `UNKNOWN` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| scores.extracted_data | `'{}'::jsonb` | `'{}'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| subscriptions.currency | `'INR'::character varying` | `'INR'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| subscriptions.status | `'created'::character varying` | `'created'` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |
| unit_economics_snapshots.evidence_status | `'RECORDED_ONLY'::character varying` | `RECORDED_ONLY` | REVIEWED_LITERAL_OR_CAST_REPRESENTATION; business meaning OPEN |

Literal/cast review covers the displayed concrete pairs only. It does not strip arbitrary casts or evaluate SQL. The trial-end interval expression remains separately open. Currency labels, status defaults and confidence values are not certified as truthful observations by this comparison.

## Database-only columns to preserve

| Table | Column | Catalog type |
| --- | --- | --- |
| commitments | evidence | JSONB |
| commitments | missed_at | TIMESTAMP |
| data_residency_policies | country_id | UUID |
| data_residency_policies | requires_encryption | BOOLEAN |
| data_residency_policies | pii_fields | ARRAY |
| data_residency_policies | retention_days | INTEGER |
| data_residency_policies | policy_key | VARCHAR(100) |
| data_residency_policies | is_active | BOOLEAN |
| holidays | created_at | TIMESTAMP |
| holidays | is_public | BOOLEAN |
| holidays | holiday_type | VARCHAR(30) |
| knowledge_embeddings | embedding | NULL |
| leads | version | INTEGER |
| leads | deleted_by | VARCHAR(36) |
| market_configurations | override_property_types | ARRAY |
| market_configurations | override_currency_code | VARCHAR(3) |
| market_configurations | override_lead_sources | ARRAY |
| market_configurations | additional_config | JSONB |
| market_configurations | override_timezone | VARCHAR(100) |
| market_feature_flags | config_json | JSONB |
| markets | metadata_json | JSONB |
| regional_pipeline_stages | is_terminal | BOOLEAN |
| regional_pipeline_stages | is_won | BOOLEAN |
| regional_pipelines | slug | VARCHAR(100) |
| scheduling_meetings | opportunity_id | UUID |
| translations | is_active | BOOLEAN |

Autogenerate removal proposals are not deletion instructions. The vector column, residency fields and historical evidence remain intact.

## Constraint and index review

The inspector identifies91 index-signature/name pairs (182 operations),30 unique-index representation candidates,243 other index operations and9 remaining constraint/FK operations. The9 include two unique-constraint name pairs (market rollouts and translations), the lead-source webhook-token constraint versus its existing unique index, and preserved country/market/outbox uniqueness plus residency FK. Existing unique indexes are not a reason to drop enforcing constraints. Dependency, deferrability, null and caller semantics remain required review.

Source artifacts: [catalog](../launch/evidence/neon-schema-catalog-20261208.json), [all differences](../launch/evidence/neon-schema-catalog-20261208-differences.json), [all defaults](../launch/evidence/neon-schema-catalog-20261208-defaults.json), [triage JSON](evidence/schema-triage-20261208.json). Exact parity remains **OPEN**.
