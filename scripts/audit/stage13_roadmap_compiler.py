"""
Stage 13 Execution Roadmap & GitHub Issues Compiler
Generates:
1. docs/audit/13_roadmap_and_issues.md
2. docs/audit/github_issues.md
"""
import os

ROADMAP_MD = """# STAGE 13 — EXECUTION ROADMAP & ACTIONABLE SPRINT PLAN

> **EXECUTIVE STRATEGY FOR FOUNDER AAMIR:**  
> The WefyLabs codebase already contains an enterprise-grade backend with 1,065 endpoints, PostgreSQL row-level locking, and 120 verified automated tests.  
> The path to commercial revenue is **NOT** writing more features or enterprise modules.  
> It is **simplification, wedge activation, and ruthless focus** on the **VisitRescue** wedge for boutique real estate agencies (3-15 agents).

---

## 1. 30-DAY, 60-DAY, AND 90-DAY EXECUTION MILESTONES

### Month 1 (Days 1–30): The "Wedge Hardening & First 5 Paid Pilots" Phase
- **Week 1: Codebase Hygiene & Cleanup**
  - Fix `.env` default `DATABASE_URL` to prevent remote Supabase schema drift trap (Issue #1).
  - Delete legacy recommendation engine module (`app/modules/recommendation`) and redundant leads routers (Issue #2 & #3).
  - Hide 15 non-core enterprise dashboard tabs for the Boutique tier in Next.js sidebar (Issue #4).
- **Week 2: Meta WhatsApp Cloud Live Verification**
  - Complete Meta Tech Provider / Embedded Signup app configuration with production webhook token (Issue #5).
  - Verify live incoming Meta lead webhook -> automated interactive WhatsApp questionnaire flow.
- **Week 3: Five Beta Pilots (Founder-Led Onboarding in Delhi-NCR / Gurgaon)**
  - Reach out to 25 local boutique agencies spending >Rs 50,000/mo on Meta Real Estate Ads.
  - Offer a **14-Day Free Visit-Lift Guarantee**: "We set up VisitRescue on your existing Meta lead forms. If your site visit attendance does not increase by at least 25% in 14 days, you pay zero. If it does, subscription is Rs 9,999/mo."
  - Target: Onboard 5 pilot agencies.
- **Week 4: Metric Measurement & Razorpay Activation**
  - Run the 14-day holdout protocol: measure Attendance Rate in Treated vs Control leads.
  - Collect first 3 paid subscription payments (Rs 29,997 ARR run-rate).

---

### Month 2 (Days 31–60): The "Organic Growth & Refinement" Phase
- **Target:** Scale from 5 to 25 paying boutique agencies (Rs 2,50,000 MRR / ~$3,000 MRR).
- **Product Enhancements:**
  - Launch one-click WhatsApp Site Visit Reminder with Google Maps pin & calendar invite attachments.
  - Implement automated no-show rescheduling flow ("Missed your visit? Rebook for tomorrow at 11 AM or 3 PM with 1 tap").
  - Automated weekly ROI report PDF delivered to Agency Owner's personal WhatsApp every Monday at 9:00 AM.
- **Acquisition Engine:**
  - Case study video + LinkedIn/Instagram ads targeting real estate channel partners: *"How X Realty boosted Gurgaon 3BHK site visits from 18% to 41% without hiring more telecallers."*
  - Build agency referral incentive: 20% recurring affiliate commission for agency owners referring other brokerages.

---

### Month 3 (Days 61–90): The "Expansion & 100-Agency Scale" Phase
- **Target:** Scale from 25 to 100 paying agencies (**Rs 10,00,000 MRR / $12,000 MRR milestone reached**).
- **Product Hardening:**
  - Enable 99-Acres and MagicBricks email/webhook scrapers directly into ingestion queue.
  - Team performance leaderboard (Agent speed-to-lead response times, verified site visit completions).
  - Self-serve onboarding flow with automated WhatsApp Business verification checklist.
- **Team Hiring (Funded by Cash Flow):**
  - Hire 1 Customer Success Engineer (handling WhatsApp onboarding & agency support).
  - Hire 1 Outbound SDR focused on real estate expo networking and brokerage outreach.

---

## 2. GANTT / TIMELINE VISUALIZATION

```mermaid
gantt
    title WefyLabs 90-Day Execution Blueprint
    dateFormat  YYYY-MM-DD
    section Month 1: Wedge & 5 Pilots
    Codebase Cleanup & Hygiene        :a1, 2026-11-06, 7d
    Meta WhatsApp Cloud Activation    :a2, 2026-11-13, 7d
    Founder-Led 5 Agency Pilots       :a3, 2026-11-20, 10d
    First 3 Paid Conversions          :a4, 2026-11-30, 6d
    section Month 2: 25 Agencies (Rs 2.5L MRR)
    No-Show Rescheduling Engine       :b1, 2026-12-06, 14d
    Monday ROI PDF Autopilot          :b2, 2026-12-15, 10d
    Acquisition & Channel Growth      :b3, 2026-12-20, 16d
    section Month 3: 100 Agencies (Rs 10L MRR)
    Portal Scrapers (99acres/MB)      :c1, 2027-01-05, 14d
    Team Leaderboard & Self-Serve     :c2, 2027-01-15, 14d
    100 Agency Commercial Scale       :c3, 2027-01-20, 16d
```

---

## 3. SUMMARY OF SPRINT 1 GITHUB ISSUES

| Issue ID | Priority | Module | Title | Effort |
| :--- | :---: | :--- | :--- | :---: |
| **#1** | `P0-Blocker` | Backend Config | Update `.env` default `DATABASE_URL` to point to reliable local/dedicated DB | 0.2 Days |
| **#2** | `P0-Critical` | Backend Modules | Delete deprecated `app/modules/recommendation` directory and clean startup warnings | 0.5 Days |
| **#3** | `P0-Critical` | Backend API | Consolidate duplicate lead routers in `app/main.py` | 0.5 Days |
| **#4** | `P1-High` | Frontend Web | Implement "Boutique Mode" role-toggle hiding enterprise dashboard clutter | 1.0 Days |
| **#5** | `P1-High` | Omnichannel | Live Meta Cloud API credential wiring & webhook callback verification | 1.5 Days |
"""

GITHUB_ISSUES_MD = """# SPRINT 1 GITHUB ISSUES (READY FOR EXECUTION)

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
  - Test message delivered to mobile phone within 3 seconds.
"""

def main():
    print("=== COMPILING STAGE 13 ROADMAP & GITHUB ISSUES ===")
    os.makedirs("docs/audit", exist_ok=True)
    
    with open("docs/audit/13_roadmap_and_issues.md", "w", encoding="utf-8") as f:
        f.write(ROADMAP_MD.strip() + "\\n")
    print("Written roadmap to docs/audit/13_roadmap_and_issues.md")
    
    with open("docs/audit/github_issues.md", "w", encoding="utf-8") as f:
        f.write(GITHUB_ISSUES_MD.strip() + "\\n")
    print("Written GitHub issue specs to docs/audit/github_issues.md")

if __name__ == "__main__":
    main()

