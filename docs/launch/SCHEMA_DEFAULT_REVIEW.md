# Read-only schema and default review

24November2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. The [catalog inventory](evidence/schema-default-inventory-20261124-final.json) ran against the verified owned loopback PostgreSQL database at0062_unknown_cost_evidence. It observed413model tables/414database tables, no missing model tables/columns,490difference operations and6105column-default metadata entries. **No migration, DDL, application-row query, default evaluation or database mutation was performed.** This is classification evidence, not schema parity or semantic acceptance.

The audit uses a repeatable-read READ ONLY transaction with bounded statement/lock/parent timeouts. It imports canonical model metadata without application lifespan/provider startup. It reads catalog/default strings and keeps client-side callables as names without invoking them. Container/workspace/loopback bindings are verified before connection; a stopped/foreign database is refused rather than started or replaced. The tool hash and actual SQLAlchemy2.0.51/Alembic1.18.5 versions are recorded.

Two earlier attempts failed while rendering the PostgreSQL-only trial-date default using a generic compiler. The debug failure/trace is retained; compiling model expressions for PostgreSQL repairs the audit renderer without changing a model or database default. The first attempt has only an ignored local log, not a successful parity artifact. Reflection also warns that the vector embedding type is not recognized; vector type/dimension acceptance remains open. No silent equivalence claim is made for unrecognized types.

## Structural operations remain open

| Candidate class | Operation count | Interpretation / required decision |
|---|---:|---|
| Index-signature/name-change candidate |182|91paired add/remove operations share the captured signature. Review names, SQL callers/ON CONFLICT, dependencies, deployment locks and complete dialect options; no automatic rename/drop |
| Unique-index representation candidate |30|A removed uniqueness constraint has a proposed unique index over the captured columns. Deferrability, FK dependencies, constraint-name use and null semantics still require review |
| Other index review |243|No validated equivalence/performance decision; preserve current objects until actual access/constraint requirements are known |
| Legacy-column preserve |26|Autogenerate proposes removals because fields are not mapped. Preserve data/history; absence from ORM is not permission to drop |
| Constraint/FK review |9|Review intended uniqueness/referential contracts and data before any change |

Counts are operations, not distinct business defects, and remain490after classification. [Structured differences](evidence/schema-default-inventory-20261124-final-differences.json) retain IDs, objects, related candidate IDs, OPEN review state and migration_authorized=false. Do not apply generated autogenerate output as a migration. The [Alembic autogenerate documentation](https://alembic.sqlalchemy.org/en/latest/autogenerate.html) describes generated changes as candidates needing review.

## Default inventory is not semantic equality

| Metadata class | Columns | Limit |
|---|---:|---|
| Absent in database and model server defaults |5068|Client-side defaults may still exist; raw SQL and ORM insertion semantics differ |
| Text identical |471|Not a domain/semantic review or evidence that the value is truthful for every caller |
| Database-only server default |543|May intentionally accompany a client-side default, or may manufacture a value for an unreviewed raw writer; inspect the actual field/caller |
| Text different / equivalence unknown |23|Includes literal casts, JSON/array syntax and a trial-date expression. Do not count each textual difference as a business defect or evaluate arbitrary expressions to compare them |

The [full metadata inventory](evidence/schema-default-inventory-20261124-final-defaults.json) records actual database/default text, model server/client/on-update defaults, nullability/type and review state for each of6105columns. Strings supplied as SQLAlchemy server-default literals and SQL expression objects are different representations; literal quoting/casts may explain a difference. The inventory intentionally does not infer equivalence from stripping arbitrary casts, parentheses or whitespace inside SQL literals.

Automatic server-default equivalence is disabled. The [Alembic runtime documentation](https://alembic.sqlalchemy.org/en/latest/api/runtime.html#alembic.runtime.environment.EnvironmentContext.configure.params.compare_server_default) notes that PostgreSQL default comparison may execute expressions; the read-only inventory instead captures their definitions. No UUID, sequence, time or other default is invoked by this tool.

## Reconcile by domain before changing storage

Prioritize currency/country defaults used in inventory/price books, financial defaults exposed as measured costs/revenue, and confidence-like defaults that might be presented as calibrated evidence. A configured policy threshold or an initialized counter is not automatically a fabricated observation; trace its actual writer, meaning and UI/API consumer. Existing INR/AED/country labels must not be rewritten or relabelled verified without source evidence. Existing stock summaries retain STORED_LABEL_UNVERIFIED/RECORDED_UNVERIFIED and cannot supply that provenance.

For each proposed repair, record the intended field contract, source/actor evidence, missing-input behavior, legacy preservation, affected HTTP/worker/raw writers, actual downstream use and a negative regression. Test migration/up/down/populated guards and raw/ORM behavior on a marked clone with an executed backup/restore proof before applying an authorized local change. Do not replace490differences with a guessed bulk migration, delete26legacy fields or treat lower diff counts as launch readiness. Semantic default decisions, vector reflection, full constraint/index intent and shipping-database acceptance remain OPEN.
