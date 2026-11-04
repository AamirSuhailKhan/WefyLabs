# Schema 0058: migration and recovery procedure

This procedure describes the implemented migrations and local verification. It
does not authorize a hosted rollout or certify the complete product for release.
The execution ledger records the remaining acceptance work.

## Artifact and target selection

Use one immutable API artifact for the API, workers, Beat and migration job.
Select the database explicitly. Check the resolved host, port, database name and
current Alembic revision before running any migration. Never use an ambient
developer `.env` as the production migration target.

The imports candidate below is historical and superseded by the intake-authority
security correction. It must not be selected for a rollout. Use the execution
ledger to identify the replacement artifact and its verification state.

The historical local imports candidate is
`wefylabs-master-api:candidate-imports-20261101`, manifest
`9f6916436907884cb20b257fd5c91f6f4377adae42f0bf92503604a803f344b5`.
Its 1,084 checked source files matched the workspace at packaging. Later source
changes require another artifact and verification; a reused tag is insufficient.

## Before an approved rollout

1. Stop writes and drain or pause affected API/worker jobs in the approved window.
   Include CSV imports, promise/task writes, ingestion and webhook claims.
2. Take a consistent database backup. Restore it into a separate database and
   compare row counts/content, columns, indexes and constraint behavior.
3. Back up private document objects and configuration separately. A PostgreSQL
   dump does not contain S3 objects, Redis work or credentials.
4. Run the 0056 preflight against the approved target. NULL required values,
   duplicate uniqueness candidates and orphan parents require reviewed data
   correction. Do not invent values or delete conflicting rows to pass it.
5. Establish the target's actual lock, storage and migration-time budget. Local
   empty/synthetic database timings do not establish a hosted maintenance window.

## Apply and verify

Run `python -m alembic upgrade head` using the explicit target and approved
artifact. Alembic uses a transaction per migration. A failure in a later migration
does not roll back migrations already committed.

| Revision | Behavior |
| --- | --- |
| 0056 | Preserves JSON/array values as JSONB, widens reviewed capacities, reconciles required fields/foreign keys/uniqueness after preflight. Acquires table locks. |
| 0057 | Reuses equivalent valid lookup indexes and builds missing BTree paths concurrently, one at a time. Each index commits independently. |
| 0058 | Adds missing timestamp defaults and reconciles explicit-input/unmeasured defaults for future inserts. Existing rows are not rewritten. |

Do not wrap 0057 in a caller-owned transaction: PostgreSQL concurrent index DDL
must run outside it. The migration refuses that execution mode. It preserves
tighter existing timeout limits and bounds otherwise-unbounded index statements
to 15 minutes and lock waits to five seconds, restoring session settings afterward.

After success, check the actual Alembic revision, invalid indexes, row evidence
and model/schema compatibility. Verify readiness with the actual database and
Redis, then exercise the affected workflows using an isolated test tenant.
Keep traffic paused if those checks fail.

## Interrupted or rejected migration

For a 0056/0058 preflight failure, inspect the reported field/constraint and the
transaction outcome before retrying. The migration refuses unexpected types or
defaults rather than overwriting unreviewed schema changes.

For an interrupted 0057, retain its logs and inspect `pg_index.indisvalid`. Retry
the same reviewed artifact. It reuses completed coverage and can rebuild an
invalid index only when its frozen name, table and complete shape match. A valid
conflicting name or unexpected shape stops the migration for review. Do not
drop valid custom indexes or manually stamp the revision as complete.

These migrations intentionally refuse automatic downgrade. Reversing JSONB
values, restored integrity or widened capacities can lose newer business data.
Recover through a reviewed forward migration, or restore the authorized backup
into a **new database**, verify it and explicitly switch the application target.
Never overwrite the active database as an unverified rollback shortcut.

When writes have occurred after the backup, account for those writes before a
restore-based switch. The local drill does not establish PITR or a production
RPO/RTO. Any Redis messages referring to the abandoned database need explicit
reconciliation before consumers resume.

## Verified local evidence

The current local drill restored `wefylabs_master_test` into the separate
`wefylabs_restore_0058_test` database. All 411 table counts/content digests,
6,085 columns and 2,232 indexes matched. All 865 constraints agreed after
PostgreSQL dump-format cast normalization; 102 behavior comparisons passed.
The dump SHA256 is
`242a7030d371e6985170329255cff214f89bbe3e7e7dbe1312ee08b5c523b4fe`.

A second, initially empty `wefylabs_fresh_integrity_test` database upgraded from
zero to 0058 with zero missing model tables/columns, incompatible types,
nullability/FK differences, uncovered lookup paths or unequivalent uniqueness.
No invalid indexes remained. Local Windows and locked Linux PostgreSQL tests
also exercised interrupted concurrent index recovery and insert semantics.

Raw local evidence is under `scratch/master-0058-*`,
`scratch/master-fresh-integrity-*` and `scratch/master-native-integrity-linux.*`.
See the [execution ledger](../audits/WEFYLABS_MASTER_EXECUTION_LEDGER.md) for
limitations and the current full-regression result. Browser acceptance and
hosted/provider verification are separate gates.
