# Provider assessment — rechecked 8 December 2026

Official documentation was checked during this task. No account, project, subscription or hosted database was created. The founder chose to continue locally while Neon access is pending.

Plans, transaction-pooling and secure-connection references were reopened on8 December; the plans page reports an update on7 December. Published allowances below were unchanged from the earlier check. This is documentation verification, not verification of a provisioned account.

The current [plan reference](https://neon.com/docs/introduction/plans) lists Free allowances of 100 projects, 10 branches/project, 100 CU-hours/project/month, 1 GB database storage/project (20 GB/account), 5 GB public transfer/project/month and compute up to 2 CU. Free compute suspends after five idle minutes. Restore history is six hours, capped at 1 GB of changes, with one manual snapshot. Free lacks an uptime SLA. Compute/transfer exhaustion suspends access; storage limits reject growth operations. An upgrade is an administrator decision. Paid Launch lists $0.106/CU-hour and $0.35/GB-month, with transfer and other charges assessed separately. These are retrieved published limits, not a reservation or guarantee for this account. Recheck the console before provisioning.

Older articles still advertise different limits. This assessment uses the current plan reference and [pricing page](https://neon.com/pricing), not cached historical articles.

The [compatibility reference](https://neon.com/docs/reference/compatibility) lists PostgreSQL 14–19, with 18 the default. Select **16** initially to match the repository's actual local database and reduce simultaneous changes. [pgvector is supported](https://neon.com/docs/extensions/pg-extensions); the current matrix lists 0.8.7. The destination's actual installed version, privileges, HNSW behavior and vector data remain unverified until a disposable branch is available. Neon managed roles do not imply full PostgreSQL superuser access; runtime should not receive migration ownership privileges.

[Transaction pooling](https://neon.com/docs/connect/connection-pooling) supports protocol prepared statements. Keep driver cache defaults pending a live test. Use a direct connection for migrations, concurrent indexes, backup/restore and session-dependent operations. Application transaction advisory locks are scoped to the current transaction and need a live concurrency rehearsal. The runtime now applies schema/statement settings with transaction-local `set_config`; it does not rely on persistent session `SET` through the pooler. Pooled client capacity (documented as up to 10,000) is not database execution capacity. Read actual `max_connections` and the configured pooler budget before deployment.

[TLS guidance](https://neon.com/docs/connect/connect-securely) recommends `verify-full`. asyncpg 0.31 does not accept `channel_binding`; this code rejects that option instead of discarding an explicit security requirement. An operator can explicitly choose the documented `sslmode=verify-full` alternative without `channel_binding`. The adapter uses Python's trusted CA store and hostname verification. Certificate verification failure is a configuration failure, never grounds to disable verification.

[Available regions](https://neon.com/docs/introduction/regions) include Singapore, Sydney, Frankfurt, London, three US regions and São Paulo. Application hosting location and customer residency requirements have not been established. Therefore a final region selection is **BLOCKED**. Singapore is a candidate only if the backend is hosted nearby and approved residency permits it. Do not select a region merely from the founder's timezone. Measure API-host-to-database latency first; project region changes require a new project/migration.

## Illustrative workload model

These are planning assumptions, not measured customer usage or claims that a workspace count fits a plan. Every workspace has three users making 30 API requests per working day (22 days/month), three SQL queries/request, and at most two concurrent database transactions at a peak user action. Assume 2,000 retained leads/workspace, related events and indexes totaling **52 MB/workspace**, a 90-day retention policy and 4 KiB average SQL result transfer/API request. No live provider jobs are enabled; imports and human reviews are included in the request assumption. Add the measured empty-schema footprint and actual storage growth, external object storage, backups, Redis, web/API hosting, taxes and provider costs separately.

The compute duty schedules below are explicit hypothetical inputs, requiring load measurements before they become budgets. Compute price calculation uses Launch rates, even where Free might suffice. No paid resources are authorized.

| Scenario | API requests/month | SQL queries/month | Data estimate | Database transfer estimate | Assumed compute schedule | CU-hours | Illustrative Launch compute + data/month |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| Development only | 10,000 | 30,000 | 0.1 GB | 0.04 GB | 0.25 CU × 40 active h | 10 | $1.10 |
| 10 workspaces | 19,800 | 59,400 | 0.52 GB | 0.08 GB | 0.25 CU × 200 h | 50 | $5.48 |
| 100 workspaces | 198,000 | 594,000 | 5.2 GB | 0.81 GB | 0.5 CU × 400 h | 200 | $23.02 |
| 1,000 workspaces | 1,980,000 | 5,940,000 | 52 GB | 8.11 GB | 2 CU × 500 h | 1,000 | $124.20 |
| 10,000 workspaces | 19,800,000 | 59,400,000 | 520 GB | 81.10 GB | 8 CU × 730 h | 5,840 | $801.04 |

Database transfer includes neither full exports nor protocol overhead, replication, authentication, backup transfer or provider traffic. Compute wake periods and readiness polling can dominate low-volume compute usage. Avoid artificial keep-alives. Use liveness for frequent process probes; readiness must still query the database when deciding whether it can serve requests.

Free is a **candidate** for synthetic development, CI and intermittent demonstrations after measuring schema footprint/usage and enforcing branch cleanup. Staging needs availability expectations and backup objectives reviewed first. Customer pilots and production are **not assessed as suitable for Free** without actual traffic, privacy, restore and reliability evidence.

The current Render template probes `/health/readiness`, which executes `SELECT 1`. If the host calls it more frequently than the suspension interval, it can prevent scale-to-zero even with no customers. At an illustrative steady0.25 CU for730 hours, compute is182.5 CU-hours/month, exceeding the published100 allowance. Confirm the actual host probe schedule and compute duty cycle before choosing Free. Preserve truthful readiness; do not disguise DB failure as healthy to reduce billing. The optional Compose container health probe uses liveness, while readiness remains available for traffic/startup decisions. See [scale-to-zero behavior](https://neon.com/docs/introduction/scale-to-zero).

Review at 70% of storage, compute or transfer allowance; at 70% of the agreed connection budget; any recurring pool timeout; sustained p95 latency above the product SLO; failed restore; or retention exceeding six hours of provider recovery. Alerts and planned capacity review do not authorize automatic purchasing. Index/query/caching work, read replicas, archival, partitioning and analytics separation should follow measured bottlenecks. Standard PostgreSQL dump/restore and environment configuration preserve an exit path to another provider.
