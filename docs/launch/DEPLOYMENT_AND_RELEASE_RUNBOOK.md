# Deployment and release runbook

10 November 2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. No hosted deployment, account setup, domain/DNS change, image push, real credential use or billable resource has been performed. This procedure prepares a reviewable release; execution outside the owned local environment requires separate explicit authorization.

## Local release verification

From the repository root, use the existing installed dependencies and owned persistent services. Inspect source control before staging; preserve concurrent user changes. Do not copy a populated workspace `.env` into a test snapshot.

```powershell
python scripts/launch/local_services.py
python scripts/launch/database_check.py
python scripts/launch/route_inventory.py
python scripts/launch/test_secret_scan.py
python scripts/launch/scan_secrets.py
python scripts/launch/run_tests.py --pattern 'test_v6_*.py' --label release-postgres --postgres
python scripts/launch/run_pytest.py --label release-backend --workers 4
python scripts/launch/run_web_checks.py --label release-web typecheck test lint build
```

`database_check.py` applies forward migrations to the verified owned local database; it is not a production preflight. `run_pytest.py` freezes tracked/staged source and sanitizes environment/network access. Stage intended new application/helper files before snapshot creation; never stage unrelated user work. `run_web_checks.py` includes eligible concurrent frontend source read-only and records its snapshot; a successful snapshot does not imply those files belong in this release commit. Preserve all failure evidence and actual skipped counts. Source hashes distinguish overlapping increments.

Before a final rehearsal, read [FULL_STACK_DEMO.md](FULL_STACK_DEMO.md), run `python scripts/launch/local_demo.py --mode launch --production`, then the documented browser harness. Stop only verified owned processes with `python scripts/launch/local_demo.py --mode stop`. Real local API/PG/Redis/Celery plus simulated provider acceptance proves a local workflow; it is not live delivery or external identity-provider proof.

## Candidate acceptance and packaging

Freeze exact source/artifact hashes, migration head and environment/dependency versions. Require passing complete backend and frontend checks, current scoped PG/worker/browser evidence, classified schema/default differences, bounded actual handoff budgets, permissions/privacy checks and operator recovery proof. L0 remains RED until unresolved conditions in [QUALITY_GATES.md](QUALITY_GATES.md) are closed. Do not label targeted test passes a complete release pass.

The current database head is0061 with413model tables and414public tables.493legacy metadata differences and unexamined server defaults prevent a parity claim.0059/0060/0061 populated downgrade guards must not be bypassed. Restore into a separately named marked clone, inspect content fingerprints and application invariants, and obtain owner acceptance of data loss before any cutover. See [MIGRATION_AND_ROLLBACK.md](MIGRATION_AND_ROLLBACK.md).

The existing repository compose/CI files are not certified production manifests. They include development settings and placeholder service credentials. Two existing CI workflows have different dependency/database/smoke assumptions; no hosted run is verified here. The added `launch-source-safety.yml` defines a metadata-only secret-shape gate with no deploy step, but has only local scanner verification. Do not run a deploy or publish based solely on a prepared workflow file.

## Environment and ownership contract

[v6.staging.env.example](../../config/templates/v6.staging.env.example) is an inert supported-setting template; blank resource URLs/secrets deliberately fail startup. Keep secrets in an approved secret manager, inject them separately into API/workers/schedulers, and never place them in frontend public variables or image layers. Model transports now default off and can boot without a vendor key; enabling requires both external/model flags, selected credentials, current operator policy and finite scoped request/currency budgets. No model transport has been activated. A default-off messaging flag does not establish that every legacy AI/provider path is gated.

| Required decision | Current state | Review evidence needed |
|---|---|---|
| Hosting account, resource owner, billing ceiling and region | UNASSIGNED | Explicit approval and resource inventory |
| Domain, HTTPS/TLS termination, allowed hosts, CORS and cookies | UNVERIFIED | Real configuration and browser/proxy security checks |
| Database TLS, pool/concurrency and connection limits | UNVERIFIED | Approved endpoint settings and measured load budget |
| Queue ownership, worker concurrency, scheduler singleton and shutdown | UNVERIFIED | Actual process manager and restart/reconciliation drill |
| Image/dependency pinning, resource limits and artifact provenance | PARTIAL | Reviewed digests/lock files, build and vulnerability evidence |
| Monitoring, error/queue/budget alerts and on-call owner | UNASSIGNED | Delivered test alerts and accountable escalation |
| Offsite backups, retention, RPO/RTO and restore owner | UNVERIFIED | Actual restore and data-loss acceptance |
| Customer/provider/data rights and financial authorization | EXTERNAL_BLOCKED | Approved accounts, permissions, terms and finite budgets |

## Authorized canary procedure

After the owner authorizes the concrete candidate and named resources, deploy first to an approved non-production customer-free environment. Verify certificates, secret loading, fail-closed readiness and current database head before enabling workers. Run synthetic tenant/permission/import/review/queue/visit/export and stop/restart probes with every external transport still disabled. Inspect actual outcomes and costs; never substitute screenshots for request/worker evidence.

Any provider sandbox, real calendar write, message, model spend, payment or customer contact needs its own authorization and applicable rights/consent. Enable one bounded tenant/capability only after current review, finite reservations, unknown-outcome reconciliation, monitoring and rollback owner are verified. Expand only on measured evidence. On a P0, contain affected work and follow [INCIDENT_AND_SUPPORT_RUNBOOK.md](INCIDENT_AND_SUPPORT_RUNBOOK.md); do not replay uncertain handoffs or destructively downgrade evidence tables.

No canary percentage, production capacity, support SLA, recovery objective or spend amount is invented. Record those approved values and observed results before declaring L1 READY or L2 AUTHORIZED & VERIFIED.
