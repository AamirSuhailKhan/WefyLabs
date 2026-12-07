# STAGE 13 — EXECUTION ROADMAP & ACTIONABLE SPRINT PLAN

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
| **#5** | `P1-High` | Omnichannel | Live Meta Cloud API credential wiring & webhook callback verification | 1.5 Days |\n