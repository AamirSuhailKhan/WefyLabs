"""
BeetleLabs Central Config & Validation Module
=============================================
Fail-fast configuration validation.
Validates environment variables at application startup.
Ensures insecure defaults (placeholders, weak secret keys) are rejected in production.
"""
from __future__ import annotations

import logging
import json
import os
import re
import ssl
from pathlib import Path
from typing import Annotated, List, Union, Optional, Literal
from dotenv import load_dotenv
from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

logger = logging.getLogger("beetlelabs.config")

# Calculate absolute paths to project directories
API_DIR = Path(__file__).resolve().parent.parent.parent.parent
REPO_ROOT = API_DIR.parent.parent

# Support explicit environment file override via ENV_FILE
env_file_override = os.getenv("ENV_FILE")
if env_file_override:
    if Path(env_file_override).is_file():
        load_dotenv(Path(env_file_override), override=True)
    elif not os.getenv("DATABASE_URL"):
        raise RuntimeError(
            "Explicit ENV_FILE is missing and DATABASE_URL is not supplied; "
            "refusing default environment fallback"
        )
    # Explicitly injected settings may be used without a file. Never fall back
    # to another environment's credentials when an override was requested.
else:
    # Explicitly load .env files with repo root taking canonical precedence
    if (REPO_ROOT / ".env").exists():
        load_dotenv(REPO_ROOT / ".env", override=False)
    if (API_DIR / ".env").exists():
        load_dotenv(API_DIR / ".env", override=False)
    if (REPO_ROOT / ".env.local").exists():
        load_dotenv(REPO_ROOT / ".env.local", override=True)
    if (API_DIR / ".env.local").exists():
        load_dotenv(API_DIR / ".env.local", override=True)
    load_dotenv(Path.cwd() / ".env", override=False)

DEFAULT_SECRET_KEY = "beetlelabs_super_secret_jwt_key_2026_change_in_prod"
DEFAULT_SUPABASE_SECRET = "supabase_jwt_secret_placeholder_32b_dev"


def normalize_database_url(value: str) -> str:
    """Normalize the driver without interpolating credentials into diagnostics."""
    from sqlalchemy.engine import make_url
    try:
        url = make_url(value)
        if url.drivername in {'postgres', 'postgresql'}:
            url = url.set(drivername='postgresql+asyncpg')
        if url.drivername not in {'postgresql+asyncpg', 'sqlite+aiosqlite'}:
            raise ValueError
        if url.drivername == 'postgresql+asyncpg' and (not url.host or not url.database):
            raise ValueError
        # An absolute DNS name may end in a dot. Canonicalize Neon endpoints
        # before TLS, pooler and migration checks consume the engine URL.
        # Otherwise that spelling bypasses the provider-specific boundaries.
        host = (url.host or '').lower().removesuffix('.')
        if url.drivername == 'postgresql+asyncpg' and host.endswith('.neon.tech'):
            url = url.set(host=host)
        _ = url.port
        return url.render_as_string(hide_password=False)
    except Exception:
        raise ValueError('Database URL must use PostgreSQL/asyncpg or SQLite/aiosqlite with a valid target') from None


