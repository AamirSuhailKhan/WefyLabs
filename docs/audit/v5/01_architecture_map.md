# Stage 1 — Architecture map

## Bottom line

- **Decision: three live architectural generations ko narrow canonical workflow mein consolidate karna chahiye; rewrite justified nahi hai.**
- `CODE_IMPLEMENTED`: effective mounted inventory has **1,069 method/path registrations**, including documentation HEAD/GET handlers and hidden compatibility aliases. Unique business endpoints ka count nahi hai.
- Distribution: 35 legacy/entrypoint, 170 infrastructure/presentation, 864 modular registrations.
- **Eight duplicate method/path pairs** detected; recommendation APIs mein old aur newer engines overlap karte hain. Correct handler selection Stage 4 local regression se prove karna hai.
- 410 ORM tables, 68 registered Celery tasks including builtins, 51 queues, 29 beat entries observed after importing configured task modules. Task delivery untested hai.
- Alembic **one head** `0058_explicit_schema_defaults`, **two bases**, 51 revisions. “0058” total revision count nahi hai.
- Docker unavailable: fresh PostgreSQL bootstrap, model/migration parity aur downgrade rehearsal `UNKNOWN` hain.
- 247 modules lack a static import path from chosen roots; yeh removal recommendation nahi hai. Dynamic discovery/manual commands may still use them.

## Reproduction and evidence

`python scripts/audit/v5_stage1.py` creates `route_inventory.csv`, `celery_tasks.csv`, `migration_graph.csv`, `import_reachability.csv`, `ui_screen_inventory.csv`, `architecture_runtime.json`, `architecture_static.json` and sanitized `architecture_probe.log`. App uses synthetic test settings and a blocked external network. No DB migrations, real queue actions or provider calls executed.

Installed FastAPI is **0.139.2**. Its `_IncludedRouter.effective_route_contexts()` resolves lazy router prefixes and inherited dependency graphs. A first plain `app.routes` implementation saw only ten direct method/path registrations; this tooling defect was corrected before final inventory. Audit APIs using private framework introspection need compatibility tests when framework versions change. No claim that ten is the application surface remains.

`route_inventory.csv` records method, effective path, source endpoint/function/line, all nested dependency names, architecture generation and candidates for missing auth/tenant dependencies. **134 registrations lack an auth-named dependency and 138 lack a tenant-named dependency. These are review candidates, not demonstrated vulnerabilities**: public health/auth/webhook handlers and inline token verification require individual review.

## Actual architectural generations

```mermaid
flowchart TD
    A[FastAPI main.py] --> L1[Legacy routers: billing, WhatsApp, scoring]
    A --> L2[Presentation and infrastructure APIs]
    A --> L3[Modular domain routers]
    L1 --> DB[Shared SQLAlchemy metadata: 410 tables]
    L2 --> DB
    L3 --> DB
    C[Celery app: configured includes] --> T[68 tasks including builtins]
    T --> DB
    W[Next app: 58 page/API entrypoints] --> A
```

Evidence: `main.py:35-44` legacy/presentation imports; recommendation mounting `:365-366`; newer property recommendations `:408-409`; revenue intelligence `:440-441` and Build 09 `:472-473`. Mounted registration proves code wiring, not business correctness.

## Duplicates and proposed canonical ownership — `INFERRED`, conditional

