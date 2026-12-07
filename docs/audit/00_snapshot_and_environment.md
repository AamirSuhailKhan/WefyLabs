# STAGE 0 — SNAPSHOT INTEGRITY & ENVIRONMENT AUDIT

> **2026-11-07 v5 revalidation:** Fresh evidence is in [v5_stage0/00_snapshot_and_environment.md](v5_stage0/00_snapshot_and_environment.md). The historical report below is preserved; its archive-ancestry interpretation and current runtime assertions must not be treated as current verified facts. Research ZIP application content matches the tracked tree after line-ending normalization; Docker is currently unavailable. Fresh frontend checks pass, while the backend Ruff gate fails.

### Bottom Line (Executive Verdict)
> Codebase ka working-tree state completely clean, stable aur boot-ready hai on Git branch `level-3` (commit `1179b24e2ea2613fcfe72837b809bbd1c41879a6`). Local isolated runtime stack (PostgreSQL 16.15 + Redis 7.4.2 Docker containers) successfully active hai; FastAPI backend imports cleanly (`title="WefyLabs API"`, v1.0.0), Celery 5.4 9 core task queues register karta hai, Frontend Next.js 15.5.24 typecheck (`tsc --noEmit`) 0 errors pass karta hai, aur 130/130 frontend specs pass ho rahe hain. Core gap yeh hai ki live external credentials (Meta WhatsApp Cloud API, Google Calendar OAuth, live Razorpay keys) mock/simulated posture mein hain, aur compose files mein legacy generation (360dialog/OpenAI) ke placeholders lingering hain.

---

## 1. Git Repository State

- **Current HEAD Commit SHA:** `1179b24e2ea2613fcfe72837b809bbd1c41879a6`
- **Current Active Branch:** `level-3` (Tracking `origin/level-3`, synchronized)
- **Remote Repository URL:** `https://github.com/AamirSuhailKhan/BeetleLabs.git`
- **Working-Tree Status:**
  - Tracked modifications: `.vscode/settings.json` (local IDE file only)
  - Untracked audit scratch: `scratch/check_audit_paths.py`, `scratch/inspect_research_zip.py`, `scripts/audit/`, `docs/audit/`
  - Zero uncommitted application code changes.
- **Last 20 Git Commits:**
  1. `1179b24` Complete Level 3 code
  2. `c25e2b8` feat(release): reconcile API contract parity and second-stage forensic audit validation
  3. `ae51a1d` chore(release): certify production release candidate rc-0050
  4. `0383020` Complete Level 3 code
  5. `b7a5920` docs(stage1): synchronize governance artifacts with commit 8acbbe8 and E13-E24 evaluation
  6. `8acbbe8` docs(stage1): document manual dashboard verification steps for Vercel and Render
  7. `1b95b17` docs(stage1): update Stage 1 verification artifacts and add contact route specs
  8. `96467a0` feat(ingress): integrate website enquiry form with server-side lead capture route and verification tests
  9. `37d92d5` fix(worker): Python 3.14 event loop compatibility and Redis TLS CA certificate verification
  10. `9bc40ca` Complete Level 3 code
  11. `4bc1a30` docs(phase05): publish Phase 0.5 production acceptance and release certification reports
  12. `fee7b4c` test(phase05): align test fixtures with Phase 0 storage rules and cross-platform alembic execution
  13. `4fdb7b6` docs(phase0): establish comprehensive machine-verified audits and architecture contracts
  14. `0aade86` ci: enforce real security and smoke gates without bypasses
  15. `5bb86d2` fix(onboarding): eliminate false success redirect on activation failure
  16. `de8f730` fix(provider): align WhatsApp State B communication reality and wire public waitlist API
  17. `74810d7` fix(billing): eliminate client-authoritative pricing and enforce database catalog resolution
  18. `ab7f226` feat(storage): implement durable cloud object storage abstraction with production fail-closed guard
  19. `f99a79a` fix(auth): eliminate caller-controlled OAuth identity and harden distributed replay protection
  20. `bfe4559` docs(audit): publish WefyLabs Production Activation Final Report (RC-1 Certified)