def database_connection_options(raw_url: str, *, connect_timeout: float = 10,
        command_timeout: float | None = 20, statement_timeout: int | None = 20000,
        application_name: str = 'wefylabs-api', schema: str | None = None):
    """Adapt libpq URL TLS options to asyncpg; retain verified certificate checks.

    asyncpg 0.31 has no channel_binding argument. Fail closed on an explicit
    requirement; operators may explicitly choose verify-full as Neon documents.
    Protocol prepared statement caches keep their driver defaults.
    """
    from sqlalchemy.engine import make_url
    url = make_url(normalize_database_url(raw_url))
    if schema and not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', schema):
        raise ValueError('DB_SCHEMA must be a simple SQL identifier')
    if url.drivername == 'sqlite+aiosqlite':
        return url, {'check_same_thread': False}
    query = dict(url.query)
    if any(isinstance(value, tuple) for value in query.values()):
        raise ValueError('Repeated database connection options are not supported')
    if 'channel_binding' in query:
        raise ValueError('asyncpg does not support channel_binding; explicitly use sslmode=verify-full without channel_binding')
    supported = {'ssl', 'sslmode', 'sslrootcert', 'prepared_statement_cache_size'}
    if set(query) - supported:
        raise ValueError('Unsupported database URL option; use the documented connection settings')
    if 'ssl' in query and 'sslmode' in query:
        raise ValueError('Choose exactly one of ssl or sslmode')
    mode = query.pop('sslmode', query.pop('ssl', None))
    rootcert = query.pop('sslrootcert', None)
    host = (url.host or '').lower()
    neon = host.endswith('.neon.tech')
    transaction_pooler = neon and '-pooler' in host.split('.')[0]
    options = {'timeout': connect_timeout, 'command_timeout': command_timeout}
    if mode in {'require', 'verify-ca', 'verify-full'} or (neon and mode is None):
        try:
            options['ssl'] = ssl.create_default_context(cafile=rootcert)
        except (OSError, ssl.SSLError):
            raise ValueError('Cannot load database TLS root certificates') from None
    elif mode == 'disable' and not neon and not rootcert:
        options['ssl'] = False
    elif mode is not None or rootcert:
        raise ValueError('Database TLS must use require or verify-full; Neon cannot disable TLS')
    if 'prepared_statement_cache_size' in query:
        try:
            if int(query['prepared_statement_cache_size']) < 0:
                raise ValueError
        except ValueError:
            raise ValueError('prepared_statement_cache_size must be a nonnegative integer') from None
    server = {'application_name': application_name}
    if schema and not transaction_pooler:
        server['search_path'] = f'{schema}, public'
    if statement_timeout is not None and not transaction_pooler:
        server['statement_timeout'] = str(statement_timeout)
    options['server_settings'] = server
    return url.set(query=query), options


def migration_database_url(explicit: str | None = None, fallback: str | None = None) -> str:
    """Explicit Alembic target wins; prefer a direct endpoint for session DDL."""
    from sqlalchemy.engine import make_url
    raw = (explicit or os.getenv('ALEMBIC_DATABASE_URL') or os.getenv('DATABASE_DIRECT_URL')
           or os.getenv('DATABASE_URL') or fallback)
    if not raw:
        raise ValueError('A direct database URL is required for migrations')
    normalized = normalize_database_url(raw)
    host = (make_url(normalized).host or '').lower()
    if host.endswith('.neon.tech') and '-pooler' in host.split('.')[0]:
        raise ValueError('Migrations require a direct Neon endpoint; configure DATABASE_DIRECT_URL')
    return normalized


