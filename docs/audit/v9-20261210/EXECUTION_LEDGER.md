# V9 execution ledger

Client date: 10 December 2026, Asia/Calcutta.

Phase 0 checkpoint saved before source changes. Existing changes are pre-existing and must be preserved. Worktree archive plus binary tracked/staged patches and full SHA-256 manifest retained under ignored backups/v9-20261210. No reset, checkout, commit, push or deployment.

Phase 1 is active. HOSTED_NEON_ACCESS_BLOCKED: no currently authenticated disposable hosted target/configuration/usage authorization. Requested paths only; never credentials in chat. General audit held under section 8 of the user request. Independent local migration preparation and regression verification continue.

Docker engine was stopped on initial check; local Docker startup is authorized. Existing labelled synthetic services must pass ownership validation before reuse.

User direction: Continue Neon preparation; hosted access pending. General audit stays deferred.

V9-NEON-001 (P1 SECURITY_DEFECT/CONFIGURATION_DEFECT): absolute Neon DNS names ending in a dot escape suffix detection, allowing sslmode=disable, allowing pooled migration selection, and passing persistent session settings to a transaction pooler. Four offline configuration tests failed before the change. Canonicalize Neon hostnames centrally in normalize_database_url; four new tests plus existing local-PG database/lock/safety selection pass (60 tests, no skips). Evidence labels v9-neon-host-before-20261210 and v9-neon-host-after-20261210 under docs/neon/evidence.

Initial baseline: 57 passed, 6 skipped (two require owned PG; four require a distinct dedicated bootstrap store). Separate pre-fix local-PG selection: 56 passed, no skips. These selections overlap and must not be added into unique totals.

Initial fresh local rehearsal: 55 migrations to 0062_unknown_cost_evidence, 414 tables, restore all counts/hashes/constraints/extensions matched, vector 0.8.7. Current raw comparison 1026 = 483 structural + 543 default entries; seven pre-existing mapped legacy fields account for 1033 to 1026. Post-fix rehearsal is running. Historical 26 preserved columns have not been dropped; 7 now mapped, 19 still database-only. No reconciliation DDL.

Post-fix rehearsal v9-local-final-20261210 PASS: 55 migrations, 414 tables, vector 0.8.7, all table hashes/counts and constraints/extensions match a separate restore; backup retained with SHA-256 eaa0f36048507b589aa7a42e1d31cfdbc61319749d7d3d6126ed3d38fb56e067. Pool exhaustion, cancelled statement rollback, stale connection recovery, Unicode/JSON/null/timezone/tenant roundtrip, FK/unique rejection and interrupted-write rollback pass; zero checked-out connections. Local sequential 100-sample checkout/SELECT/return median 4.758ms, p95 6.524ms, no errors; not a hosted or capacity measurement.

Read-only current catalog v9-neon-schema-20261210: 413 models, 414 tables, no missing mapped tables/columns; 483 structural candidates + 543 DB-only defaults. 23 separate textual-default differences remain semantically unverified. No columns/defaults removed or default expressions evaluated.

Full backend compatibility regression started with python -m pytest -v, two isolated workers, empty env, loopback-only socket/DNS guard, one-hour owned-process deadline. This is regression coverage for shared configuration; general feature auditing remains deferred. Current-source production Dockerfile build started locally, no registry push/deploy.

Restricted local role probe v9-neon-role-20261210 PASS against the new 1148-file production-image build and fresh marked clone. ORM read/insert/update/delete rolled back; negative DDL/temp/revision/escalation/credential catalog checks pass; original org count and Alembic head preserved. Temporary role/private environment/container removed and current source unchanged. This is not hosted grants, per-table policy or tenant-RLS certification.

Current-source API runtime smoke PASS: all 9 actual HTTP checks, database/cache readiness, default entrypoint, nonroot/read-only/internal network constraints, 1148 source hashes verified, owned runtime cleanup complete and original services preserved. Startup-to-ready 24.839s is one local observation, not a performance improvement claim. An earlier stdin smoke invocation stopped before any allocation because its source-kind enum expectation was wrong; failure retained in api-runtime-invocation-before-20261210.json and corrected in reproducible scripts/audit/v9_neon_runtime.py.

Optional Neon Compose configuration validated with --no-env-resolution --quiet; no private environment values printed. Full backend regression remains running. Selected consent/booking/worker/profile gates launched separately; counts overlap broader suites.

Safety gate selection v9-neon-preview-gates-20261210 PASS: 41 actual test functions + 57 subtests, no skips. JUnit suite attributes report 98, while 41 testcase elements prove the parent-function denominator; no inflated test total claimed. Checkpoint preservation verifies all 6135 original files remain present and only validated_settings.py differs (expected six lines). Tracked credential-shape scan: 5860 files, zero findings/unreadable; new V9 source/evidence scan in progress clean. Targeted compile checks pass.

Actual owned service versions: PostgreSQL 16.15 and Redis 7.4.10. Rebuilt image dependencies PASS: Python 3.11.18, 99 runtime pins match, pip check exit 0, network none, no credentials/app import/source mounts, owned container removed. Evidence runtime-versions.json and image-dependencies-20261210.json.

Additional restored-clone application ORM verification: 11 forced READ ONLY checks pass (restored-orm-final-20261210.json): target/head, tenant/broker joins, exact Unicode scalar/array/JSON, NULL/timezone timestamp/status. Initial probe failed three Unicode assertions because default PowerShell OutputEncoding was us-ascii, replacing expected code literals with question marks before Python. Diagnosed with code-point reproduction, retained failed JSON and diagnosis; reran with explicit UTF8Encoding(false), all checks true. No source or database mutation.

Full backend compatibility run completed FAIL: 3981 passed, 1 failed, 53 skipped, 30 warnings; 4035 collected/physical testcase elements; pytest 2829.54s, total runner 2837.55s; source unchanged, owned process cleanup verified. Failure at test_phase9_3_financial_integrity.py:858 expects 400 for a finance membership rejected as unsupported by existing tenant allowlist (403 INVALID_ORGANIZATION_ROLE). Isolated current code reproduces; preserved original normalizer loaded only in child memory also reproduces after an explicit old-behavior assertion. No file/authorization policy changed. V9-TEST-001 remains OPEN and deferred by Neon-first scope. SQLite worker callback/closed event-loop warning V9-OBS-001 needs later isolation; all 30 warnings retained. All 53 skips listed individually; 2 exact skipped cases passed independently with owned PG. No full-suite PASS claim.

Closure complete (closure.json): all 13 integrity/cleanup checks pass; 73 task source/evidence files scanned with zero credential/JWT-shape findings/unreadable; 16 document links resolve; 1148 production source hashes still match tested image; all 6135 original files retained with only the expected six-line normalizer change; branch/HEAD and empty staging preserved. Only original owned PG/Redis remain running. Full suite remains explicitly FAIL (3981/1/53 plus 30 warnings); no production/commercial/hosted gate promoted. User said continue during close-out; completed outstanding checks without interpreting that as separate local-only full-audit authorization.

Next required external action: authorized administrator provides secure disposable-Neon configuration and identity/usage authorization paths. Continue from this ledger after authenticating source; do not restart completed local checks without a source change or specific concern. No V9 task command remains running. General audit remains blocked under section 8 and the user selected preparation-only scope.

Final post-report closure scan includes closure.json itself: 74 files, zero credential/JWT-shape findings, 17 valid links including the final closure link. Earlier 73/16 figures apply to the preceding scan. Source/cleanup/test verdicts unchanged.
