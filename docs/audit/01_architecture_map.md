# STAGE 1 — ARCHITECTURE MAP (PROGRAMMATIC FORENSIC AUDIT)

> **EXECUTIVE BOTTOM LINE:**  
> WefyLabs is not a simple lightweight CRM prototype; it is an extensive **409,526-line monorepo** consisting of **1,065 mounted FastAPI endpoints**, **410 SQLAlchemy tables**, **58 Alembic revisions**, **51 Celery background tasks**, and **58 frontend Next.js routes**.  
> The codebase exhibits an architectural evolution across three distinct generational layers (legacy prototype routers $\rightarrow$ clean/hexagonal architecture adapters $\rightarrow$ modular vertical slices). This has resulted in **5 major duplicate engine clusters** (most notably duplicate property recommenders causing runtime OpenAPI collisions and triple leads routers). However, the underlying core domain logic is overwhelmingly implemented in code, with **49/58 frontend routes actively bound to backend APIs via `@/lib/api-client`** and a clean, strictly linear Alembic migration graph.

---

## 1. THREE-TIER ARCHITECTURAL TOPOLOGY (L1 / L2 / L3)

The application architecture spans three co-existing tiers:

```mermaid
flowchart TD
    subgraph L1["Presentation & Ingestion Layer (Frontend & Webhooks)"]
        direction TB
        WEB["Next.js 14 Web App (58 Routes, 49 API-bound)"]
        PORTAL["Customer Digital Deal Room (/portal)"]
        SIM["Interactive Bot Playground (/simulator)"]
        WEBHOOKS["Universal Ingestion Webhooks (Meta Cloud, Razorpay, Sites)"]
    end

    subgraph L2["FastAPI Enterprise Core (1,065 Endpoints)"]
        direction TB
        AUTH["Auth & Identity (JWT, RBAC, Multi-Tenant Context)"]
        LEADS["Leads OS & Pipeline (Stage Transitions, Activities)"]
        COMM["Omnichannel Communication (WhatsApp Cloud, SMS, Telegram)"]
        QUAL["Lead Qualification (BANT/CHAMP Engine, Part 21.4)"]
        REC["Vectorized Property Recommendation (Part 21.3)"]
        REV["Revenue Autopilot & Intelligence (Parts 11, 35, 21.8)"]
        CAL["Calendar, Site Visits & Booking Hold OS (Part 18)"]
    end

    subgraph L3["Data, State & Async Compute Layer"]
        direction TB
        PG[("PostgreSQL 16 + pgvector (410 Tables, Head 0058)")]
        REDIS[("Redis 7.4 (Token Denylist, Outbox, Caching)")]
        CELERY["Celery Distributed Workers (51 Tasks, 29 Beat Crons)"]
    end

    WEB --> AUTH
    WEB --> LEADS
    WEB --> COMM
    WEB --> REC
    WEB --> REV
    PORTAL --> CAL
    WEBHOOKS --> COMM
    WEBHOOKS --> LEADS

    AUTH --> PG
    LEADS --> PG
    REC --> PG
    REV --> PG
    COMM --> REDIS
    AUTH --> REDIS
    CELERY --> PG
    CELERY --> REDIS
```

---

## 2. API ROUTE INVENTORY & ACCESS SECURITY ANALYSIS

Programmatic extraction of all routes registered on FastAPI `app` (including recursive sub-routers from `fastapi.routing._IncludedRouter`) was performed via `scripts/audit/stage1_architecture.py`.

