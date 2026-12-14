# Source preservation notes

The archive was assembled before any application/test source edits. Its 6,135 file entries passed ZIP CRC verification. The recorded Git status was taken when archive assembly finished, so it also includes newly generated V9 baseline evidence and the V9 output directory. These V9-prefixed paths are task artifacts, not founder work. The archive manifest is the authority for preserved bytes.

The ten tracked modifications shown by the first repository inspection all predate this task: Alembic env, idempotency middleware, main, global models and three regional services, evidence_source.py, build_shipping_image.py, run_container_checks.py. The pre-existing untracked migration_lock, idempotency/lock/regional/source-snapshot tests, V7 inventory/run/schema tools and evidence were preserved. No staged changes existed.

The V9 application edit is limited to six added normalizer lines. No previous source hunks were changed. No commit, staging, push, production deployment or hosted operation occurred.