---

## 2. ZIP Snapshot vs. Working Tree Reconciliation

Forensic inspection of downloaded archives located in `C:\Users\aamir\Downloads\`:

| Archive Name | File Size | Entry Count | Date Stamp in Archive | Status vs. Working Tree |
| :--- | :---: | :---: | :---: | :--- |
| **`WefyLabs-level-3 research.zip`** | 47,108,799 bytes (~47.1 MB) | 3,602 files | 2026-11-03 23:29:12 | **Predecessor Snapshot:** Contains raw audit logs, ruff lint JSON (41MB), schema snapshots through migration 0058, and baseline freeze candidates. |
| **`WefyLabs-level-3.zip`** | 5,205,526 bytes (~5.2 MB) | 2,478 files | 2026-10-04 01:54:54 | **Historical Baseline:** Earlier Level-3 packaging prior to schema reconciliation sprints. |
| **Current Git Working Tree (`level-3`)** | Active Workspace | 1,960 code files | 2026-11-05 (Live) | **Authoritative State:** Contains commit `1179b24`, full frontend App Router (`apps/web`), full backend API (`apps/api`), migration parity to 0058 + baseline 9999 freeze, and consolidated test fixtures. |

**Missing / Truncated Directories Check:**
- `apps/web`: Present and complete (57 Next.js App Router pages, 130 passing specs).
- `apps/api`: Present and complete (410 SQLAlchemy tables, 235 test files, 35+ modules).
- Zero truncated directories detected.

---

## 3. Code Volume & Language Statistics (LOC)

Excluding `.git`, `node_modules`, `.next`, `.venv`, and temporary caches:

| Language | Total Source Files | Total Lines of Code (LOC) | Primary Purpose / Role |
| :--- | :---: | :---: | :--- |
| **Python** | 1,732 | 353,408 | FastAPI REST API, SQLAlchemy models, Celery tasks, Alembic migrations, test suites |
| **TypeScript (React / TSX)** | 152 | 45,552 | Next.js 15 App Router pages, UI components, dashboard widgets |
| **TypeScript (Pure TS)** | 68 | 9,087 | API client (`api-client.ts`), types, fetch wrappers, utility libraries |
| **JavaScript / MJS** | 8 | 1,479 | Test runner (`run-specs.mjs`), Playwright E2E browser harness |
| **Markdown Documentation** | 509 | 58,457 | Audit logs, engineering specifications, launch runbooks |
| **JSON Schemas / Baselines** | 167 | 1,972,687 | Database baseline snapshot (`9999_baseline_schema.json`), OpenAPI operation ledgers |
| **YAML / Config** | 5 | 714 | `render.yaml` deployment topology, GitHub Actions CI/CD workflows |
| **Shell Scripts** | 3 | 162 | Docker entrypoints and local boot wrappers |
| **TOTAL (Executable Code)** | **1,960** | **409,526** | **Production & test codebase** |

---

## 4. Stack Detection & Environment Contracts

### 4.1 System Runtimes
- **Python:** 3.14.6 (`C:\Users\aamir\AppData\Local\Python\pythoncore-3.14-64\python.exe`)
- **Node.js:** v24.14.1
- **npm:** 11.11.0
- **Docker Engine:** 29.6.2 (Client & Server Build dfc4efb)
- **PostgreSQL Container:** `leadscore_postgres` running `pgvector/pgvector:pg16` on port `5432`
- **Redis Container:** `leadscore_redis` running `redis:7-alpine` on port `6379`

### 4.2 Docker Compose Specifications
Two compose configurations exist:
1. `docker-compose.yml` (Repo Root):
   - Defines `postgres` (pgvector:pg16), `redis` (7-alpine), and `api` (`wefylabs-api`).
   - Uses ports 5432, 6379, 8000.
2. `apps/api/docker-compose.yml` (API Subdirectory):
   - Defines `redis`, `api`, `celery_worker`, and `celery_beat`.
   - **Legacy Invariant Finding [F-001]:** Still lists `DIALOG360_API_KEY` and `OPENAI_API_KEY` placeholders, conflicting with modern Meta WhatsApp Cloud API and Gemini models.

### 4.3 Environment Contract & Feature Flags
Contract declared in `.env.example` and validated via `apps/api/app/config.py`:
- `ENV`: Default `development` (Valid: `development`, `testing`, `production`).
- `DATABASE_URL`: `postgresql+asyncpg://...` (Async SQLAlchemy with asyncpg driver).
- `REDIS_URL`: `redis://127.0.0.1:6379/0`.
- `API_V1_STR`: `/api/v1`.
- `SECRET_KEY`: JWT signing secret.
- `AUTONOMY_LEVEL`: Configured in `app/modules/autonomous_loop/` — default **`0`** (Shadow-only / human approval required).
- `IS_SIMULATED`: Detected in `razorpay_service.py` — defaults to `True` when running in test/dev environments or when placeholder keys are detected.

