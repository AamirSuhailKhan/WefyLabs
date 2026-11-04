# WEFYLABS REAL ESTATE REVENUE OS — PUBLIC LAUNCH CHECKLIST & DEPLOYMENT RUNBOOK (PHASE 15)

**Classification:** Commercial Release Preflight, Environment Configuration & External Service Activation Runbook  
**Date:** October 30, 2026  
**Auditor:** Antigravity Autonomous Systems Engineering Team  
**Git Working Branch:** `level-3` (Commit `c25e2b8`)  
**Deployment State:** Render Deployment and Live Third-Party Secrets **INTENTIONALLY DEFERRED** until operator authorization  

---

## 1. Executive Pre-Launch Overview

This document provides the exhaustive, step-by-step operational runbook for transitioning the WefyLabs Real Estate Revenue Operating System from its verified candidate state (`c25e2b8`) to public production on Render and Supabase.

---

## 2. External Third-Party Integration Activation Matrix

All external third-party integrations must be activated and transitioned through the stages defined below:

| External Service | Code Implementation | Local Mock Tested | Sandbox Validated | Production Credentials Injected | Live Traffic Activated |
|---|:---:|:---:|:---:|:---:|:---:|
| **Meta WhatsApp Cloud API** | [x] COMPLETE | [x] COMPLETE (13/13 tests) | [ ] PENDING INPUT | [ ] DEFERRED | [ ] DEFERRED |
| **Google Calendar OAuth** | [x] COMPLETE | [x] COMPLETE | [ ] PENDING INPUT | [ ] DEFERRED | [ ] DEFERRED |
| **AI LLM Inference (Gemini)**| [x] COMPLETE | [x] COMPLETE | [ ] PENDING INPUT | [ ] DEFERRED | [ ] DEFERRED |
| **Email Gateway (Brevo/SMTP)**| [x] COMPLETE | [x] COMPLETE | [ ] PENDING INPUT | [ ] DEFERRED | [ ] DEFERRED |
| **SMS Gateway (Twilio/Exotel)**| [x] COMPLETE | [x] COMPLETE | [ ] PENDING INPUT | [ ] DEFERRED | [ ] DEFERRED |
| **Razorpay Payment Gateway** | [x] COMPLETE | [x] COMPLETE | [ ] PENDING INPUT | [ ] DEFERRED | [ ] DEFERRED |

---

## 3. Production Environment Secret Configuration Checklist

Before initiating live public deployment on Render, the following environment variables must be populated in the Render dashboard:

### 3.1 Database & Security Secrets
- [ ] `DATABASE_URL`: Hosted Supabase PostgreSQL 17.6 connection string with session pooling (Port 5432).
- [ ] `REDIS_URL`: Managed Redis connection string (e.g., Upstash or Render Managed Redis).
- [ ] `SECRET_KEY`: High-entropy 64-character secret for JWT signing.
- [ ] `SUPABASE_JWT_SECRET`: Matching JWT signing secret for Supabase Auth interoperability.

### 3.2 External Communication & Integration Credentials
- [ ] `WHATSAPP_PHONE_NUMBER_ID`: Meta Business Phone Number ID.
- [ ] `WHATSAPP_ACCESS_TOKEN`: Meta System User permanent access token.
- [ ] `WHATSAPP_APP_SECRET`: Meta App Secret for HMAC webhook verification.
- [ ] `WHATSAPP_VERIFY_TOKEN`: Custom webhook verification token.
- [ ] `GOOGLE_CLIENT_ID`: Google Cloud Console OAuth 2.0 Web Client ID.
- [ ] `GOOGLE_CLIENT_SECRET`: Google Cloud Console OAuth 2.0 Client Secret.
- [ ] `GOOGLE_OAUTH_REDIRECT_URI`: Public callback URI (e.g. `https://api.wefylabs.com/calendar/google/callback`).
- [ ] `GEMINI_API_KEY`: Google AI Studio production API key.
- [ ] `RAZORPAY_KEY_ID`: Production Razorpay Merchant Key ID.
- [ ] `RAZORPAY_KEY_SECRET`: Production Razorpay Secret Key.
- [ ] `RAZORPAY_WEBHOOK_SECRET`: Production Razorpay Webhook Secret.
- [ ] `SMTP_USER` & `SMTP_PASSWORD`: Brevo / SendGrid transactional email credentials.

---

## 4. Controlled Deployment Sequence Runbook

### Step 1: Pre-Release Database Verification
Execute dedicated release migration preflight on the production database:
```bash
python apps/api/scripts/release_migration.py --dry-run
```
*Expected Output:* `status: "ALREADY_AT_HEAD"`, `revision: "0050_broker_subscription_constraint_parity"`.

### Step 2: Push Certified Commit to Remote
Push the certified release commit to the remote tracking branch:
```bash
git push origin level-3
```

### Step 3: Trigger Web & Worker Deployments on Render
Manually trigger deployments in the Render dashboard for the three services (configured with `autoDeploy: false`):
1. `wefylabs-api` (FastAPI REST API)
2. `wefylabs-celery-worker` (Background Worker Queue)
3. `wefylabs-celery-beat` (Scheduled Task Scheduler)

### Step 4: Post-Deployment Smoke Probes
Execute live health probes against the public URL:
```bash
curl -f https://api.wefylabs.com/health/live
curl -f https://api.wefylabs.com/health/readiness
curl -f https://api.wefylabs.com/health/deep
```

---

## 5. Rollback & Disaster Recovery Runbook

If any fatal anomaly is detected post-deployment:
1. **API Rollback:** Revert deployment in Render to previous stable image.
2. **Worker Safe Drain:** Issue `SIGTERM` to Celery workers allowing in-flight tasks to complete.
3. **Database Guard:** Supabase PITR (Point-In-Time Recovery) is active with daily automated snapshots. Zero schema downgrades should be executed directly; forward-only hotfixes must be deployed via `release_migration.py`.