class EnterpriseSettings(BaseSettings):
    def __repr_args__(self):
        # Debug/exception representations must not expose DB, Redis, signing or
        # provider credentials. Explicit internal field access remains unchanged.
        for name in ('PROJECT_NAME', 'VERSION', 'ENV', 'APPLICATION_PROFILE'):
            yield name, getattr(self, name, None)

    PROJECT_NAME: str = "WefyLabs API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    ENV: str = "development"
    APPLICATION_PROFILE: Optional[Literal['recovery_preview','legacy_development']] = None
    # Canonical browser origin used when generating authentication links.
    # Never derive password reset links from an incoming Host header.
    FRONTEND_URL: Optional[str] = None

    # Database & Cache
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/leadscore"
    DATABASE_DIRECT_URL: Optional[str] = None
    DATABASE_POOL_SIZE: Optional[int] = Field(default=None, ge=1, le=100)
    DATABASE_MAX_OVERFLOW: Optional[int] = Field(default=None, ge=0, le=100)
    DATABASE_POOL_TIMEOUT: float = Field(default=30, gt=0, le=300)
    DATABASE_POOL_RECYCLE: int = Field(default=1800, ge=1, le=86400)
    DATABASE_CONNECT_TIMEOUT: float = Field(default=10, gt=0, le=120)
    DATABASE_COMMAND_TIMEOUT: float = Field(default=20, gt=0, le=600)
    DATABASE_STATEMENT_TIMEOUT: int = Field(default=20000, ge=1, le=600000)
    DATABASE_MIGRATION_STATEMENT_TIMEOUT: int = Field(default=900000, ge=1, le=3600000)
    DATABASE_MIGRATION_LOCK_TIMEOUT: int = Field(default=5000, ge=1, le=60000)
    DATABASE_USE_NULLPOOL: bool = False
    DB_SCHEMA: Optional[str] = None
    REDIS_URL: str = "redis://localhost:6379/0"

    # Optional private ClamD service. Unset means scanning is unavailable.
    CLAMAV_HOST: Optional[str] = None
    CLAMAV_PORT: int = 3310
    CLAMAV_TIMEOUT_SECONDS: float = 10.0

    @field_validator("CLAMAV_HOST", mode="before")
    def validate_clamav_host(cls, value):
        return str(value).strip() or None if value is not None else None

    @field_validator("CLAMAV_PORT")
    def validate_clamav_port(cls, value):
        if not 1 <= value <= 65535:
            raise ValueError("CLAMAV_PORT must be between 1 and 65535")
        return value

    @field_validator("CLAMAV_TIMEOUT_SECONDS")
    def validate_clamav_timeout(cls, value):
        if not 0 < value <= 30:
            raise ValueError("CLAMAV_TIMEOUT_SECONDS must be greater than zero and at most 30")
        return value

    # Provider selection is server-side; credentials never enter browser bundles.
    AI_PROVIDER: str = "gemini"
    AI_MODEL: Optional[str] = None
    AI_FALLBACK_PROVIDER: Optional[str] = None
    AI_FALLBACK_MODEL: Optional[str] = None
    AI_TIMEOUT_SECONDS: float = 25.0
    AI_MAX_RETRIES: int = 0
    AI_EXTERNAL_GENERATION_ENABLED: bool = False
    AI_BUDGET_POLICY_JSON: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-3.6-flash"

    @field_validator("AI_PROVIDER", "AI_FALLBACK_PROVIDER", mode="before")
    def validate_ai_provider(cls, value, info):
        if value is None or not str(value).strip():
            return "gemini" if info.field_name == "AI_PROVIDER" else None
        provider = str(value).strip().lower()
        if provider not in {"gemini", "openai", "anthropic"}:
            raise ValueError("AI provider must be gemini, openai, or anthropic")
        return provider

    @field_validator("AI_TIMEOUT_SECONDS")
    def validate_ai_timeout(cls, value):
        if not 0 < value <= 120:
            raise ValueError("AI_TIMEOUT_SECONDS must be greater than zero and at most 120")
        return value

    @field_validator("AI_MAX_RETRIES")
    def validate_ai_retries(cls, value):
        if not 0 <= value <= 2:
            raise ValueError("AI_MAX_RETRIES must be between zero and two")
        return value

    # WhatsApp Meta Cloud Direct / 360Dialog
    # STRICT SAFETY POLICY: WhatsApp remains hard-disabled until explicitly
    # enabled here AND the adapter code supports the channel. This flag is the
    # single source of truth for the WhatsApp kill-switch (Part 12 §24/§139).
    WHATSAPP_ENABLED: bool = False
    ENABLE_UNCALIBRATED_NO_SHOW: bool = False
    # Independent operator gate: credentials and per-channel flags never opt in
    # to live customer contact on their own.
    LIVE_EXTERNAL_ACTIONS_ENABLED: bool = False
    LOCAL_SIMULATION_ENABLED: bool = False
    LOCAL_SIMULATION_ORGANIZATION_ID: Optional[str] = None
    WHATSAPP_ACCESS_TOKEN: Optional[str] = None
    PHONE_NUMBER_ID: Optional[str] = None
    WABA_ID: Optional[str] = None
    WHATSAPP_VERIFY_TOKEN: str = "beetlelabs_webhook_secret_123"
    WHATSAPP_API_KEY: str = "wa-placeholder"
    DIALOG360_API_KEY: str = "d360_key_placeholder"
    DIALOG360_API_BASE: str = "https://waba.360dialog.io/v1"

    # ─── Channel Enablement (Part 12 — Communication Hub) ─────────────────────
    # Per-channel kill switches. A channel sends only when its provider is
    # configured AND the channel is enabled here. Channels not implemented yet
    # (VOICE, social) default to disabled.
    EMAIL_ENABLED: bool = True
    WEBCHAT_ENABLED: bool = True
    SMS_ENABLED: bool = False
    TELEGRAM_ENABLED: bool = True
    VOICE_ENABLED: bool = False
    INSTAGRAM_ENABLED: bool = False
    FACEBOOK_ENABLED: bool = False

    # ─── Follow-Up Hub Dispatch (Part 12) ─────────────────────────────────────
    # The scheduled follow-up dispatcher (follow_up.dispatch_due_executions) is
    # registered and scheduled but inert until this flag is turned on, so enabling
    # the beat schedule can never cause a surprise mass-send of queued rows.
    FOLLOWUP_HUB_DISPATCH_ENABLED: bool = False

    # ─── Pilot Mode & Adaptive Execution Governance (Sprint 1F §10) ──────────
    # Governs autonomous execution behavior.
    # Allowed: RECOMMEND_ONLY | APPROVED_AUTOMATION | FULL_GOVERNED_EXECUTION | DISABLED
    # RECOMMEND_ONLY: System recommends, human must execute.
    # APPROVED_AUTOMATION: System executes only whitelisted actions.
    PILOT_MODE: str = "RECOMMEND_ONLY"

    # Email SMTP (Brevo Free via SMTP / Generic SMTP)
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_USERNAME: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: Optional[str] = "noreply@wefylabs.com"
    EMAIL_FROM_ADDRESS: Optional[str] = None
    SMTP_FROM_NAME: str = "WefyLabs Real Estate"
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    SMTP_SECURITY: Optional[str] = "STARTTLS"

    # Razorpay Payments
    RAZORPAY_KEY_ID: str = "rzp_test_placeholder"
    RAZORPAY_KEY_SECRET: str = "secret_placeholder"
    RAZORPAY_WEBHOOK_SECRET: str = "whsec_placeholder"
    RAZORPAY_ENVIRONMENT: str = "test"  # "test" | "live"
    RAZORPAY_ACCOUNT_ID: Optional[str] = None
    PAYMENTS_EMERGENCY_PAUSE: bool = False

    # Object Storage Configuration (Phase 0 P0.3)
    STORAGE_BACKEND: str = "local"  # "local" | "s3" | "test"
    STORAGE_LOCAL_DIR: str = "storage_data"
    STORAGE_BUCKET_NAME: Optional[str] = None
    STORAGE_ENDPOINT_URL: Optional[str] = None
    STORAGE_REGION: str = "us-east-1"
    STORAGE_ACCESS_KEY_ID: Optional[str] = None
    STORAGE_SECRET_ACCESS_KEY: Optional[str] = None
    STORAGE_SIGNING_SECRET: Optional[str] = None
    ALLOW_LOCAL_STORAGE_IN_PROD: bool = False

    # Supabase Auth
    SUPABASE_URL: str = "https://placeholder.supabase.co"
    SUPABASE_JWT_SECRET: str = DEFAULT_SUPABASE_SECRET
    JWT_ACCEPTED_ALGORITHMS: Optional[str] = None
    JWT_ALGORITHM: Optional[str] = None
    JWT_AUDIENCE: Optional[str] = None
    JWT_ISSUER: Optional[str] = None

    # Google OAuth 2.0
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    GOOGLE_OAUTH_REDIRECT_URI: str = "http://localhost:3000/auth/callback"
    GOOGLE_REDIRECT_URI: Optional[str] = None

    # Security
    SECRET_KEY: str = DEFAULT_SECRET_KEY
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    WHATSAPP_APP_SECRET: Optional[str] = None
    # This is deliberately separate from tenant roles. Platform operations are
    # not a tenant capability and must fail closed until operators are named.
    SUPER_ADMIN_EMAILS: Annotated[List[str], NoDecode] = []

    # Knowledge & Local OCR
    KNOWLEDGE_STORAGE_PROVIDER: str = "local"
    KNOWLEDGE_STORAGE_ROOT: str = "./storage/knowledge"
    KNOWLEDGE_MAX_UPLOAD_MB: int = 50
    KNOWLEDGE_EMBEDDING_PROVIDER: str = "gemini"
    KNOWLEDGE_EMBEDDING_MODEL: str = "gemini-embedding-001"
    KNOWLEDGE_VECTOR_STORE_PROVIDER: str = "pgvector"
    KNOWLEDGE_OCR_PROVIDER: str = "tesseract"
    KNOWLEDGE_OCR_CONFIDENCE_THRESHOLD: float = 0.7
    KNOWLEDGE_RERANKER_PROVIDER: str = "score_boost"
    EMERGENCY_ALLOW_MOCK_OCR: bool = False

    # Observability & Alerting Destinations
    ALERT_SLACK_WEBHOOK_URL: Optional[str] = None
    ALERT_PAGERDUTY_ROUTING_KEY: Optional[str] = None
    ALERT_WEBHOOK_URL: Optional[str] = None

    # Database DDL Policy (ARCH-STARTUP-03)
    AUTO_CREATE_SCHEMA_ON_STARTUP: bool = False

    # CORS
    CORS_ORIGINS: Annotated[List[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://wefylabs.com",
        "https://app.wefylabs.com",
        "https://api.wefylabs.com",
        "https://*.wefylabs.com",
        "https://beetlelabs.ai",
        "https://*.beetlelabs.ai"
    ]

    @field_validator("DATABASE_URL", "DATABASE_DIRECT_URL", mode="before")
    def ensure_asyncpg_dialect(cls, v: str, info) -> str:
        if info.field_name == 'DATABASE_DIRECT_URL' and not v:
            return None
        normalized = normalize_database_url(v)
        database_connection_options(normalized)
        return normalized

    @field_validator('DB_SCHEMA')
    def validate_database_schema(cls, value):
        if value and not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', value):
            raise ValueError('DB_SCHEMA must be a simple SQL identifier')
        return value or None

    @field_validator("CORS_ORIGINS", "SUPER_ADMIN_EMAILS", mode="before")
    def parse_comma_separated_values(cls, v: Union[str, List[str]]) -> Union[List[str], str]:
        # These documented CSV fields must reach this validator before the
        # settings source attempts its default JSON decoding. JSON arrays and
        # direct lists remain supported; invalid JSON never becomes CSV.
        if isinstance(v, str):
            raw = v.strip()
            if raw.startswith(("[", "{")):
                try:
                    v = json.loads(raw)
                except json.JSONDecodeError:
                    raise ValueError("Expected a JSON array of strings") from None
            else:
                v = raw.split(",")
        if not isinstance(v, list) or any(not isinstance(item, str) for item in v):
            raise ValueError("Expected a list of strings")
        return [item.strip() for item in v if item.strip()]

    @field_validator("PILOT_MODE", mode="before")
    def validate_pilot_mode(cls, v: str) -> str:
        valid_modes = {"RECOMMEND_ONLY", "APPROVED_AUTOMATION", "FULL_GOVERNED_EXECUTION", "DISABLED"}
        val = str(v).strip().upper()
        if val not in valid_modes:
            raise ValueError(f"Invalid PILOT_MODE '{v}'. Must be one of: {sorted(valid_modes)}")
        return val

    @model_validator(mode="before")
    @classmethod
    def resolve_aliases_and_sanitize(cls, data: dict) -> dict:
        if not isinstance(data, dict):
            return data

        # 1. Resolve Google Client ID aliases & sanitize
        client_id = data.get("GOOGLE_CLIENT_ID")
        if not client_id or (isinstance(client_id, str) and "placeholder" in client_id.lower()):
            alias_id = (
                data.get("GOOGLE_OAUTH_CLIENT_ID")
                or data.get("GOOGLE_CLIENTID")
                or os.environ.get("GOOGLE_OAUTH_CLIENT_ID")
                or os.environ.get("GOOGLE_CLIENTID")
            )
            if alias_id:
                client_id = alias_id
        if not client_id:
            client_id = os.environ.get("GOOGLE_CLIENT_ID")

        if isinstance(client_id, str):
            client_id = client_id.strip().strip("'\"").strip()
            data["GOOGLE_CLIENT_ID"] = client_id

        # 2. Resolve Google Client Secret aliases & sanitize
        client_secret = data.get("GOOGLE_CLIENT_SECRET")
        if not client_secret or (isinstance(client_secret, str) and "placeholder" in client_secret.lower()):
            alias_secret = (
                data.get("GOOGLE_OAUTH_CLIENT_SECRET")
                or data.get("GOOGLE_OAUTH_SECRET")
                or data.get("GOOGLE_SECRET")
                or data.get("GOOGLE_CLIENT_SECRET_KEY")
                or os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET")
                or os.environ.get("GOOGLE_OAUTH_SECRET")
                or os.environ.get("GOOGLE_SECRET")
                or os.environ.get("GOOGLE_CLIENT_SECRET_KEY")
            )
            if alias_secret:
                client_secret = alias_secret
        if not client_secret:
            client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")

        if isinstance(client_secret, str):
            client_secret = client_secret.strip().strip("'\"").strip()
            data["GOOGLE_CLIENT_SECRET"] = client_secret

        # 3. Resolve Google OAuth Redirect URI aliases & sanitize
        redirect_uri = data.get("GOOGLE_OAUTH_REDIRECT_URI")
        if not redirect_uri:
            redirect_uri = (
                data.get("GOOGLE_REDIRECT_URI")
                or data.get("GOOGLE_CALLBACK_URL")
                or os.environ.get("GOOGLE_OAUTH_REDIRECT_URI")
                or os.environ.get("GOOGLE_REDIRECT_URI")
                or os.environ.get("GOOGLE_CALLBACK_URL")
            )
        if isinstance(redirect_uri, str):
            redirect_uri = redirect_uri.strip().strip("'\"").strip()
            data["GOOGLE_OAUTH_REDIRECT_URI"] = redirect_uri
            data["GOOGLE_REDIRECT_URI"] = redirect_uri

        return data

    @model_validator(mode="after")
    def validate_production_security(self) -> EnterpriseSettings:
        """
        Fail-fast check for production environments.
        Aborts execution if insecure secret keys, weak tokens, or fallback placeholders are used in prod/staging.
        """
        from app.infrastructure.security.recovery_profile import RECOVERY_PREVIEW, resolve_application_profile
        environment=self.ENV.strip().lower()
        profile=resolve_application_profile(environment,self.APPLICATION_PROFILE,
            live_external_actions=self.LIVE_EXTERNAL_ACTIONS_ENABLED)
        self.ENV=environment
        restricted_preview=profile==RECOVERY_PREVIEW
        is_prod = environment in ("production", "prod", "staging")

        def explicitly_configured(*names):
            return any(name in self.model_fields_set and bool(getattr(self,name)) for name in names)

        if is_prod:
            errors = []
            # 1. JWT & Encryption Secrets
            if self.SECRET_KEY in (DEFAULT_SECRET_KEY, "leadscore_super_secret_jwt_key_2026_change_in_prod") or len(self.SECRET_KEY) < 32:
                errors.append("SECRET_KEY must be a cryptographically random string with minimum 32 characters entropy!")
            if (len(self.SUPABASE_JWT_SECRET or '')<32 or self.SUPABASE_JWT_SECRET == DEFAULT_SUPABASE_SECRET
                or "placeholder" in (self.SUPABASE_JWT_SECRET or "").lower()):
                errors.append("SUPABASE_JWT_SECRET must be non-placeholder and at least 32 characters!")
            
            # 2. Database
            if not explicitly_configured('DATABASE_URL'):
                errors.append('DATABASE_URL must be explicitly configured in deployed environments.')
            if self.DATABASE_URL.startswith("sqlite"):
                errors.append("SQLite is not allowed in production! Configure PostgreSQL with pgvector.")

            # 2a. Database DDL Policy (ARCH-STARTUP-03 / Master Prompt 10 Section 6)
            if self.AUTO_CREATE_SCHEMA_ON_STARTUP:
                errors.append(
                    "AUTO_CREATE_SCHEMA_ON_STARTUP=True is strictly prohibited in production and staging environments! "
                    "Schema DDL must be managed authoritatively via Alembic migrations."
                )
            
            # Disabled model transports need no vendor credential merely to boot.
            # Runtime scoped budgets and current policy are still mandatory when enabled.
            if self.AI_EXTERNAL_GENERATION_ENABLED and self.LIVE_EXTERNAL_ACTIONS_ENABLED:
                selected_key={'gemini':self.GEMINI_API_KEY,'openai':self.OPENAI_API_KEY,
                    'anthropic':self.ANTHROPIC_API_KEY}.get(self.AI_PROVIDER)
                if (not selected_key or 'placeholder' in selected_key.lower()
                    or selected_key.startswith('mock-') or not (self.AI_MODEL or self.AI_PROVIDER=='gemini' and self.GEMINI_MODEL)):
                    errors.append('The selected enabled AI provider requires credentials and an explicit model!')

            # 4. WhatsApp Webhook Token
            known_dummy_tokens = {"beetlelabs_webhook_secret_123", "leadscore_webhook_secret_123", "placeholder", "wa-placeholder"}
            if ((not restricted_preview or explicitly_configured('WHATSAPP_VERIFY_TOKEN'))
                and (not self.WHATSAPP_VERIFY_TOKEN or self.WHATSAPP_VERIFY_TOKEN in known_dummy_tokens or len(self.WHATSAPP_VERIFY_TOKEN) < 32)):
                errors.append("WHATSAPP_VERIFY_TOKEN must be a secure, random secret with minimum 32 characters entropy!")
            
            # 5. Razorpay Production Credentials (if production environment)
            if (environment in ("production", "prod") and (not restricted_preview or explicitly_configured(
                'RAZORPAY_KEY_ID','RAZORPAY_KEY_SECRET','RAZORPAY_WEBHOOK_SECRET'))):
                # In production: must use live keys
                if self.RAZORPAY_KEY_ID.startswith("rzp_test_") or self.RAZORPAY_KEY_ID in ("rzp_test_placeholder", "rzp_test_dummy"):
                    errors.append("RAZORPAY_KEY_ID must use a production key (rzp_live_*) in production environment!")
                if self.RAZORPAY_KEY_SECRET in ("secret_placeholder", "placeholder") or not self.RAZORPAY_KEY_SECRET:
                    errors.append("RAZORPAY_KEY_SECRET cannot use placeholder in production environment!")
                if self.RAZORPAY_WEBHOOK_SECRET in ("whsec_placeholder", "placeholder") or len(self.RAZORPAY_WEBHOOK_SECRET) < 32:
                    errors.append("RAZORPAY_WEBHOOK_SECRET must be configured with minimum 32 characters in production!")

            # 5a. Razorpay — guard against live environment with test keys (any env)
            if self.RAZORPAY_ENVIRONMENT == "live":
                if restricted_preview:
                    errors.append("Live billing is unavailable in the Recovery preview profile!")
                if not self.RAZORPAY_KEY_ID.startswith("rzp_live_"):
                    errors.append("RAZORPAY_ENVIRONMENT is 'live' but RAZORPAY_KEY_ID does not use an 'rzp_live_*' key!")
                if self.ENV.lower() == "staging":
                    errors.append("RAZORPAY_ENVIRONMENT cannot be 'live' in a staging environment! Use 'test' mode for staging.")

            # 6. OCR Provider Safety
            if (environment in ("production", "prod") and not self.EMERGENCY_ALLOW_MOCK_OCR
                and (not restricted_preview or explicitly_configured('KNOWLEDGE_OCR_PROVIDER'))):
                if self.KNOWLEDGE_OCR_PROVIDER == "mock":
                    errors.append("KNOWLEDGE_OCR_PROVIDER cannot be 'mock' in production! Configure 'tesseract' or 'local'.")

            # 7. Google OAuth Client Configuration (Production)
            if (environment in ("production", "prod") and (not restricted_preview
                or explicitly_configured('GOOGLE_CLIENT_ID','GOOGLE_CLIENT_SECRET'))):
                if not self.GOOGLE_CLIENT_ID or "placeholder" in self.GOOGLE_CLIENT_ID.lower() or not self.GOOGLE_CLIENT_ID.endswith(".apps.googleusercontent.com"):
                    errors.append("GOOGLE_CLIENT_ID must be a valid Google OAuth Client ID ending with '.apps.googleusercontent.com' in production!")
                if not self.GOOGLE_CLIENT_SECRET or "placeholder" in self.GOOGLE_CLIENT_SECRET.lower():
                    errors.append("GOOGLE_CLIENT_SECRET cannot be a placeholder in production!")

            # 8. Durable Object Storage Safety (Phase 0 P0.3)
            if (environment in ("production", "prod") and not self.ALLOW_LOCAL_STORAGE_IN_PROD
                and (not restricted_preview or explicitly_configured('STORAGE_BACKEND'))):
                if self.STORAGE_BACKEND.lower() == "local":
                    errors.append("STORAGE_BACKEND cannot be 'local' in production! Ephemeral container filesystem will lose customer documents on redeploy. Configure 's3' (AWS S3/R2/MinIO) or set ALLOW_LOCAL_STORAGE_IN_PROD=true if persistent volume is attached.")

            if errors:
                error_msg = "\n".join(f" - [CRITICAL CONFIG ERROR] {e}" for e in errors)
                logger.critical(f"\n=========================================\nPROD CONFIG VALIDATION FAILED:\n{error_msg}\n=========================================")
                raise ValueError(f"Production environment configuration invalid:\n{error_msg}")

        return self

    model_config = SettingsConfigDict(
        env_file=(
            os.getenv("ENV_FILE")
            if os.getenv("ENV_FILE")
            else (
                str(REPO_ROOT / ".env"),
                str(API_DIR / ".env"),
                str(REPO_ROOT / ".env.local"),
                str(API_DIR / ".env.local"),
                ".env",
                "../.env"
            )
        ),
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
        case_sensitive=True,
        extra="ignore"
    )


def load_settings() -> EnterpriseSettings:
    try:
        return EnterpriseSettings()
    except Exception as e:
        fields=[]
        if isinstance(e,ValidationError):
            fields=['.'.join(str(part) for part in issue['loc']) or '<model>'
                for issue in e.errors(include_input=False,include_context=False)]
        logger.error('Configuration validation failed (%s); fields=%s',type(e).__name__,','.join(fields) or '<model>')
        raise RuntimeError('Application configuration validation failed; see sanitized field diagnostics') from None