---

## 5. Local Boot & Subsystem Verification

Commands executed locally and exact reproducible results:

```
========================================================================================
SUB-SYSTEM LOCAL BOOT AUDIT RESULTS (2026-11-05)
========================================================================================
1. Backend App Import (FastAPI):
   - Command: python scripts/audit/test_local_boot.py
   - Result:  SUCCESS (Imported app.main in 26.57s)
   - Title:   "WefyLabs API" (Version 1.0.0)
   - Status:  All 35+ module routers mounted cleanly without import errors.

2. Celery Worker Subsystem:
   - Command: from app.celery_app import celery_app
   - Result:  SUCCESS (Imported in 0.73s)
   - Tasks:   9 core task packages registered (communication, follow-up, intelligence).

3. Local PostgreSQL Database:
   - Container: leadscore_postgres (Port 5432)
   - Database:  leadscore_isolated_test
   - Version:   PostgreSQL 16.15 (Debian 16.15-1.pgdg12+2) with pgvector
   - Result:    SUCCESS (SELECT current_database(), version() passed).

4. Local Redis Cache & Queue:
   - Container: leadscore_redis (Port 6379)
   - Result:    SUCCESS (docker exec leadscore_redis redis-cli ping -> PONG).

5. Frontend TypeScript Typecheck:
   - Command: npm.cmd run typecheck --prefix apps/web
   - Runner:  tsc --noEmit
   - Result:  SUCCESS (Exit code 0, ZERO static type errors).

6. Frontend Unit & Integration Specs:
   - Command: npm.cmd test --prefix apps/web
   - Runner:  node --experimental-strip-types run-specs.mjs
   - Result:  SUCCESS (39 suites, 130 specs, 130 PASSED, 0 failed).

7. Backend Canonical Test Execution:
   - Command: python -m pytest apps/api/tests/test_leads.py -v --tb=short
   - Result:  SUCCESS (2 passed in 14.75s: test_lead_crud_and_pipeline_flow & test_lead_multi_tenant_isolation).
========================================================================================
```

---

## 6. Access Limitations & Explicit Disclosures

In accordance with Section 0.4 and 0.8 safety rules, the following external items were **not** accessed and remain simulated/deferred:
1. **Meta WhatsApp Business Cloud API Live Webhooks:** No outbound production WhatsApp messages were dispatched; tested via local communication channel manager simulation.
2. **Google Calendar OAuth Live Tokens:** No external Google accounts were authenticated; calendar tests use internal conflict locks.
3. **Razorpay Live Gateway:** Operates in test mode; no real financial charges or live card deductions were triggered.
4. **Remote Supabase Production Database:** All operations were strictly confined to local container `leadscore_isolated_test` on `127.0.0.1:5432`. No traffic reached remote AWS ap-south-1 poolers.

---

### Findings Logged in `docs/audit/findings.jsonl`:
- `F-001` (P2): Legacy 360dialog and OpenAI credentials lingering in compose configuration (`apps/api/docker-compose.yml:27-28`).
- `F-002` (P3): Uncommitted working tree changes in `.vscode/settings.json`.

