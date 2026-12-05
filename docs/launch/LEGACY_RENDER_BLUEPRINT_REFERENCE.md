# Historical Render configuration reference

The following is the complete default Blueprint before stage117 (SHA-256 `8358602524468e25330b766970aeb975aa11eff5f4844b0193e3f8b10af2b93f`). It is preserved for review and is not an approved deployment configuration. It declares broad worker/beat services and unused providers. Recovery preview worker/beat startup is unavailable. Do not copy this reference into a deployable Blueprint without a separate review. Removing declarations locally does not suspend, delete or change any existing hosted resource.

```yaml
services:
  # ── 1. WefyLabs FastAPI REST API ──────────────────────────────────────────
  - type: web
    name: wefylabs-api
    numInstances: 1
    env: python
    rootDir: apps/api
    buildCommand: pip install -r requirements.lock.txt
    startCommand: ./entrypoint.sh
    healthCheckPath: /health/readiness
    autoDeploy: false
    envVars:
      - key: ENV
        value: production
      - key: DATABASE_URL
        sync: false
      - key: REDIS_URL
        sync: false
      - key: SECRET_KEY
        generateValue: true
      - key: SUPABASE_JWT_SECRET
        sync: false
      - key: GEMINI_API_KEY
        sync: false
      - key: SMTP_HOST
        value: smtp-relay.brevo.com
      - key: SMTP_PORT
        value: "587"
      - key: SMTP_USER
        sync: false
      - key: SMTP_PASSWORD
        sync: false
      - key: RAZORPAY_ENVIRONMENT
        sync: false
      - key: RAZORPAY_KEY_ID
        sync: false
      - key: RAZORPAY_KEY_SECRET
        sync: false
      - key: RAZORPAY_WEBHOOK_SECRET
        sync: false
      - key: CORS_ORIGINS
        sync: false
      - key: API_URL
        sync: false
      - key: FRONTEND_URL
        sync: false
      - key: GOOGLE_CLIENT_ID
        sync: false
      - key: GOOGLE_CLIENT_SECRET
        sync: false
      - key: GOOGLE_OAUTH_REDIRECT_URI
        sync: false
      # Render's internal proxy IPs — allows correct X-Forwarded-For resolution
      - key: TRUSTED_PROXY_IPS
        value: "10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
      - key: WORKERS
        value: "4"
      - key: SUPER_ADMIN_EMAILS
        sync: false
      - key: DATABASE_POOL_SIZE
        value: "3"
      - key: DATABASE_MAX_OVERFLOW
        value: "2"

      - key: AI_PROVIDER
        value: gemini
      - key: AI_MODEL
        sync: false
      - key: OPENAI_API_KEY
        sync: false
      - key: ANTHROPIC_API_KEY
        sync: false
      - key: STORAGE_BACKEND
        value: s3
      - key: STORAGE_BUCKET_NAME
        sync: false
      - key: STORAGE_ENDPOINT_URL
        sync: false
      - key: STORAGE_REGION
        sync: false
      - key: STORAGE_ACCESS_KEY_ID
        sync: false
      - key: STORAGE_SECRET_ACCESS_KEY
        sync: false
      - key: KNOWLEDGE_STORAGE_PROVIDER
        value: s3

  # ── 2. WefyLabs Celery Worker ──────────────────────────────────────────────
  - type: worker
    name: wefylabs-celery-worker
    numInstances: 1
    env: python
    rootDir: apps/api
    buildCommand: pip install -r requirements.lock.txt
    startCommand: >
      celery -A app.celery_app.celery_app worker
      --loglevel=info
      --concurrency=4
      -Q lead_queue,email_queue,whatsapp_queue,notification_queue,analytics_queue,webhook_queue,ai_queue,retry_queue,dead_letter_queue,knowledge-ingestion,knowledge-parser,knowledge-ocr,knowledge-extraction,knowledge-chunking,knowledge-embedding,knowledge-indexing,knowledge-reindex,knowledge-deletion,knowledge-evaluation,knowledge-retry,knowledge-dead-letter,calendar-sync,reminders,booking,calendar-conflict,meeting-preparation,no-show-prediction,crm-intelligence-processing,lead-health,sla-monitoring,pipeline-analysis,agent-analysis,anomaly-detection,daily-brief,prediction,forecast,drift-monitoring,batch-prediction,outcome-processing,workflow-trigger,workflow-execution,workflow-actions,workflow-timers,workflow-approvals,memory-decay,memory-retention,sales-loop-orchestration,sales-loop-retry,export_queue,import_queue
    autoDeploy: false
    envVars:
      - key: ENV
        value: production
      - key: DATABASE_URL
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: DATABASE_URL
      - key: REDIS_URL
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: REDIS_URL
      - key: SECRET_KEY
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: SECRET_KEY
      - key: GEMINI_API_KEY
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: GEMINI_API_KEY
      - key: SMTP_HOST
        value: smtp-relay.brevo.com
      - key: SMTP_PORT
        value: "587"
      - key: SMTP_USER
        sync: false
      - key: SMTP_PASSWORD
        sync: false
      - key: DATABASE_POOL_SIZE
        value: "2"
      - key: DATABASE_MAX_OVERFLOW
        value: "1"

      - key: SUPABASE_JWT_SECRET
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: SUPABASE_JWT_SECRET
      - key: AI_PROVIDER
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: AI_PROVIDER
      - key: AI_MODEL
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: AI_MODEL
      - key: OPENAI_API_KEY
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: OPENAI_API_KEY
      - key: ANTHROPIC_API_KEY
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: ANTHROPIC_API_KEY
      - key: RAZORPAY_ENVIRONMENT
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: RAZORPAY_ENVIRONMENT
      - key: RAZORPAY_KEY_ID
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: RAZORPAY_KEY_ID
      - key: RAZORPAY_KEY_SECRET
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: RAZORPAY_KEY_SECRET
      - key: RAZORPAY_WEBHOOK_SECRET
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: RAZORPAY_WEBHOOK_SECRET
      - key: GOOGLE_CLIENT_ID
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: GOOGLE_CLIENT_ID
      - key: GOOGLE_CLIENT_SECRET
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: GOOGLE_CLIENT_SECRET
      - key: GOOGLE_OAUTH_REDIRECT_URI
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: GOOGLE_OAUTH_REDIRECT_URI
      - key: STORAGE_BACKEND
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_BACKEND
      - key: STORAGE_BUCKET_NAME
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_BUCKET_NAME
      - key: STORAGE_ENDPOINT_URL
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_ENDPOINT_URL
      - key: STORAGE_REGION
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_REGION
      - key: STORAGE_ACCESS_KEY_ID
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_ACCESS_KEY_ID
      - key: STORAGE_SECRET_ACCESS_KEY
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_SECRET_ACCESS_KEY
      - key: KNOWLEDGE_STORAGE_PROVIDER
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: KNOWLEDGE_STORAGE_PROVIDER

  # ── 3. WefyLabs Celery Beat Scheduler ──────────────────────────────────────
  # CRITICAL: Without this service, ALL scheduled tasks never fire on Render.
  # This includes: follow-up evaluation, SLA monitoring, daily briefings,
  # prediction refresh, memory decay, workflow timers, and all cron-based automations.
  - type: worker
    name: wefylabs-celery-beat
    numInstances: 1
    env: python
    rootDir: apps/api
    buildCommand: pip install -r requirements.lock.txt
    startCommand: >
      celery -A app.celery_app.celery_app beat
      --loglevel=info
      --scheduler celery.beat:PersistentScheduler
      --pidfile=/tmp/celerybeat.pid
      --schedule=/tmp/celerybeat-schedule
    autoDeploy: false
    envVars:
      - key: ENV
        value: production
      - key: DATABASE_URL
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: DATABASE_URL
      - key: REDIS_URL
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: REDIS_URL
      - key: SECRET_KEY
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: SECRET_KEY
      - key: GEMINI_API_KEY
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: GEMINI_API_KEY
      - key: DATABASE_POOL_SIZE
        value: "1"
      - key: DATABASE_MAX_OVERFLOW
        value: "0"
      - key: SUPABASE_JWT_SECRET
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: SUPABASE_JWT_SECRET
      - key: AI_PROVIDER
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: AI_PROVIDER
      - key: AI_MODEL
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: AI_MODEL
      - key: OPENAI_API_KEY
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: OPENAI_API_KEY
      - key: ANTHROPIC_API_KEY
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: ANTHROPIC_API_KEY
      - key: RAZORPAY_ENVIRONMENT
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: RAZORPAY_ENVIRONMENT
      - key: RAZORPAY_KEY_ID
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: RAZORPAY_KEY_ID
      - key: RAZORPAY_KEY_SECRET
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: RAZORPAY_KEY_SECRET
      - key: RAZORPAY_WEBHOOK_SECRET
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: RAZORPAY_WEBHOOK_SECRET
      - key: GOOGLE_CLIENT_ID
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: GOOGLE_CLIENT_ID
      - key: GOOGLE_CLIENT_SECRET
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: GOOGLE_CLIENT_SECRET
      - key: GOOGLE_OAUTH_REDIRECT_URI
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: GOOGLE_OAUTH_REDIRECT_URI
      - key: STORAGE_BACKEND
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_BACKEND
      - key: STORAGE_BUCKET_NAME
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_BUCKET_NAME
      - key: STORAGE_ENDPOINT_URL
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_ENDPOINT_URL
      - key: STORAGE_REGION
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_REGION
      - key: STORAGE_ACCESS_KEY_ID
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_ACCESS_KEY_ID
      - key: STORAGE_SECRET_ACCESS_KEY
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: STORAGE_SECRET_ACCESS_KEY
      - key: KNOWLEDGE_STORAGE_PROVIDER
        fromService:
          type: web
          name: wefylabs-api
          envVarKey: KNOWLEDGE_STORAGE_PROVIDER

```
