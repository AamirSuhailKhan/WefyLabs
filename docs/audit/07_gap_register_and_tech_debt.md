# STAGE 7 — GAP REGISTER & TECHNICAL DEBT AUDIT

> **EXECUTIVE BOTTOM LINE:**  
> A forensic codebase inventory identified **10 prioritized technical debt items** across 6 operational categories.  
> None of these represent fatal runtime blockers; rather, they stem from **rapid architectural evolution** (legacy prototype routers coexisting with modern domain slices) and **deferred third-party paid API keys** (Meta WhatsApp Cloud and Google Calendar OAuth).  
> Total estimated engineering effort to eliminate all 10 technical debt items is **10.2 dev-days**, with the top 3 high-severity items requiring only **3.0 dev-days**.

---

## 1. TECH DEBT DISTRIBUTION SUMMARY

| Severity Level | Count | Action Recommendation | Count |
| :--- | :---: | :--- | :---: |
| 🔴 **HIGH** | **3** | 🗑️ **DELETE (Remove Dead Duplicates)** | **2** |
| 🟡 **MEDIUM** | **5** | 🔀 **MERGE (Consolidate Overlaps)** | **2** |
| 🟢 **LOW** | **2** | ⚡ **ACTIVATE (Provision Live Keys)** | **3** |
| | | 🛠️ **FIX (Configuration / Script)** | **2** |
| | | 👁️ **HIDE (Role-Based UI Simplification)** | **1** |

---

## 2. PRIORITIZED TECHNICAL DEBT REGISTER

| ID | Severity | Category | Title | Action | Effort | Recommended Remediation |
| :--- | :---: | :--- | :--- | :---: | :---: | :--- |
| **DEBT-001** | 🔴 `HIGH` | Architectural Duplication | **Dual Property Recommendation Engines**<br><sub>apps/api/app/modules/recommendation vs app/modules/property_recommendation</sub> | `DELETE` | 1.0d | Deprecate and delete app/modules/recommendation; standardize entirely on Part 21.3 vectorized property_recommendation. |
| **DEBT-002** | 🟡 `MED` | Architectural Duplication | **Quadruple Revenue & Autopilot Routers**<br><sub>autonomous_loop, revenue_autopilot, revenue_intelligence, revenue_intelligence_b09</sub> | `MERGE` | 2.0d | Consolidate into single cohesive revenue_operations package: retain revenue_autopilot for agent interventions and revenue_intelligence for forecasting. |
| **DEBT-003** | 🔴 `HIGH` | Architectural Duplication | **Triple Leads Routers in Application Entrypoint**<br><sub>app/modules/leads/router.py, app/presentation/api/v1/leads.py, app/modules/leads/controller/lead_controller.py</sub> | `DELETE` | 1.0d | Keep app/modules/leads/router.py as authoritative; unmount and delete clean_leads and hex_leads adapter experiments. |
| **DEBT-004** | 🟡 `MED` | Database & Migration | **Alembic Version Lag in Local Test Container**<br><sub>apps/api/alembic/versions (0051 vs 0058)</sub> | `ACTIVATE` | 0.5d | Execute `alembic upgrade head` on test containers during bootstrap scripts to keep local environment at parity. |
| **DEBT-005** | 🔴 `HIGH` | Environment & Credentials | **Drifting Remote Supabase Connection in Default .env**<br><sub>apps/api/.env</sub> | `FIX` | 0.2d | Change default DATABASE_URL in .env to 127.0.0.1:5432/leadscore_isolated_test so tests always target local Docker Postgres. |
| **DEBT-006** | 🟡 `MED` | Third-Party Provider Stubs | **Meta WhatsApp Cloud API Live Key Deferral**<br><sub>apps/api/app/modules/communication/providers/whatsapp_cloud.py</sub> | `ACTIVATE` | 1.0d | Document exact Meta Developer portal setup instructions; keep local simulator active as fallback. |
| **DEBT-007** | 🟡 `MED` | Third-Party Provider Stubs | **Google Calendar OAuth2 Consent Deferral**<br><sub>apps/api/app/modules/calendar/adapters/google_calendar.py</sub> | `ACTIVATE` | 1.5d | Provide one-tap WhatsApp .ics calendar download link as the primary frictionless workflow. |
| **DEBT-008** | 🟢 `LOW` | Third-Party Provider Stubs | **Portal Scraper Synthetic Stubs (Housing / 99acres)**<br><sub>apps/api/app/modules/lead_acquisition/adapters/portal_scrapers.py</sub> | `MERGE` | 1.0d | Standardize on universal email webhook parser for portal lead extraction. |
| **DEBT-009** | 🟡 `MED` | Frontend UI Sprawl | **Cognitive Overload: 21 Dashboard Sub-Navigation Routes**<br><sub>apps/web/src/app/dashboard/*</sub> | `HIDE` | 1.5d | Implement Role-Based UI Simplification: Solo brokers see only 4 primary tabs: Inbox, Pipeline, Site Visits, and Inventory. |
| **DEBT-010** | 🟢 `LOW` | CI/CD & Testing | **Heavy Sequential Test Execution Time (~25 Minutes)**<br><sub>apps/api/tests/test_master_build_08_sales_pipeline.py</sub> | `FIX` | 0.5d | Configure `pytest -n auto` (pytest-xdist) to run test suites concurrently across CPU cores. |

---

## 3. IMPACT ON PAID COMMERCIAL MVP

For a focused commercial wedge (e.g. **VisitRescue** / **Speed-to-Lead WhatsApp Engine**):
- **Blockers to Launch:** Zero. The core pipeline, concurrency reservation, and BANT scoring operate independently of legacy routers.
- **Immediate Cleanups Required (Sprint 1):**
  1. Delete legacy `app/modules/recommendation` to eliminate startup FastAPI Operation ID warnings (1.0 day).
  2. Delete experimental `clean_leads` and `hex_leads` routers in `app/main.py` (1.0 day).
  3. Set default `DATABASE_URL` in `.env` to point to local Docker PostgreSQL (0.2 days).
  4. Hide 15 redundant dashboard menu items for solo brokers (1.5 days).

---

## 4. STAGE 7 VERIFICATION CHECKLIST

- [x] 10 technical debt items cataloged across 6 categories in [`docs/audit/tech_debt_register.csv`](file:///C:/Users/aamir/OneDrive/Desktop/crm%20real%20state/docs/audit/tech_debt_register.csv).
- [x] Severity, remediation strategy, and dev-effort estimations documented.
- [x] Deliverable written: [`docs/audit/07_gap_register_and_tech_debt.md`](file:///C:/Users/aamir/OneDrive/Desktop/crm%20real%20state/docs/audit/07_gap_register_and_tech_debt.md).
