# WEFYLABS REAL ESTATE REVENUE OS — ARCHITECTURE & DATA FLOW (SECOND-STAGE FORENSIC AUDIT)
**Classification:** Systems Architecture & Data Flow Specification  
**Date:** October 30, 2026  
**Auditor:** Antigravity Autonomous Systems Engineering Team

---

## 1. Verified Architecture & Data Relationships

The forensic verification confirms four tightly integrated tiers designed around multi-tenancy, transactional consistency, and asynchronous decoupling:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        PRESENTATION LAYER                              │
│  Next.js 15 (React 19, TypeScript 5.9, Tailwind CSS, Lucide Icons)     │
│  58 Production Pages: /dashboard/*, /portal/*, /settings/*, /mobile   │
│  API Client: 331 verified contracts in apps/web/src/lib/api-client.ts │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ HTTP / WebSocket
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                        API GATEWAY & ROUTING                           │
│  FastAPI (Python 3.14.6 Async)                                         │
│  847 Registered URL Paths, 943 Operations across 50+ Domain Routers    │
│  Middlewares: CORS, Tenant Boundary, Rate Limiting, Request Tracking   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ Dependency Injection
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                       DOMAIN SERVICE LAYER                             │
│  Hexagonal DDD Modules in apps/api/app/modules/*                       │
│  - Lead Ingestion & Attribution Engine (apps/api/app/modules/leads)    │
│  - Omnichannel Communication Engine v2 (app/modules/communication)     │
│  - AI Sales Agent & Decision Outbox (app/modules/ai_agent)             │
│  - Supply Side Inventory OS (app/modules/property_inventory)           │
│  - Deal & Transaction Pipeline (app/modules/deal_pipeline)             │
│  - Revenue Intelligence Engine (app/modules/revenue_intelligence)      │
└───────────────────┬────────────────────────────────┬───────────────────┘
                    │                                │
                    ▼ SQL (AsyncSession)             ▼ Redis / Celery Task
┌───────────────────────────────────────┐ ┌──────────────────────────────┐
│          PERSISTENCE LAYER            │ │    ASYNC PROCESSING ENGINE   │
│  PostgreSQL 17.6 + pgvector           │ │  Celery Workers & Beat       │
│  410 SQLAlchemy Models / Tables       │ │  Redis In-Memory State Cache │
│  Multi-Tenant Scoped Foreign Keys     │ │  Outbound Message Queues     │
│  Alembic Head: 0050                   │ │  Scheduled Follow-Up Cadence │
└───────────────────────────────────────┘ └──────────────────────────────┘
```

---

## 2. Core Domain Relationship Specifications

### 2.1 Multi-Tenant Identity & Membership Model
- **Organizations (`organizations`):** Top-level tenancy root carrying `plan`, `operating_market_ids`, `currency_code`, and `country_code`.
- **Brokers (`brokers`):** Individual user credentials, Google OAuth subject, phone, and subscription status. Note: `Broker.organization_id` is an ambient read-only `@property` that dynamically returns the organization context from the active session or falls back to `str(self.id)`.
- **Organization Members (`organization_members`):** Junction table associating a `Broker` with an `Organization`, assigning an RBAC role (`owner`, `admin`, `manager`, `agent`).
- **Workspaces (`workspaces`):** Sub-tenant partitions within an organization for team or branch segmentation.

### 2.2 Residential Sales Pipeline & Deal Relationships
- **Leads (`leads`):** Customer profile, budget range (`budget_min`, `budget_max`), intent score (`hot`, `warm`, `cold`), and pipeline stage (`new`, `contacted`, `viewing`, `negotiating`, `closed_won`, `closed_lost`).
- **Property Listings (`property_listings`):** Real estate inventory records with `area_value`, `area_unit`, `locality`, `price`, `property_type`, and `status`.
- **Lead-Property Interest (`lead_property_interests`):** Bi-directional matching junction recording `match_score`, `deterministic_score`, `confidence`, and viewing status (`MATCHED`, `SHORTLISTED`, `INTERESTED`, `VISIT_REQUESTED`, `RESERVED`, `PURCHASED`).
- **Deals (`deals`):** Commercial transaction contracts with `deal_reference`, `deal_title`, `agreed_price`, `current_stage`, and `status`.

### 2.3 Supply-Side Developer & Inventory Hierarchy
- **Real Estate Developer (`real_estate_developers`):** Legal builder entity with RERA number and GST details.
- **Projects (`real_estate_projects`):** Multi-phase residential or commercial developments.
- **Phases (`project_phases`):** Construction and regulatory phases of a project.
- **Buildings / Towers (`project_buildings`):** Individual towers linked to a phase via `phase_id`.
- **Floors (`project_floors`):** Floor records linked to a building via `building_id`.
- **Units (`project_units`):** Atomic sellable units linked to project, phase, building, and floor, featuring state machine transitions (`available` $\rightarrow$ `reserved` $\rightarrow$ `booked` $\rightarrow$ `sold`).
- **Unit Holds (`unit_holds`):** Time-to-live reservation locks enforcing exclusive unit allocation via `UniqueConstraint("organization_id", "unit_id", "status")`.
- **Channel Partners (`channel_partners`):** External brokerage firms and brokers with tier levels (`standard`, `silver`, `gold`, `platinum`) and commission agreements.

---

## 3. End-to-End Operational Lifecycle Flows

### 3.1 Lead-to-Deal Closing Flow
1. **Inbound Ingestion:** Lead ingested via Meta WhatsApp webhook, web landing form, or manual entry.
2. **Attribution:** Source attribution record created in `source_attributions` capturing campaign and channel parameters.
3. **Qualification:** Rule-based and deterministic scoring evaluates budget, timeline, and configuration requirements.
4. **Inventory Matching:** Forward search discovers matching units in `property_listings` and records entries in `lead_property_interests`.
5. **Customer Engagement:** Automated WhatsApp/SMS response is generated or broker takes over conversation in `/dashboard/inbox`.
6. **Viewing & Deal Creation:** Site visit appointment scheduled in `meetings`; commercial deal created in `deals` at stage `OPPORTUNITY`.
7. **Negotiation & Hold:** Deal advances to `NEGOTIATION`; unit hold placed in `unit_holds` setting unit to `RESERVED`.
8. **Token & Closing:** Booking token advance recorded; deal transitions to `CLOSING` / `CLOSED_WON`; unit inventory status transitions to `BOOKED` $\rightarrow$ `SOLD`.

### 3.2 Dual-Control Communication Flow
1. Customer sends message $\rightarrow$ Omnichannel normalizer creates message in `channel_messages`.
2. AI evaluation verifies if lead query requires escalation.
3. If human agent clicks "Take Over", POST `/communication/v2/conversations/{id}/takeover` sets `control_mode = "human"` and pauses automated AI responses.
4. Agent communicates directly via unified timeline.
5. Upon conversation resolution, POST `/communication/v2/conversations/{id}/handback` safely resumes background autonomous nurturing.
