# PostgreSQL / Neon setup, migration and recovery

This is a repository runbook, not production authorization. Only owned local synthetic tests have been authorized and executed here. Do not run historical pilot, provider or destructive restore scripts against a customer database. Preserve the current Recovery preview contracts and separate L0/L1/L2 release gates.

## Local setup and verification

Use the checked-in npm locks, Python runtime lock and test requirements. Install Python3.11 with the Windows Python launcher, Docker Desktop and Node/npm first. The production Dockerfile pins Python3.11; this task's Windows host uses3.14, so host tests do not replace pinned container checks. From the repository root:

```powershell
py -3.11 -m venv .venv
$neonPython = (Resolve-Path .venv/Scripts/python.exe).Path
& $neonPython -m pip install -r apps/api/requirements.lock.txt -r apps/api/requirements-test.txt -r scripts/neon/requirements-verification.txt
npm ci
npm ci --prefix apps/web
docker pull pgvector/pgvector@sha256:0dd3149a06e4579a0d70d8fef9945636cd514005e7237deb27f9b67886f8dc4f
docker pull redis@sha256:e7723ff73d963f5cc6d9c4643ea3d989527a402a319239054e9472a7fb9219a2
& $neonPython scripts/launch/local_services.py
& $neonPython scripts/neon/rehearse.py --label founder-local-rehearsal-1
& $neonPython scripts/neon/verify.py --label founder-config-1 apps/api/tests/test_neon_database.py apps/api/tests/test_connection_pool_budget.py
& $neonPython scripts/launch/run_tests.py --label founder-v6-1 --pattern 'test_v6_*.py' --postgres --max-seconds 2400
& $neonPython scripts/launch/run_web_checks.py --label founder-web-1
```

Use a new evidence label on every attempt. `local_services.py` verifies container ownership and saves random local credentials only in ignored `docs/launch/runtime.local.json`. The rehearsal allocates a new database, never downgrades or replaces the lab database, and retains its source, restore target and dump. The test driver rejects external sockets and removes inherited app keys. Tests do not use a populated `.env` or a production connection. Do not set the main test suite's `DATABASE_URL` to Neon; its synthetic fixture guard intentionally rejects hosted URLs.

### Restricted runtime role smoke check

After the local rehearsal above, build a source-verified local API image and test a separate login against a new marked clone:

```powershell
& $neonPython scripts/research/v6_runtime/build_shipping_image.py --working-tree --label founder-role-image-1 --max-seconds 900
& $neonPython scripts/neon/verify_runtime_role.py --label founder-runtime-role-1 --build-label founder-role-image-1 --rehearsal-label founder-local-rehearsal-1
```

The tool checks source bytes and owned loopback container/database markers before cloning. It creates a temporary login without superuser/database-owner/create-role/replication/bypass-RLS privileges or memberships, grants application DML plus schema usage, and keeps Alembic revision writes denied. The actual image exercises ORM DML followed by rollback, and verifies denial of permanent/temporary DDL, privilege escalation and credential-catalog reads. The temporary login, secret file and owned container are removed; the marked clone is retained. Existing databases, migrations and primary service grants are unchanged. This is a local smoke test, not tenant-RLS certification or a complete per-table/hosted role policy. It refuses a stopped/foreign runtime; start only the known local services first. Never adapt this tool to a valuable or hosted database by disabling its ownership checks.

## Neon setup — pending administrator action

An authorized administrator must supply an explicitly disposable synthetic destination, confirm PostgreSQL16, region/residency, limits and extensions, and provision separate runtime/migration roles. Copy `.env.neon.example` to ignored `.env.neon.local` and replace placeholders locally. Use percent-encoded passwords in URLs. Never place URLs in a `NEXT_PUBLIC_*` variable or paste them into chat, shell arguments, screenshots or logs. Keep the migration role out of the API runtime environment.

`DATABASE_URL` is the application pooled URL. `DATABASE_DIRECT_URL` is the direct migration URL. Existing explicit `ALEMBIC_DATABASE_URL` and Alembic `-x db_url` overrides win; prefer environment injection so credentials do not enter process listings. Known Neon `-pooler` targets are refused for migrations. Fresh initialization and populated-source migration are separate procedures.

An explicit `ENV_FILE` never falls back to default files. If its path is missing, an explicitly injected `DATABASE_URL` is required; otherwise startup fails. Use an existing empty file for isolated tests and an existing ignored file for provisioned settings. Settings repr/str and validation text suppress credential values; avoid explicitly printing individual secret fields.

The driver supports `sslmode=require`, `verify-ca`, `verify-full` or existing `ssl=require`; each encrypted mode uses certificate **and hostname verification**. Use `verify-full`. Remove `channel_binding` only as an explicit operator choice of this verified-TLS alternative; asyncpg cannot implement that option. Unknown/repeated/conflicting connection options fail with sanitized configuration diagnostics. Custom CAs may use `sslrootcert`. Never bypass verification. Existing local non-TLS PostgreSQL remains supported.

