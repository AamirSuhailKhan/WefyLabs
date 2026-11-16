# Synthetic full-stack rehearsal

Local workflow implementation,9November2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. The frozen production browser rehearsal passes25checks in179.99seconds. It is an executed synthetic workflow, not a live-provider/customer outcome. The later optional worker-poll scope filter still needs a fresh complete rehearsal.

## Start and verify

From the repository root in PowerShell, with the existing Python/Node dependencies and Docker Desktop running:

```powershell
python scripts/launch/local_services.py
python scripts/launch/database_check.py
python scripts/launch/local_demo.py --mode launch --production
node scripts/launch/browser_recovery.mjs
python scripts/launch/local_demo.py --mode stop
```

The services script uses cached local PostgreSQL16+pgvector and Redis7 images, binds them only to127.0.0.1, and validates workspace labels and bindings before reuse. New services retain labelled named volumes. It never pulls an image, uses a hosted database, or imports customer data. The database check upgrades to the current Alembic head; do not request evidence-table downgrade roundtrips on populated data.

The demo launcher freezes tracked/staged API sources and current frontend source into a disposable directory, excluding environment/private files. Concurrent frontend source additions are included read-only. Installed Node dependencies are reused through a verified junction. Production mode builds that frozen frontend before starting loopback Uvicorn, a real Celery worker, an isolated Redis queue pump and Next production server. Python children use a clean environment and deny external sockets. Browser requests outside localhost are blocked.

The launcher creates fresh synthetic owner, agent and foreign-owner organizations/memberships, a demo property and an explicit test policy. Short-lived locally signed JWTs are generated for those persisted identities. The real API authenticates them; only database dependency overrides used by separate regression tests are absent from this running demo. These are synthetic issuer fixtures, not a Supabase login or production identity-provider test.

Ports and process ownership are printed. JWTs and service credentials are saved only in ignored `docs/launch/demo.runtime.local.json` and `runtime.local.json`. Never print or commit those files. The browser harness reads the private fixture state itself; no real password or account is required. Stop mode checks process creation times and source paths before terminating only its own processes and removing its disposable source. It retains the synthetic database records and evidence.

## Four-screen scenario

1. **Recovery queue** (`/dashboard/recovery`): empty state, complete CSV preview and operator source-permission attestation. A one-row synthetic CSV creates a reconciled batch/audit receipt. Import does not grant outreach consent. The harness then calls a separate, explicitly labelled synthetic consent-fixture operation.
2. **Lead/action review** (`/dashboard/recovery/leads/{id}`): current facts/consent, exact draft, persisted human approval, reviewed queue operation, real worker receipt, then an explicitly labelled buyer-reply fixture. The LocalSimulationProvider returns SIM-prefixed ACCEPTED only. It makes no network request and proves no external send/delivery/read. Canonical inventory matching is used.
3. **Visits/evidence** (`/dashboard/recovery/visits`): canonical booking with SIMULATED calendar state, private purpose-bound one-use guest confirmation link, attendance self-report after the actual appointment start, then contradictory agent evidence yielding DISPUTED. The clock is not mocked and buyer responses do not establish independent physical attendance.
4. **Results/trust** (`/dashboard/recovery/results`): actual cohort denominators, simulation separated from real counts, independent attendance/provider cost/ROI unknown, and audited aggregate CSV without contact PII. A foreign JWT must receive404 and an agent export attempt403. Mobile375px and offline/reconnection probes complete the harness.

Canonical API adapters are `POST /recovery/imports`, bounded `GET /recovery/queue`, `/leads/{id}`, `/visits`, `/results`, `/results.csv`; existing lead sales-action evaluate/approve/queue endpoints; canonical recommendation generation; calendar booking/response-link/evidence endpoints; and the narrow unauthenticated `POST /visit-response/preview` and `/visit-response` endpoints. All paths have the `/api/v1` prefix. Guest capability tokens are hash-only, expiring and resource/issuer bound; the frontend keeps them in the fragment and POST body.

## Evidence and limits

The harness writes [recovery-browser.json](evidence/recovery-browser.json), an aggregate CSV and screenshots under `evidence/recovery-browser/`. The JSON's success flag, completed checks and source hash govern the claim; a screenshot alone does not prove a passed workflow. Prior failures are retained under separate filenames before replacement.

The current local frontend has passed typecheck,130specs,lint with existing warnings and production build. Backend focused evidence covers permissioned import, exact review, tenant access, visit responses, retry boundaries and quota consumption. The broad backend baseline remains RED. Full WCAG, load, all-path entitlement enforcement, import reversal, independent attendance and live calendar/message receipts remain open. No production, provider, customer, paid or deployment action is authorized by these commands.

If recorded disposable containers have vanished, `python scripts/launch/local_services.py --recover-missing-from-backup` refuses replacement while any recorded container exists, verifies the retained dump SHA against `restore-drill.json`, restores into new owned persistent services, and compares every table to that backup. Recovery intentionally restores the backup snapshot, not later unbacked synthetic writes; Redis begins empty and no provider handoff is replayed. See [MIGRATION_AND_ROLLBACK.md](MIGRATION_AND_ROLLBACK.md).


16November2026 rehearsal:26/26checks pass in132.92seconds after export enforcement; current screenshots and JSON are at the links above, with earlier artifacts preserved using before-export-budget suffix. The seed includes a finite synthetic exports allowance of3artifacts for24hours; three deliberate downloads consume it and the next request renders the actual429 response. This test grant is not a paid plan. Current frontend typecheck/130specs/lint/build pass; six axe states have0violations/incomplete findings. No live transport or independent attendance. All owned demo processes were stopped after verification.
