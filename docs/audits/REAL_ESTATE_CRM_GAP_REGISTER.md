# WEFYLABS REAL ESTATE REVENUE OS — GAP REGISTER & DEFECT LEDGER (SECOND-STAGE FORENSIC AUDIT)
**Classification:** Quality Assurance & Defect Remediation Ledger  
**Date:** October 30, 2026  
**Auditor:** Antigravity Autonomous Systems Engineering Team  
**Scope:** Forensic Traceability of all P0, P1, P2, and P3 Gaps Across Backend Services, Models, API Routers, and Frontend Client Contracts.

---

## 1. Complete Forensic Defect Ledger

| Gap ID | Severity | Category | Description | Root Cause | Affected Files | Resolution Status |
|---|---|---|---|---|---|---|
| **GAP-01** | **P0** | Routing | Double `/v1/v1` prefixing broke 62 frontend API calls. | Internal `/v1/...` prefix combined with `API_V1_STR` (`/api/v1`). | `apps/api/app/main.py` | **RESOLVED**: Mounted canonically with `prefix="/api"`; preserved `/api/v1` aliases. |
| **GAP-02** | **P1** | API | Missing `/whatsapp/simulate` required by `WhatsAppSimulator.tsx`. | Simulator called dedicated simulation endpoint not present in Meta webhook handler. | `apps/api/app/routers/whatsapp.py` | **RESOLVED**: Added deterministic qualification simulator returning intent and scorecards. |
| **GAP-03** | **P1** | API | Missing `GET /leads/{lead_id}/conversations` timeline route. | Endpoint only existed under legacy `/conversations/{lead_id}` router. | `apps/api/app/modules/leads/router.py` | **RESOLVED**: Added `get_lead_conversations_endpoint` with strict tenant isolation. |
| **GAP-04** | **P1** | API | Missing takeover, handback, ai-draft, messages, and send endpoints in Omnichannel Inbox. | Verb mismatch between UI actions (`takeover`, `handback`) and backend services (`pause-ai`, `resume-ai`). | `apps/api/app/modules/communication/router.py` | **RESOLVED**: Added first-class endpoint aliases, message timeline posting, and outbound send. |
| **GAP-05** | **P2** | API | Missing `POST /workflows/generate` alias for visual workflow AI builder. | UI expected `/generate` while backend implemented `/from-ai`. | `apps/api/app/modules/workflow/router.py` | **RESOLVED**: Added `@router.post("/generate")` alias. |
| **GAP-06** | **P2** | API | Missing `/snapshot` in OpenAPI schema for revenue intelligence. | Endpoint was marked with `include_in_schema=False`. | `apps/api/app/modules/revenue_intelligence/router.py` | **RESOLVED**: Exposed canonical `/snapshot` in schema. |
| **GAP-07** | **P2** | API | Missing `GET /leads/{lead_id}/recommendations/{recommendation_id}` detail route. | Router only exposed list, refresh, and feedback endpoints. | `apps/api/app/modules/property_recommendation/router.py` | **RESOLVED**: Added single recommendation retrieval endpoint. |
| **GAP-08** | **P3** | Client | Registration fallback called `/auth/callback` instead of `/auth/register`. | Legacy Google OAuth callback helper was reused for direct registration. | `apps/api/app/routers/auth.py`, `apps/web/src/lib/api-client.ts` | **RESOLVED**: Added `/callback` alias to registration and updated `api-client.ts`. |
| **GAP-09** | **P3** | Client | File ingestion called `/v1/ingest/import-file` and `/v1/ingest/imports` with double-prefixing. | Client method included redundant `/v1` prefix. | `apps/web/src/lib/api-client.ts` | **RESOLVED**: Wired to canonical `/ingest/...` endpoints. |
| **GAP-10** | **P1** | API / Model | Frontend called `PUT /leads/${id}` and `PATCH /leads/${id}`, but canonical leads router only exposed `GET`, `PATCH /status`, and `PATCH /stage`. | Missing full lead demographic update endpoint on canonical router. | `apps/api/app/modules/leads/service/legacy_service.py`, `apps/api/app/modules/leads/router.py` | **RESOLVED**: Implemented `update_lead_fields` in `legacy_service.py` and exposed `@router.put("/{lead_id}")` and `@router.patch("/{lead_id}")` with `LeadUpdate` schema and tenant scoping. |
| **GAP-11** | **P2** | Tenancy Model | Setting `broker.organization_id` directly in test scripts failed with `property has no setter`. | `Broker.organization_id` is an ambient read-only `@property`; tenancy is linked via `OrganizationMember`. | `apps/api/app/models/broker.py`, test harnesses | **RESOLVED**: Documented canonical association pattern: `OrganizationMember(organization_id, broker_id, role)`. |
| **GAP-12** | **P2** | Model Mapping | PropertyListing column name mismatches (`area_sqft` vs `area_value`, `is_verified` non-existent). | Legacy field names in test harnesses did not match modern schema. | `apps/api/app/models/property_models.py`, test harnesses | **RESOLVED**: Corrected test fixtures to target `area_value` and `area_unit`. |
| **GAP-13** | **P2** | Model Mapping | ChannelPartner field name mismatches (`partner_code` vs `cp_code`, `agency_name` vs `firm_name`). | Naming discrepancy between sales pipeline conventions and supply-side inventory schema. | `apps/api/app/models/inventory_models.py`, test harnesses | **RESOLVED**: Corrected test fixtures to target `cp_code`, `firm_name`, and `contact_name`. |
| **GAP-14** | **P2** | Concurrency | Simultaneous duplicate unit reservations must fail closed. | Potential double-booking hazard during concurrent client transactions. | `apps/api/app/models/sales_pipeline_models.py` | **VERIFIED**: DB `UniqueConstraint("organization_id", "unit_id", "status", name="uq_unit_hold_active_per_unit")` confirmed working by automated concurrency drill. |
| **GAP-15** | **P1** | Frontend UI | Missing `/invite/accept` route in frontend Next.js application for organization invitation onboarding. | Agency member invitation links routed to missing frontend page. | `apps/web/src/app/invite/accept/page.tsx` | **RESOLVED**: Implemented `/invite/accept` with token verification, UI organization badge, password setup, and member creation. |
| **GAP-16** | **P1** | API Client | Missing invitation API methods in `apps/web/src/lib/api-client.ts`. | Organization member invitation endpoints on backend lacked client wrappers. | `apps/web/src/lib/api-client.ts` | **RESOLVED**: Added `verifyInvitation`, `acceptInvitation`, `createOrganizationInvitation`, `listOrganizationInvitations`, `revokeOrganizationInvitation`. |
| **GAP-17** | **P2** | Database Performance | Sequential scan on `leads` table during multi-tenant filtering under high concurrency. | Missing composite index on `(organization_id, deleted_at, created_at)`. | `apps/api/app/models/lead.py`, `apps/api/alembic/versions/0051_add_leads_org_deleted_created_index.py` | **RESOLVED**: Created forward additive Alembic migration `0051` creating `Index("ix_leads_org_deleted_created", "organization_id", "deleted_at", "created_at")`; tested on PostgreSQL with `EXPLAIN` proving index scan. |
| **GAP-18** | **P2** | Scalability / Pooling | Direct PostgreSQL connection pool sizing in `render.yaml` risked exceeding Supabase direct connection limits under horizontal scaling ($C_{\max} > 100$). | Discrepancy between single-process load testing local overrides (50 conns) vs production multi-worker deployment topology. | `render.yaml`, `apps/api/tests/test_connection_pool_budget.py` | **RESOLVED**: Formally budgeted multi-worker deployment topology: API 1x4 (pool 5, overflow 5) = 40, Celery 1x4 (pool 3, overflow 2) = 20, Beat 1x1 (pool 1, overflow 1) = 2, Admin = 3 $\rightarrow C_{\max} = 65 \le 100$ (Supabase limit). Verified via automated unit test. |

---

## 2. Second-Stage Defect Reconciliation Status

- **Total Gaps Identified Across All Stages:** 18 Gaps.
- **P0 Blockers:** 1 (100% Resolved).
- **P1 Critical Gaps:** 6 (100% Resolved).
- **P2 High Priority Gaps:** 9 (100% Resolved / Verified).
- **P3 Quality-of-Life:** 2 (100% Resolved).
- **Remaining Unresolved Architectural Gaps:** **0**.