- **Complete Route Inventory File:** [`docs/audit/route_inventory.csv`](file:///C:/Users/aamir/OneDrive/Desktop/crm%20real%20state/docs/audit/route_inventory.csv)

### Quantitative Route Breakdown

| Metric | Count | Percentage |
| :--- | :--- | :--- |
| **Total Mounted API Endpoints** | **1,065** | 100.0% |
| **Explicitly Authenticated Endpoints** | **953** | 89.5% |
| **Public / Exempt Endpoints (By Design)** | **36** | 3.4% |
| **Flagged Unauthenticated (Needs Review/Internal)** | **76** | 7.1% |
| **Flagged Non-Tenant-Scoped** | **81** | 7.6% |

### Analysis of Public & Exempt Endpoints (36 Endpoints)
The 36 intentionally public endpoints fall into strictly validated categories:
1. **Health & Observability:** `/health`, `/health/live`, `/health/ready`, `/metrics`, `/` (root welcome message).
2. **API Documentation:** `/api/v1/openapi.json`, `/api/v1/docs`, `/api/v1/redoc`, `/docs/oauth2-redirect`.
3. **Authentication & Password Recovery:** `/api/v1/auth/login`, `/register`, `/refresh`, `/google`, `/google/callback`, `/forgot-password`, `/reset-password`, `/invite/accept`.
4. **Public Lead Capture & Webhooks:** `/api/v1/lead-acquisition/public/capture`, `/form`, `/api/v1/webhooks` (verified via provider HMAC signatures).

### Analysis of Flagged Unauthenticated Endpoints (76 Endpoints)
Detailed forensic inspection reveals these are primarily:
- **Billing Catalogs:** `/api/v1/billing/plans` and `/api/v1/billing/portal/catalog` (public SaaS pricing tiers).
- **Inbound Webhooks:** `/api/v1/billing/webhook` (Razorpay signature-verified) and `/api/v1/communication/v2/webhooks/{channel}` (Meta WhatsApp signature-verified).
- **Stateless Utility Converters:** `/api/v1/global/addresses/format`, `/api/v1/global/area-units/convert`, `/api/v1/global/convert` (currency/unit math utilities).
- **Internal / Diagnostic Controllers:** Development diagnostic helpers that should be restricted behind `require_super_admin` or disabled in production mode.

---

## 3. DEAD CODE & UNMOUNTED ROUTERS

- **Total Router / Controller Files Discovered on Disk:** 66
- **Actively Mounted in `app/main.py` or Package Init:** 62
- **Unmounted Router Files:** 0 (All 62 discovered router modules are actively wired into FastAPI's routing tree).

> [!NOTE]  
> While zero router files are completely orphaned, the application suffers from the opposite problem: **architectural hoarding**. Legacy prototype routers, clean architecture adapters, and domain-driven vertical slices are mounted simultaneously.

---

## 4. DUPLICATE LOGIC ANALYSIS & CANONICAL RECOMMENDATIONS

Forensic analysis identified 5 major duplicate clusters where competing implementations coexist:

| Domain Cluster | Competing Implementations | LOC & Files | Canonical Module | Architectural Rationale |
| :--- | :--- | :--- | :--- | :--- |
| **1. Property Recommendation** | • `app/modules/recommendation` (Vol 2 Part 7)<br>• `app/modules/property_recommendation` (Part 21.3) | • 13 files, 1,612 LOC<br>• 16 files, 4,598 LOC | `app/modules/property_recommendation` | Part 21.3 is the comprehensive, vectorized property matching engine with deep buyer preference vectorization, budget thresholds, and location radii. Mounting both causes **Duplicate Operation ID collisions** in FastAPI at startup (Finding `F-003`). |
| **2. Revenue Intelligence & Autopilot** | • `app/modules/revenue_autopilot` (Part 35)<br>• `app/modules/revenue_intelligence` (Part 11)<br>• `app/modules/autonomous_loop` (Part 21.8) | • 7 files, 2,490 LOC<br>• 7 files, 5,590 LOC<br>• 31 files, 12,650 LOC | Consolidated `revenue_operations` | `revenue_autopilot` provides actionable deal risk and agent tasks; `revenue_intelligence` provides revenue forecasting; `autonomous_loop` executes the event-driven dispatch loop. They must be merged into a single cohesive revenue engine rather than 4 separate mounted routers (Finding `F-004`). |
| **3. Communication & Messaging** | • `app/modules/communication` (Vol 2 Part 6)<br>• `app/routers/whatsapp.py` (Legacy)<br>• `app/routers/conversations.py` (Legacy)<br>• `app/presentation/api/v1/communication.py` | • 44 files, 8,769 LOC<br>• 1 file, 195 LOC<br>• 1 file, 43 LOC<br>• 1 file, 129 LOC | `app/modules/communication` | `communication` implements the enterprise `ChannelManager` with standardized provider abstraction (WhatsApp Cloud, SMS Gateway, Telegram, SMTP, Webchat). The legacy routers are brittle single-channel stubs. |
| **4. Lead Scoring & Qualification** | • `app/routers/scoring.py` (Legacy)<br>• `app/modules/lead_qualification` (Part 21.4)<br>• `app/modules/lead_intelligence` (Vol 2 Part 4) | • 1 file, 49 LOC<br>• 11 files, 4,547 LOC<br>• 21 files, 1,684 LOC | `app/modules/lead_qualification` | `lead_qualification` implements structured BANT/CHAMP frameworks, explicit scoring criteria, and stage automation. `scoring.py` is a 49-line static 5-rule heuristic prototype. |
| **5. Leads Management & CRUD** | • `app/modules/leads/router.py` (Canonical)<br>• `app/presentation/api/v1/leads.py` (Clean Arch)<br>• `app/modules/leads/controller/lead_controller.py` (Hexagonal) | • 1 file, 181 LOC<br>• 1 file, 65 LOC<br>• 1 file, 145 LOC | `app/modules/leads/router.py` | `app/modules/leads/router.py` is the battle-tested, database-integrated router tested by `test_leads.py`. The Clean Arch and Hexagonal adapters are incomplete proof-of-concept experiments mounted in parallel (Finding `F-005`). |

---

## 5. DATABASE SCHEMA & ALEMBIC GRAPH INTEGRITY

- **Authoritative Alembic Repository Head:** `0058_explicit_schema_defaults`
- **Current Database Revision in Test Container:** `0051_add_leads_org_deleted_created_index`
- **Total Migration Revisions in Repository:** 58 revisions
- **Migration Graph Topology:** Strictly **linear** (1 single linear chain from `0001` through `0058`, zero branch heads or fork conflicts).
- **SQLAlchemy Metadata Table Count:** **410 tables** declared in `app.models.Base.metadata.tables`.

### Migration Chain from 0050 to 0058
- `0050_broker_subscription_constraint_parity` (Broker foreign key & constraint parity)
- `0051_add_leads_org_deleted_created_index` (High-traffic leads index)
- `0052_portal_magic_links` (Customer deal room authentication links)
- `0053_enterprise_audit_log_partitions` (Audit log scale partitioning)
- `0054_pgvector_hnsw_indexes` (Vector embedding fast similarity search)
- `0055_native_knowledge_vectors` (Native vector knowledge base)
- `0056_runtime_schema_integrity` (Data integrity constraints)
- `0057_runtime_index_coverage` (Concurrent lookup indexes)
- `0058_explicit_schema_defaults` (Explicit SQL defaults and timestamp alignment)

> [!IMPORTANT]  
> The isolated test database (`leadscore_isolated_test`) is currently stamped at `0051`, meaning migrations `0052` through `0058` have not yet been run against this local instance. This explains why running `alembic heads` reports 0058 while the DB is at 0051 (Finding `F-006`).

---

## 6. CELERY BACKGROUND WORKERS & PERIODIC BEAT CRONS

The async execution subsystem is driven by Celery configured in `app/celery_app.py`:

- **Total Task Definitions Discovered in Code:** **51 tasks** across **25 worker files**.
- **Active Periodic Beat Crons:** **29 scheduled recurring jobs** configured in `beat_schedule`.
- **Registered Queues:** 51 explicit task queues configured.

### Key Recurring Workflows (Beat Schedule)
1. **Domain Events Outbox Dispatch:** Every 10.0s (`domain_events.dispatch_outbox`) — guarantees transactional outbox event delivery.
2. **Autonomous Lead Follow-Up Engine:**
   - Every 5 min: `evaluate_followups`
   - Every 10 min: `escalate_stale_lead`
   - Every 1 hour: `check_and_schedule_followups`
   - Daily at 07:00: `send_daily_briefing`
3. **Calendar & Site Visit Operations:**
   - Every 5 min: `process_due_reminders_task` & `cleanup_expired_holds_task`
   - Every 15 min: `reconcile_calendar_conflicts_task`
4. **CRM Intelligence & SLA Enforcement:**
   - Every 2 min: `monitor_sla_breaches_task`
   - Every 10 min: `evaluate_lead_health_and_decay_task`
   - Every 30 min: `evaluate_pipeline_stagnation_task`
5. **Revenue Autopilot & Learning Cycles:**
   - Every 10 min: `scan_all_tenants_revenue_opportunities_task`
   - Daily at 02:00: `run_nightly_learning_cycle`

---

## 7. FRONTEND ROUTE & COMPONENT REALITY AUDIT

Inspection of `apps/web/src/app` and `apps/web/src/components`:

- **Total Frontend Routes:** **58 routes** (`page.tsx` and route handlers).
- **Directly API-Bound Pages:** **49 routes** actively import and invoke `api.*` from `@/lib/api-client.ts`.
- **Component-Delegated Pages:** **9 routes** (such as `dashboard/autopilot/page.tsx` which renders `<RevenueAutopilotView />`, or `simulator/page.tsx` which renders `<WhatsAppSimulator />`).
- **Static Mock Fixture Rate:** **0 routes** rely purely on static mock datasets without API integration paths.
- **Magic Metric Findings:** Unlabeled percentages and hardcoded fallback numbers (e.g., "100%", "$1,200", "98%") were detected in 8 presentation templates as design placeholders before data loads.

---

## 8. STAGE 1 VERIFICATION CHECKLIST

- [x] Complete route inventory extracted to [`docs/audit/route_inventory.csv`](file:///C:/Users/aamir/OneDrive/Desktop/crm%20real%20state/docs/audit/route_inventory.csv) (1,065 routes).
- [x] Auth dependencies and tenant isolation scopes categorized across all endpoints.
- [x] Dead code scanned across all 66 router/controller files.
- [x] 5 major duplicate engine clusters analyzed with file counts, LOC, and canonical recommendations.
- [x] Alembic migration graph inspected (linear history, Head 0058, DB revision 0051, 410 ORM tables).
- [x] Celery worker tasks (51 tasks) and recurring beat crons (29 schedules) cataloged.
- [x] Frontend routes (58 pages) audited for API binding, mock usage, and magic numbers.
- [x] Findings `F-003`, `F-004`, `F-005`, and `F-006` appended to [`docs/audit/findings.jsonl`](file:///C:/Users/aamir/OneDrive/Desktop/crm%20real%20state/docs/audit/findings.jsonl).

