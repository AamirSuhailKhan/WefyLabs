# Isolated operational rehearsals — NOT RUN

Provider outage: set tenant no-send, expose degraded/last-success, stop ambiguous blind retries, reconcile provider key/status, bounded backoff+DLQ, customer-authorized human fallback only; resume after receipts/consent recheck. No channel switch without permission.

Queue poison/backlog: alert age/depth and tenant budget, pause affected key, retain minimal evidence, inspect redacted failure, bounded replay same idempotency key; a manual replay cannot skip current suppression/inventory policy. Verify one logical effect.

Tenant/security incident: disable affected actions/credentials/access, preserve restricted immutable evidence, identify affected tenant/time/object scope, revoke sessions as needed, owner/counsel assess notification obligations, communicate facts/unknowns; restore access only after scoped regression and review. Do not erase forensic records indiscriminately.

Database/backup restore: only disposable isolated PostgreSQL target, verify engine/version/schema/head, encrypted backup readability and restoration, reconcile row/financial/source counts and tenant access, rotate isolated credentials, measure actual data-loss window and recovery time; production restore needs separate authorization. Backup existence is not restore proof. No downgrade-safe assertion for irreversible baseline.

Cost spike: reserve per-tenant model/message budget, alert usage/rate discrepancy, halt unbounded new actions, reconcile billed request keys/FX/rate version and refunds, show partial unknown cost; require scoped admin cap change with audit. Current runtime governor alone is not proven durable multiworker enforcement.

Deployment rollback proposal: signed/reviewed build, baseline+migration/contract checks, no-send staging, synthetic tenant canary, error-budget/safety gate, reversible app rollback with schema compatibility; destructive DB migration needs tested rollback or restore plan. No deployment executed here.
