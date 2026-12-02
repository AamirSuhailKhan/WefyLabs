# Local migration and recovery evidence

Recorded 9 November 2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. All executed operations below used owned synthetic loopback databases. No deployment or production rollback has been executed.

The canonical Alembic head is `0060_visit_response_evidence`. A fresh PostgreSQL16 database with pgvector was migrated through the baseline and additive migrations. There are412model tables and413public tables including Alembic. Existing schema comparison still reports493differences; server defaults were not included in that comparison. This is not schema parity approval.

`0059_unknown_rec_evidence` permits unknown recommendation evidence instead of inventing confidence or verification. Its downgrade refuses rows whose unknown values cannot be represented by the old schema. `0060_visit_response_evidence` adds calendar sync state, hash-only response links and append-only visit evidence. Its downgrade refuses populated evidence or known calendar state. Empty-schema roundtrips do not prove a populated downgrade is safe. Preserve evidence with a forward fix or a verified restore.

## Executed logical restore drill

Run `python scripts/launch/restore_drill.py` from the repository root after the owned local services have been initialized. The script verifies the source container label and loopback database, exports one repeatable-read snapshot, shares it with `pg_dump -Fc --snapshot`, and computes each public table's row count and sorted row-content fingerprint from that same snapshot. It creates a new randomly named restore database, runs `pg_restore --exit-on-error`, compares every table, then updates one synthetic lead inside a transaction and rolls it back. It never drops or overwrites the source database.

[restore-drill.json](evidence/restore-drill.json) records a successful413-table comparison at head0060, with all row counts/content fingerprints matching and the clone rollback preserving all tables. The retained custom-format dump is1,538,798bytes. Measured dump time was1.451seconds and restore time11.781seconds; total24.606seconds. These are one local drill's measurements, not an RTO promise. The clone database and ignored dump under `backups/v6/` were retained for inspection.

