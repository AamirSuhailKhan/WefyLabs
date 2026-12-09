# WefyLabs

WefyLabs is a supervised Recovery-preview application for real-estate broker lead recovery workflows.

The current shipping boundary is intentionally narrow. This repository also contains broader CRM, automation, provider, billing and background-worker code, but those surfaces are not accepted as the deployed product.

## Current Shipping Boundary

As of the `launch/v6-hardening` branch:

- Deployed profile: `recovery_preview`
- Provisioned login only
- Explicit workspace selection
- Recovery queue and lead/action review
- Recovery import/replay checks
- Visits and results surfaces
- Booking intentionally unavailable as `503 RECOVERY_BOOKING_UNAVAILABLE`
- Consent omission/default remains pending/unknown
- Imported consent does not grant outreach permission
- Worker, Celery Beat and live provider execution are blocked in preview
- Simulated records and stored amounts are not proof of real attendance or revenue

Current gate status remains:

- L0: RED until engineering closure evidence is complete
- L1: BLOCKED until hosted operator/pilot evidence is complete
- L2: EXTERNAL_BLOCKED until legal, provider, commercial, production-data and production-cutover approvals exist

Do not treat local test success as public-launch approval.

## Repository

```bash
git clone --branch launch/v6-hardening https://github.com/AamirSuhailKhan/WefyLabs.git
cd WefyLabs
```

## Stack

- Backend: FastAPI, Python 3.11, SQLAlchemy 2, Alembic
- Database/cache: PostgreSQL 16 with pgvector, Redis 7
- Frontend: Next.js 15, React 19, TypeScript
- Background jobs: Celery code exists, but worker/Beat execution is blocked for Recovery preview
- Deployment template: Render API template in `render.yaml`
- Frontend deployment: use a verified Next.js hosting target with explicit `NEXT_PUBLIC_API_URL`

## Local Backend Checks

```bash
cd apps/api
python -m pip install -r requirements.lock.txt -r requirements-test.txt
python -m pytest -v --tb=short
```

Use a disposable local PostgreSQL database for migration-from-zero checks. Never run destructive migration checks against production or valuable data.

## Local Frontend Checks

```bash
cd apps/web
npm ci
npm run test
npm run typecheck
npm run build
```

Production frontend builds must set:

```bash
NEXT_PUBLIC_APPLICATION_PROFILE=recovery_preview
NEXT_PUBLIC_API_URL=https://YOUR_API_HOST/api/v1
```

or provide a verified same-origin API rewrite with `BACKEND_INTERNAL_URL`.

## Deployment Notes

The Render blueprint is a Recovery-preview API template, not release approval.

Required API secrets/config include:

- `ENV=production`
- `APPLICATION_PROFILE=recovery_preview`
- `DATABASE_URL`
- `DATABASE_DIRECT_URL` for release migration flows
- `REDIS_URL`
- `SECRET_KEY`
- `SUPABASE_JWT_SECRET`
- `CORS_ORIGINS`
- `FRONTEND_URL`

Startup migrations are disabled. Use the dedicated release migration runner against an authorised disposable or approved target:

```bash
cd apps/api
python scripts/release_migration.py --dry-run
```

Run real migrations only after target identity, disposability/approval and rollback are verified.

## Do Not Enable Without Separate Approval

- public registration
- OAuth in deployed Recovery preview
- live WhatsApp/SMS/email sending
- Celery workers and Beat
- booking creation
- billing/payment flows
- production customer data migration
- provider webhooks/callbacks
- claims of realised revenue or verified attendance

## Evidence

Use the launch and audit evidence under:

- `docs/launch/`
- `docs/audit/`
- `docs/neon/` if present

Historical reports are useful evidence, but they are not proof for a later commit unless the same checks are rerun or authenticated for that exact source state.

## License

Commercial / Proprietary. All rights reserved.
