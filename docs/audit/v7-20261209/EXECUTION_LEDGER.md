# V7 execution ledger

Started 9 December 2026 (Asia/Calcutta). Authorized scope: local source, owned
synthetic PostgreSQL/Redis, real Google Chrome, reversible verification. No
production, live providers, customer data, paid resources or external accounts.

## Source checkpoint

- Initial branch `fix/v6-launch-hardening-p0`, clean tracked/untracked status.
- Initial commit `739bd2c6a4acc15a05cb8971e852339c143b388d`.
- Work branch `audit/v7-neon-fullstack-20261209`.
- Complete history bundle `backups/v7-20261209/source-739bd2c.bundle`; `git bundle
  verify` executed successfully before source edits. Ignored backup retained.
- No founder changes discarded, no history rewritten, no commit/push/deploy.
- Read `PROJECT_RULES.md`; no tracked or discoverable `AGENTS.md` found.
- Installed host Python 3.14.6, Node 24.14.1, Docker engine 29.6.2.
- Existing synthetic PG/Redis container ownership must be verified by existing
  launch tooling before reuse. Private runtime contents never enter new evidence.

## Existing evidence

Earlier `docs/neon` and `docs/launch/evidence` preserved. Earlier full test counts
are historical executions, not current-source passes. Current source differs
from the earlier final source digest; fresh runs required.

Schema arithmetic: original catalog classification records explicitly identify
26 `LEGACY_COLUMN_PRESERVE` operations. The earlier four-category summary omitted
that category: 182 + 30 + 243 + 9 + 26 = 490. All 26 correspond to `remove_column`
records in the original differences artifact; this is artifact authentication,
not an assumption based on equal counts. No columns will be dropped.

## Active defects and work

- V7-SEC-001, P0: global idempotency response replay bypasses route authentication
  and tenant authority, and replays login tokens/cookies. Eight ASGI regressions
  reproduce the old behavior. Remove pre-auth response caching; retain operation
  idempotency in authenticated services and database constraints.
- V7-DB-001: migration invocations lack a lock around bootstrap and revision
  execution. Reproduce and implement a bounded same-session PostgreSQL lock.
- V7-GLOBAL-001: renamed residency/pipeline fields and unmapped preserved fields
  break gated regional services; investigate authenticated scope and persistence.

## External blockers

`HOSTED_NEON_ACCESS_BLOCKED`: no newly authenticated administrator authorization,
disposable target identity, synthetic-only policy and usage ceiling available.
An optional request for ignored local configuration/authorization paths is pending.
Do not search private credential files or connect based on historical settings.

L0 RED / L1 BLOCKED / L2 EXTERNAL_BLOCKED remain unchanged.

## Verification queue

1. Focused failure-before/fix-after regressions with sanitized synthetic settings.
2. Recompute source/feature/schema inventory and candidate classifications.
3. Fresh PostgreSQL migration, restricted-role and backup/restore rehearsal.
4. Current-source backend, Recovery PostgreSQL, frontend build/lint/type/tests.
5. Rebuilt API plus real Chrome local workflow and SQL postconditions.
6. Dependency/security/configuration checks; A–P report and acceptance matrix.

Rollback: inspect branch diff; revert only this audit's explicit hunks in a new
reviewed change. Never reset unrelated work. No migration history edits or
destructive schema reconciliation. Rehearsal databases and backups are separately
marked synthetic destinations and remain available for inspection.
