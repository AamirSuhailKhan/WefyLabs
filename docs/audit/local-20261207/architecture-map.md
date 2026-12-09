# Architecture Map

BASELINE-001: clean da43e76; local implementation audit begun 7 December 2026 (Asia/Calcutta).
Source-backed current paths:

Browser -> Next.js App Router (apps/web/src/app) -> shared api-client.ts / recovery-context.ts -> same-origin /api/v1 proxy -> FastAPI app.main -> CORS -> exact Recovery profile gate -> tracing/security/idempotency middleware -> PrivateRoute/tenant dependency -> current_workspace authority -> existing module services -> AsyncSession -> PostgreSQL.

Recovery owns projections and a permissioned import orchestration, not a second CRM database. Canonical sources include Lead, ChannelMessage, PilotApprovalItem, SchedulingMeeting, VisitEvidence, LeadImportBatch and AuditLog. Import uses a current-member/exclusive workspace boundary, a deterministic batch UUID and request fingerprint. CSV source attestation does not grant outreach consent.

Authentication uses provisioned local password login and JWT. Logout revocation is backed by cache/session state. Recovery discovers current OrganizationMember rows, requires explicit browser workspace choice and rechecks actor/member/role before data access. Agent reads are assigned-contact scoped. Browser context fencing prevents delayed responses from replacing a changed workspace/session.

Production/prod/staging default to recovery_preview; development/testing default legacy_development. Deployed broad profile and live external actions reject. Twenty-eight exact method/path/endpoint identities are permitted, including unavailable booking's explicit 503. CORS precedes gate; downstream permission checks remain required. Workers/Beat/WorkController startup reject preview; no execution consumer is started by this audit. Legacy registration/OAuth/billing/CRM/callback surfaces exist in code but are outside the preview HTTP allowlist.

Redis is an actual owned local service for readiness, auth revocation and durable limits. Celery/job/provider code is statically inventoried; its existence is not preview activation. Providers include local simulation and external adapters; no vendor credential or external transport is used.

Configuration: app.config settings validation, environment profile selection, dotenv exclusion in verification helpers. Backend startup DDL/migrations remain disabled in preview API; image entrypoint performs read-only migration-head validation. Alembic is the schema authority; ORM/schema parity requires separate measured evidence. Structured logging/tracing and AuditLog provide different observation scopes.

CI: three GitHub Actions files (ci.yml, ci-cd.yml, launch-source-safety.yml). Their overlapping install/smoke commands require review; no workflow is executed on a remote runner by this local task. Repository has Docker/Compose, Terraform and Kubernetes artifacts despite older PROJECT_RULES prohibiting Kubernetes; infrastructure artifacts are not deployed or declared active.
