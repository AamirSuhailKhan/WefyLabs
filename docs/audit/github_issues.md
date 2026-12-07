# SPRINT 1 GITHUB ISSUES (READY FOR EXECUTION)

---

### ISSUE #1: [P0-Bug] Fix Default `DATABASE_URL` in `.env` to Prevent Supabase Drift Trap
- **Labels:** `backend`, `configuration`, `P0-blocker`, `database`
- **Assignee:** Aamir / Backend Lead
- **Estimated Effort:** 0.2 Days (30 minutes)
- **Problem Statement:**
  Currently, `apps/api/.env` contains a default connection string pointing to a remote Supabase pooler:
  `DATABASE_URL=postgresql+asyncpg://postgres.rchv...:password@aws-0-ap-south-1.pooler.supabase.com:6543/postgres`
  This remote database lacks recent Alembic migrations (e.g. `google_subject` on `brokers`), causing tests and local scripts to crash when the environment variable is not explicitly overridden.
- **Required Action:**
  1. Update `apps/api/.env` default `DATABASE_URL` to local container:  
     `postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test`
  2. Add an explicit health check in `apps/api/app/core/database.py` that logs a prominent warning if connected to a remote staging database without required columns.
- **Acceptance Criteria:**
  - Running `pytest tests/test_true_pg_concurrency_race.py` without passing explicit CLI env vars connects and passes 100%.

---

### ISSUE #2: [P0-Cleanup] Delete Legacy Recommender Engine (`app/modules/recommendation`)
- **Labels:** `tech-debt`, `refactoring`, `backend`, `P0-critical`
- **Assignee:** Aamir / Backend Lead
- **Estimated Effort:** 0.5 Days (2 hours)
- **Problem Statement:**
  FastAPI startup logs emit `DuplicateOperationID` warnings because `app/modules/recommendation` (legacy rule-based, 1,612 LOC) and `app/modules/property_recommendation` (vectorized AI matching, 4,598 LOC) both register identical route paths (`/recommendations/...`).
- **Required Action:**
  1. Unmount legacy router from `apps/api/app/main.py`.
  2. Safely remove directory `apps/api/app/modules/recommendation`.
  3. Ensure all frontend references point exclusively to `/api/v1/property-recommendations`.
- **Acceptance Criteria:**
  - `python -c "from app.main import app"` starts with 0 duplicate operation ID warnings.
  - All 12 recommendation tests in `tests/test_part21_3_recommendation.py` pass.

---

### ISSUE #3: [P0-Cleanup] Consolidate Multiple Lead Routers in `apps/api/app/main.py`
- **Labels:** `architecture`, `api`, `refactoring`, `P0-critical`
- **Assignee:** Aamir / Backend Lead
- **Estimated Effort:** 0.5 Days (3 hours)
- **Problem Statement:**
  `apps/api/app/main.py` includes three separate routers dealing with leads:
  - `app/api/v1/endpoints/leads.py`
  - `app/modules/leads/router.py`
  - `app/modules/ai_agent/router.py` (overlapping lead scoring endpoints)
  This causes ambiguity for frontend clients regarding which endpoint provides canonical lead state and audit history.
- **Required Action:**
  1. Unify lead CRUD operations under canonical `app/modules/leads/router.py`.
  2. Deprecate legacy endpoints in `app/api/v1/endpoints/leads.py` with 301 redirects or explicit deprecation notices.
  3. Ensure all lead operations propagate the multi-tenant `organization_id` security guard.
- **Acceptance Criteria:**
  - `GET /api/v1/leads/` routes through canonical service.
  - Route inventory count decreases from 1,065 to cleaner, deduplicated inventory.
  - Test suites `tests/test_part1_lead_ingestion.py` pass 100%.

---

### ISSUE #4: [P1-Feature] Implement "Boutique Agency Mode" Toggle in Next.js UI
- **Labels:** `frontend`, `ux`, `onboarding`, `P1-high`
- **Assignee:** Frontend Lead
- **Estimated Effort:** 1.0 Day
- **Problem Statement:**
  The Next.js sidebar contains 59 routes and 25+ navigation items (including Developer Portals, Commission Split Ledgers, ML Model Retraining, and Advanced Webhook Debuggers). This overwhelms boutique agency owners and causes adoption failure.
- **Required Action:**
  1. Add an `agency_tier` or `workspace_mode` configuration in `apps/web/src/config/navigation.ts`.
  2. When mode is `boutique` (default for Starter and Pro tiers), render ONLY 5 essential navigation tabs:
     - **Speed-to-Lead Inbox (WhatsApp / Calls)**
     - **Active Leads & Pipeline**
     - **Site Visit Calendar & Confirmations**
     - **Inventory / Project Catalog**
     - **Settings & WhatsApp Connection**
  3. Relocate enterprise modules (e.g. Developer Bulk Unit Allocations, Custom Webhooks, ML Retraining) under an expandable "Advanced Tools" sub-menu.
- **Acceptance Criteria:**
  - Default login for boutique agency shows exactly 5 intuitive sidebar tabs.
  - User can complete full lead-to-visit workflow in under 3 clicks.

---

### ISSUE #5: [P1-Integration] Wire Live Meta WhatsApp Cloud API Credentials & Webhook Signature
- **Labels:** `integrations`, `whatsapp`, `meta`, `P1-high`
- **Assignee:** Backend / Integration Lead
- **Estimated Effort:** 1.5 Days
- **Problem Statement:**
  WhatsApp messaging currently operates via mock/flagged-off mode in local test suites. For live agency pilots, WefyLabs must receive incoming Meta Lead Ads webhooks and send real-time template messages over WhatsApp Cloud API.
- **Required Action:**
  1. Create Meta Developer App with WhatsApp Cloud API enabled.
  2. Configure environment variables in production staging:
     - `WHATSAPP_CLOUD_API_TOKEN`
     - `WHATSAPP_PHONE_NUMBER_ID`
     - `WHATSAPP_WEBHOOK_VERIFY_TOKEN`
     - `META_APP_SECRET`
  3. Wire HMAC-SHA256 signature verification in `app/modules/omnichannel/whatsapp.py` using existing verified test logic in `tests/test_omnichannel_webhook_signatures.py`.
- **Acceptance Criteria:**
  - Live WhatsApp webhook test ping from Meta Graph API returns HTTP 200 with signature verified.
  - Test message delivered to mobile phone within 3 seconds.\n