Settings: `DATABASE_POOL_SIZE=3`, `DATABASE_MAX_OVERFLOW=2`, `DATABASE_POOL_TIMEOUT=30` seconds, `DATABASE_POOL_RECYCLE=1800` seconds, `DATABASE_CONNECT_TIMEOUT=10` seconds, `DATABASE_COMMAND_TIMEOUT=20` seconds, `DATABASE_STATEMENT_TIMEOUT=20000` milliseconds. These apply with either queue pooling or `DATABASE_USE_NULLPOOL=true`. NullPool needs a separate application concurrency bound. Direct migration defaults are a 900,000 ms statement timeout and 5,000 ms lock timeout; configure `DATABASE_MIGRATION_STATEMENT_TIMEOUT` / `DATABASE_MIGRATION_LOCK_TIMEOUT` only after reviewing index build and lock requirements. Migration engines always dispose in `finally`.

Current preview Render declaration: one process, pool 3 + overflow 2 = **5** possible app connections; two overlapping instances = **10**, plus an illustrative reserve of 10 = **20**. A migration adds one direct connection. Reserve includes other admin/test connections only if operators actually keep them within that bound. Workers and Beat are disabled in preview. Historical worker defaults, when separately authorized, are 2+1 per process and Beat 1+0; multiply by concurrency, instances and deployment overlap. Provider capacity must be measured, never inferred from these defaults.

After destination authorization and secure provisioning, inspect the target identity read-only before schema changes. On an **empty synthetic** destination:

```powershell
$env:ENV_FILE = (Resolve-Path .env.neon.local).Path
$neonPython = (Resolve-Path .venv/Scripts/python.exe).Path
Push-Location apps/api
& $neonPython -m alembic heads
& $neonPython -m alembic current
# Only after confirming this is the intended empty synthetic destination:
& $neonPython -m alembic upgrade head
& $neonPython -m alembic current
Pop-Location
```

The dedicated release runner remains the approved mechanism for an authorized populated deployment: `python scripts/release_migration.py --dry-run`, then the reviewed non-dry command from `apps/api`. It accepts recognized predecessor revisions and deliberately refuses an unknown/empty predecessor; initialize fresh synthetic schemas through Alembic. Do not rewrite applied migrations or launch migrations from multiple API instances.

Start a synthetic Neon preview without local PostgreSQL using `docker compose -f compose.neon.yml up --build -d` **after** its schema is ready. This file defines only API and Redis, removes the direct role from API settings, and forces preview/live-action/startup-DDL gates. Validate with `docker compose -f compose.neon.yml config --quiet`; do not print resolved configuration containing credentials. Port 6379 must be available. No worker or Beat service is included.

For a native API instead:

```powershell
$env:ENV_FILE = (Resolve-Path .env.neon.local).Path
$neonPython = (Resolve-Path .venv/Scripts/python.exe).Path
& $neonPython -m uvicorn app.main:app --app-dir apps/api --host 127.0.0.1 --port 8000
```

In a second terminal, set the frontend's reviewed public/internal API URLs and preview profile, then start it:

```powershell
$env:APPLICATION_PROFILE='recovery_preview'
$env:NEXT_PUBLIC_APPLICATION_PROFILE='recovery_preview'
$env:NEXT_PUBLIC_API_URL='http://127.0.0.1:8000/api/v1'
$env:BACKEND_INTERNAL_URL='http://127.0.0.1:8000/api/v1'
npm run dev --prefix apps/web
```

Use an administrator-provisioned synthetic account; public registration remains unavailable. Keep Redis and object storage separate from PostgreSQL. In this architecture Neon supplies PostgreSQL; existing authentication, Redis, Celery, API, frontend and provider services keep their current responsibilities and independent configuration.

## Synthetic migration / data validation

`scripts/neon/rehearse.py` performs local zero-to-head migration, seeds actual organization/member/broker/lead records, checks Unicode/JSON/array/null/UTC timestamp preservation, enforces unique/FK failures, tests rollback, pool exhaustion, statement cancellation, stale connection recovery and pool return. It runs `pg_dump -Fc` and `pg_restore --no-owner --exit-on-error` into another new local database, compares all public table row counts/content hashes, constraints, sequences, extension versions and revision. Equivalent varchar-array-to-text-array CHECK deparsing is narrowly normalized; no predicate or value is removed. It records schema drift separately rather than accepting drift as fixed. Backups remain ignored under `backups/neon`.

Hosted rehearsal remains **BLOCKED**: run the same categories against an authorized synthetic Neon destination before declaring migration verified. Verify runtime and direct role target the same database/branch, SSL, actual grants, default/schema privileges, `vector(768)`/HNSW, PgBouncer transactions, repeated prepared statements across different server backends, tenant permissions, API/Chrome journeys and suspend/wake behavior. Record actual cold/warm distributions separately. Never seed a hosted test with real customers. Existing local fixture runners are deliberately local-only and must not be bypassed to reach Neon.