The snapshot procedure follows the PostgreSQL16 [pg_dump documentation](https://www.postgresql.org/docs/16/app-pgdump.html) and [snapshot synchronization contract](https://www.postgresql.org/docs/16/functions-admin.html#FUNCTIONS-SNAPSHOT-SYNCHRONIZATION).

## Actual missing-service recovery

On9November2026, Docker was stopped and the old disposable containers were absent. The recovery command verified the retained dump SHA256 against the earlier drill, created new owned loopback services with labelled persistent named volumes, restored the dump into the new empty database and matched all413table counts/content fingerprints at0060. [local-service-recovery.json](evidence/local-service-recovery.json) records this executed recovery. The old runtime file was retained only under ignored backups. No surviving source database was replaced or dropped.

Recovery reaches that backup snapshot; later unbacked synthetic writes are absent. Redis starts empty and no provider handoff is replayed. A graceful restart and persistence drill on the new services remains OPEN; persistent volumes alone are not proof of recovery. The optional recovery command refuses replacement while any recorded service still exists.

This proof covers logical public-table data on the same local Docker engine. It excludes offsite recovery, cluster roles/tablespaces, blobs/files outside PostgreSQL, Redis recovery, provider state and production traffic. API startup and complete workflow against the restored clone remain to be exercised. Encrypted offsite retention, access controls, retention expiry and a separate-host restore require their own authorization and proof.

## Application and import recovery limits

Use a compatible application version with additive schema changes; do not automatically downgrade evidence tables. Before a future authorized release, record the exact image/source digest, migration head, configuration, verified backup, traffic admission and rollback criteria. Stop new external effects during an incident, retain durable SENDING/UNKNOWN messages for reconciliation, and never blindly replay a provider handoff.

Permissioned import records a batch and audit receipt with a request hash and idempotency key. Repeating the identical request returns the same receipt; changed content under the same key is rejected. Import reversal and compensating treatment of records already contacted or edited are still OPEN. Deleting a batch is not a validated rollback procedure.


##0061 quota reservation increment

The owned local primary is at0061_quota_reservations:413model/414public tables.493existing metadata differences remain; defaults are not compared. New reservation metadata has no differences in the checked comparison. The pre-migration0060logical dump is retained under ignored backups and independently restored/verified.

Run `python scripts/launch/migration_roundtrip.py` for a new ownership-marked clone. It performs full fresh bootstrap, empty0061->0060->0061roundtrip, creates real synthetic budget evidence, attempts populated downgrade and requires refusal with every table fingerprint/head preserved. It never downgrades the primary and retains the clone. Current proof:evidence/quota-reservation-migration.json. Any populated quota ledger must use a reviewed forward fix or independently verified restore; destructive downgrade is refused.

Current graceful service-restart evidence includes all414tables and locally fsynced Redis probe at0061. This is not a power-loss/offsite or full Celery recovery proof. Fresh PostgreSQL/Redis setup now pins cached image digests. Runtime credentials and dumps remain ignored and must not be printed or staged.


##0062 unknown cost/usage evidence

The owned primary is now0062_unknown_cost_evidence. Run `python scripts/launch/migration_roundtrip.py --case cost-evidence` to create a new marked clone only. It proves fresh bootstrap, empty0062->0061->0062, legacy0/NaN incremental preservation with LEGACY_UNVERIFIED labels, future NULL/UNKNOWN defaults, and refusal of populated downgrade with all clone fingerprints/head unchanged. Proof:evidence/cost-evidence-migration.json. The default quota case now targets0061explicitly rather than a moving head.

Before upgrading the populated primary, independently restored a fresh0061logical backup:414tables, all counts/content hashes match, clone rollback unchanged (restore-drill.json; dump2027811bytes). The retained ignored dump/clone contain synthetic data only. Older proof is archived as restore-drill-before-cost-evidence.json. Do not downgrade populated cost/usage tables or replace unknown amounts with zero. Actual offsite/power-loss/complete-worker/deployment recovery and493legacy schema differences/default checks remainOPEN.

17November2026 recovery refresh:0062backup restored to a new retained local clone;414table counts/content fingerprints match and clone rollback preserves all tables. Dump2298099bytes;0.694seconds dump/10.887restore/18.415total. Evidence:restore-drill.json; prior0061proof archived as restore-drill-before-model-budgets.json. Same-host logical recovery only.


18November2026 currency mapping correction: the existing0014currency table has UUID id primary key, unique code and its unique index; the ORM omitted id and could not seed a real row. Model now matches that existing identity and uses Python UUID generation. No DDL/head/data changes were applied. Actual head0062;413models/414tables; no missing tables;490remaining metadata differences (previous493). Defaults remain unexamined. Current proof:evidence/postgres-schema.json; prior archived as fx-schema-before-currency-key.json. Targeted real PG currency inserts/conversions pass; this does not close the wider schema gate.

2December2026 CSV duplicate receipt repair: reviewed phone/email matches are now skipped before canonical reengagement, and unexpected canonical duplicates reject/roll back the complete batch including its deferred events. See CSV_IMPORT_DUPLICATE_CONTRACT.md. Historical receipts are not rewritten. Actual reversal of an accepted batch remains OPEN pending versioned lineage and edited/contacted/queued-work compensation review; the duplicate repair does not authorize deletion of retained batches.

2December2026 import lineage: new permissioned Recovery imports atomically store versioned lead-column hashes in the original audit receipt. An authorized read-only reversal-preview reports changed/missing active rows, preserves replay/original hashes and returns unavailable for historical/inconsistent lineage. This is a column observation, not cryptographic immutability or side-effect eligibility. Reversal remains unavailable and no retained batch has been reversed; see IMPORT_LINEAGE_OBSERVATIONS_CONTRACT.md.

2December2026 CSV intake policy: new CSV records skip optional activations/legacyfollowup enrollment and publish LeadImported observations with a server policy version. Default subscribers decline canonical historical CSV LeadCreated automation while history remains recorded. No retained schedules/events were cancelled or rewritten. Legacy worker queues and compensation still need review; actual reversal remains unavailable. See CSV_OBSERVATION_POLICY_CONTRACT.md.