| Job | Paths inspected | Proposed ownership | Reason and release condition |
|---|---|---|---|
| Buyer/property matching | `modules/recommendation/service.py`; `modules/property_recommendation/service.py`; `modules/property_recommendation/matching_service.py`; `modules/matching_intelligence/service.py:23,51-53`; `services/property_matcher_service.py` | `AIPropertyMatchingEngine` behind one tenant-scoped facade | Facade already consumes matching engine. Old orchestration reintroduces rejected candidates; newer generic hard filter has unsafe FX fallback. Canonical selection requires Stage 4 hard-filter/tenant tests; do not blindly alias routers |
| Revenue truth | `modules/revenue_intelligence/service.py:24-33`; `service_b09.py:39-58` | Transaction ledger analytics in Build 09 for cash/earned metrics; funnel service only for operational funnel | Distinct source models and semantics; mount both intentionally under distinct contracts or adapt old endpoints; never merge estimates with collections |
| Messaging | Legacy `routers/whatsapp.py` import/mount in `main.py:37,356`; modular `modules/communication/router.py` | One Communication Hub execution gate | Legacy and task paths must share consent, STOP, delivery receipt and idempotency invariants before retiring adapters |
| Billing | Legacy billing mount `main.py:40,359` plus modular billing surfaces in runtime inventory | Database plan/catalog and entitlement service behind compatible endpoints | Route naming alone does not prove catalog coherence. Stage 4 verifies authoritative pricing and metering |
| Lead operations | `modules/leads/router.py`, `presentation/api/v1/leads.py`, `modules/leads/controller/lead_controller.py` imports in `main.py:36,42,47` | Tenant-scoped CRM domain service with one documented route contract | All three layers are wired. Preserve payload compatibility, test cross-tenant reads/writes before reducing aliases |
| Scoring/qualification | Legacy scoring `main.py:38`; modular lead intelligence/qualification in route inventory | Structured qualification plus explicit deterministic score semantics | Scores/confidence need definitions; a unit test does not establish a calibrated conversion probability |

## Colliding registrations

Runtime JSON contains exact handler order and CSV source locations. Duplicate pairs:

- GET `/api/v1/health/ready`, `/api/v1/health/deep`, `/api/v1/health`.
- GET `/api/v1/integrations/providers`.
- POST `/api/v1/recommendations/compare`, `/api/v1/recommendations/simulate`.
- GET `/api/v1/recommendations/properties/{property_id}/matching-leads`, `/api/v1/recommendations/configuration`.

The legacy recommendation router declares `/v1/recommendations` and is mounted with both `/api` and `/api/v1`; therefore hidden `/api/v1/v1/recommendations...` aliases also exist. Changing paths without tracing existing frontend clients risks breakage. Stage 4 tests will identify actual handler behavior; collisions are not automatically exploitability.

## Import reachability and UI

1,035 tracked Python modules parsed without syntax errors; 788 have a static import path from app, Celery and configured task roots. `import_reachability.csv` labels remaining 247 `POSSIBLY_UNREACHABLE`; references inside conditional imports are included, dynamic imports are not exhaustively resolved. Remove only after trace and coverage review.

58 frontend page/API entrypoints were found. `ui_screen_inventory.csv` records source references, API-call pattern candidates and mock markers. Source reference is **not proof of navigation reachability**, and absence of a marker does not establish authentic data. Stage 24 maps roles, states and actual user tasks. Browser behavior remains `UNKNOWN` apart from Stage 0 homepage HTTP smoke.

## Migrations and workers

Graph inspection uses Alembic's `ScriptDirectory` without executing `env.py` or migrations. Head is `0058_explicit_schema_defaults`; bases are `001_initial_schema` and `a5c9f1e78b2d`. Multiple bases are not multiple heads. `9999_production_baseline.py:102-103` points to `0014_global_infrastructure`; its downgrade explicitly raises at `:193-195`. Therefore universal reversible downgrade cannot be claimed.

`migration_graph.csv` records every discovered revision/parent and downgrade function presence; function existence is not successful rollback. Gaps in numbered filenames need historical investigation, not synthetic empty migrations. Fresh isolated PostgreSQL build and autogenerate parity require an available engine; existing live databases were not inspected.

`celery_tasks.csv` records real registered tasks, source locations, retry properties, autoretry and late-ack configuration. Runtime JSON records queues, routes and beat schedule. Tenant propagation/idempotency columns remain `UNKNOWN` until task-body/local execution checks. DLQ queue naming alone is not dead-letter proof. No beat process was started.

## Findings and exit

`V5-S1-001`: conflicting recommendation contracts are `CODE_IMPLEMENTED`, P1 candidate release risk, confidence H for duplication only; impact/routing authorization Stage 4 pending. Minimal action: establish one tested handler contract and regression covering duplicate registration order; estimated 1–2 dev-days (`ASSUMPTION`), depends on client map and hard-filter tests. Exact mount evidence `apps/api/app/main.py:365-366,408-409`; complete schema in register.

Stage 1 inspection complete with the PostgreSQL/runtime limits recorded. Continue directly to Stage 2 under the user's batch instruction.