Verify hosted TLS from the client connection and its certificate/hostname checks. Neon terminates TLS at its proxy, so backend `SHOW ssl` / `pg_stat_ssl` alone cannot certify the client link; see the [official secure-connection guidance](https://neon.com/docs/connect/connect-securely). Do not weaken verification based on that backend result.

## Authorized populated-source migration and future cutover

Before moving real data obtain separate authorization and privacy review; confirm source/destination project/branch/database/roles, region, extension/version compatibility, storage headroom, downtime, RPO/RTO and encrypted backup destination. Use a `pg_dump` client at least as new as the source server and a compatible destination (initial target PG16). Direct URLs go into secure libpq service files or secret injection, not command arguments. Backup roles/grants separately; `--no-owner` restores do not reproduce least-privilege grants automatically. Do not combine a full schema dump restore with migrations that recreate the same schema.

1. Rehearse with synthetic data first. Capture source revision, table counts/hashes, PK/FK/unique/check validity, sequence values, aggregates, timestamps, tenant ownership, auth records and extension versions. Restore into a **new empty** destination using custom-format dump and `pg_restore --no-owner --exit-on-error`.
2. Use consistent-snapshot backup. The local rehearsal's source has no concurrent writers. For a live source, coordinate a maintenance/write-freeze window and drain in-flight writes, or design and verify explicit replication/final synchronization. A dump alone does not include later writes.
3. Take final verified backup and record its checksum/time. Keep source intact. Restore, apply only needed newer revisions, repair grants, validate data and sequences, and run synthetic smoke tests before allowing customer writes.
4. Change server-side configuration during the agreed window. Confirm required revision/readiness, authentication, tenant isolation, allowed routes and booking denial. Monitor errors, pool waits, query latency, storage and compute. Abort on mismatched counts/revision, failed constraints, auth/tenant failures, unexpected writes/providers or unmet latency/recovery objectives.
5. Keep the write freeze until the rollback decision. Only resume after explicit cutover authorization and documented acceptance. No cutover is executed by this task.

## Backup, disaster recovery and rollback

Proposed starting objectives for administrator review: RPO 24 hours with encrypted daily off-provider logical backups, seven daily and four weekly retained copies, and restore rehearsals at least monthly and before risky migrations. Proposed RTO four hours needs an actual offsite restore timing exercise; localhost restore seconds do not certify it. Shorter business RPO requires more frequent verified backup or an appropriate provider history policy. Free's six-hour recovery window is not an offsite backup policy.

Before an authorized restore verify the artifact checksum, timestamp, completeness and PostgreSQL/extension compatibility. Restore into a new destination; verify all data, schema/revision, sequences, grants and auth before routing traffic. Include external object storage, Redis durability requirements and secret recovery in a separate disaster plan. Current rehearsal verifies only PostgreSQL, not a regional outage or offsite recovery. Never delete the original database or backups automatically.

Before any writes on Neon, rollback can keep traffic frozen and restore the prior application configuration after checking source consistency. **After writes on Neon, switching DATABASE_URL back loses those writes.** Freeze both sides; identify the authoritative write set; reconcile/replay changes under approval into a new recovered source; compare integrity and tenant/auth records; only then resume traffic. If forward migrations are irreversible, prefer a reviewed forward fix or new-destination restore plus reconciliation. Never run `alembic downgrade` on valuable data merely to revert code; existing vector/index/evidence migrations deliberately refuse destructive reversal.

Credential rotation: an administrator creates a replacement least-privilege role/secret, injects it into the intended environment, restarts/drains app pools, verifies identity/readiness/auth and revokes the old credential after all clients drain. Do not log connection URLs. Keep schema owners and runtime roles distinct. A role change requires default privileges and all current table/sequence grants reviewed.

## Troubleshooting / observability

Use `/health/liveness` for process checks and `/health/readiness` for real database/cache availability (503 if unavailable, checks bounded at three seconds). Ten-second connection timeout permits application requests more wake time than the readiness probe; a cold compute may briefly stay unready. Do not automatically retry writes with an ambiguous outcome. SQLAlchemy pre-ping repairs stale idle connections; cancellation requires rollback. PostgreSQL/asyncpg runtime exceptions hide SQL parameters, and health/config/release diagnostics suppress credential-bearing values.

Inspect `pg_stat_activity` with the reporting/admin role for app names, active/idle-in-transaction counts and transaction ages, and `pg_stat_statements` only if approved/available. Collect pool checkout waits/timeouts, DB/API error counts, query latency and storage/compute trends using existing logs/provider metrics. No paid monitoring stack or synthetic keep-alive was added. Persistent pool waits, unavailable DB, invalid CA roots, wrong head, prepared-statement failures or tenant/auth violations block readiness and need investigation. Avoid exporting query literals or customer records into logs.
