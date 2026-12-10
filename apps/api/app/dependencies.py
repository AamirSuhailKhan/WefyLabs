import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import AsyncGenerator, Optional
import logging

logger = logging.getLogger("beetlelabs.dependencies")
import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal, get_db
from app.models.broker import Broker
from app.models.organization import OrganizationMember

security = HTTPBearer()
optional_security = HTTPBearer(auto_error=False)


def _configured_jwt_algorithms() -> list[str]:
    """Return the explicitly accepted JWT algorithms.

    The current verifier uses a shared HMAC secret and therefore supports HS256
    only. RS256 must not be accepted until a separate public-key or JWKS
    verification path is implemented and tested.
    """
    raw = (
        getattr(settings, "JWT_ACCEPTED_ALGORITHMS", None)
        or getattr(settings, "JWT_ALGORITHM", None)
        or "HS256"
    )

    if isinstance(raw, str):
        algorithms = [
            algorithm.strip().upper()
            for algorithm in raw.split(",")
            if algorithm.strip()
        ]
    else:
        algorithms = [
            str(algorithm).strip().upper()
            for algorithm in raw
            if str(algorithm).strip()
        ]

    allowed_algorithms = {"HS256"}

    if not algorithms or any(
        algorithm not in allowed_algorithms for algorithm in algorithms
    ):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Authentication token algorithm is not safely configured. "
                "The current verifier supports HS256 only."
            ),
        )

    if settings.ENV in ("production", "prod", "staging") and len(algorithms) != 1:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Deployed environments must configure exactly one JWT "
                "verification algorithm."
            ),
        )

    return algorithms


def _jwt_decode_options() -> dict:
    options = {"verify_exp": True, "verify_iat": True}
    audience = getattr(settings, "JWT_AUDIENCE", None) or getattr(settings, "SUPABASE_JWT_AUDIENCE", None)
    options["verify_aud"] = bool(audience)
    return options


def _decode_auth_token(token: str) -> dict:
    accepted_algs = _configured_jwt_algorithms()
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    token_alg = header.get("alg")
    if token_alg not in accepted_algs:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    kwargs = {
        "key": settings.SUPABASE_JWT_SECRET,
        "algorithms": accepted_algs,
        "options": _jwt_decode_options(),
    }

    audience = getattr(settings, "JWT_AUDIENCE", None) or getattr(settings, "SUPABASE_JWT_AUDIENCE", None)
    issuer = getattr(settings, "JWT_ISSUER", None) or getattr(settings, "SUPABASE_JWT_ISSUER", None)
    if audience:
        kwargs["audience"] = audience
    if issuer:
        kwargs["issuer"] = issuer

    return jwt.decode(token, **kwargs)

# ─── Distributed Redis-backed rate limiter ─────────────────────────────────────
# Shared across all Kubernetes replicas via Redis atomic INCR+EXPIRE.
# Falls back to in-memory gracefully when Redis is unavailable.
from app.common.redis.rate_limiter import check_rate_limit, clear_rate_limits  # noqa: E402

SAFE_TENANT_ROLES = {"OWNER", "ADMIN", "MANAGER", "AGENT", "VIEWER"}


def _normalize_tenant_role(raw_role: object) -> str:
    """Return a safe tenant role.

    Missing/blank roles are treated as AGENT for backward compatibility.
    Unknown roles fail closed instead of silently becoming privileged.
    """
    if raw_role is None:
        return "AGENT"

    role = str(raw_role).strip().upper()
    if not role:
        return "AGENT"

    if role not in SAFE_TENANT_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "INVALID_ORGANIZATION_ROLE",
                "message": "The organization membership role is invalid.",
            },
        )

    return role


async def check_auth_rate_limit(request: Request) -> None:
    """Enforces distributed rate limiting for auth endpoints.

    Uses Redis-backed sliding window counter shared across all replicas.
    Falls back to in-memory automatically if Redis is unreachable.
    Configurable via AUTH_RATE_LIMIT_PER_MINUTE (default: 5 in prod, 100 in dev/test).
    """
    if settings.ENV in ("testing", "test"):
        return

    import os
    default_limit = 100 if settings.ENV in ("development", "dev") else 5
    limit = int(os.getenv("AUTH_RATE_LIMIT_PER_MINUTE", str(default_limit)))

    client_ip = request.client.host if request.client else "127.0.0.1"
    allowed = check_rate_limit(
        client_ip,
        prefix="rl:auth",
        limit=limit,
        window_seconds=60,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Maximum {limit} authentication requests per minute allowed.",
            headers={"Retry-After": "60"},
        )


async def get_current_broker(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> Broker:
    """
    Validates Supabase JWT from Authorization: Bearer <token> header.
    Verifies exp/iat claims and retrieves the verified Broker from DB.

    Security guarantees:
    - No mock bypass exists. Every request must carry a valid JWT.
    - Expired tokens always return 401.
    - Broker not in DB always returns 401 (not 404 — no info leak).
    - In development, JWT decoding falls back to HS256 only.
    """
    token = credentials.credentials
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = _decode_auth_token(token)
        sub_identifier: str = payload.get("email") or payload.get("sub")
        if not sub_identifier:
            raise credentials_exception
        token_jti = payload.get("jti")
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.PyJWTError:
        raise credentials_exception

    if token_jti:
        from app.modules.security.services.token_security import TokenSecurityService
        if await TokenSecurityService(db).is_token_revoked(str(token_jti)):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token has been revoked.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    # Query broker by email or UUID (Supabase sub can be either)
    try:
        broker_uuid = uuid.UUID(sub_identifier)
        stmt = select(Broker).where(Broker.id == broker_uuid)
    except (ValueError, AttributeError):
        stmt = select(Broker).where(Broker.email == sub_identifier)

    result = await db.execute(stmt)
    broker = result.scalars().first()

    if broker is None:
        # Return 401 not 404 — do not reveal whether the account exists
        raise credentials_exception

    if int(payload.get("auth_version", 0)) != int(getattr(broker, "auth_version", 0) or 0):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication session is no longer valid. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if broker.onboarding_status == "SUSPENDED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This broker account has been suspended."
        )

    return broker

async def get_optional_broker(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_security),
    db: AsyncSession = Depends(get_db)
) -> Optional[Broker]:
    """Return authenticated Broker only when no credentials are supplied or valid credentials exist.

    A supplied invalid/revoked/expired token must not silently become anonymous.
    That would let optional-auth routes treat a broken authenticated request as public.
    """
    if not credentials:
        return None
    return await get_current_broker(credentials=credentials, db=db)


async def require_super_admin(
    broker: Broker = Depends(get_current_broker),
) -> Broker:
    """Allow platform operations only for an explicit server-side allowlist.

    Tenant membership roles are intentionally insufficient here: a tenant owner
    must never become a platform operator merely by owning an organization.
    Empty configuration denies access, which is the safe launch default.
    """
    allowed_emails = {
        email.strip().casefold()
        for email in settings.SUPER_ADMIN_EMAILS
        if email and email.strip()
    }
    if not broker.email or broker.email.casefold() not in allowed_emails:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super-admin access is required.",
        )
    return broker


from contextvars import ContextVar

current_tenant_ctx: ContextVar[Optional["TenantContext"]] = ContextVar("current_tenant_ctx", default=None)


@dataclass(frozen=True)
class TenantContext:
    """A tenant selected from the authenticated principal's memberships or background task context."""

    organization_id: str
    broker_id: Optional[uuid.UUID] = None
    user_id: Optional[str] = None
    role: Optional[str] = None
    is_background: bool = False

    @classmethod
    def for_background_task(
        cls,
        organization_id: str,
        broker_id: Optional[uuid.UUID] = None
    ) -> "TenantContext":
        """Constructs a validated tenant context for background worker tasks."""
        if not organization_id:
            raise ValueError("organization_id is mandatory for background worker tenant context")
        ctx = cls(
            organization_id=str(organization_id),
            broker_id=broker_id,
            role="AGENT",
            is_background=True
        )
        current_tenant_ctx.set(ctx)
        return ctx

    @classmethod
    def for_system_operation(cls, organization_id: str) -> "TenantContext":
        """Constructs a tenant context for internal system operations."""
        ctx = cls(
            organization_id=str(organization_id),
            role="AGENT",
            is_background=True
        )
        current_tenant_ctx.set(ctx)
        return ctx


def get_ambient_tenant() -> Optional[TenantContext]:
    """Retrieve the ambient tenant context from contextvars if set."""
    return current_tenant_ctx.get()


def clear_ambient_tenant() -> None:
    """Clear the ambient tenant context from contextvars."""
    current_tenant_ctx.set(None)


async def _resolve_tenant_context(
    current_broker: Broker,
    db: AsyncSession,
    requested_organization_id: Optional[str],
) -> TenantContext:
    """Resolve tenant context server-side and validate any workspace selection."""
    result = await db.execute(
        select(OrganizationMember.organization_id, OrganizationMember.role).where(
            OrganizationMember.broker_id == current_broker.id
        )
    )

    memberships: dict[str, str] = {}
    for org_id, role in result.all():
        memberships[str(org_id)] = _normalize_tenant_role(role)

    organization_ids = list(memberships.keys())

    if not organization_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ORGANIZATION_MEMBERSHIP_REQUIRED",
                "message": "No organization membership is available for this account.",
            },
        )

    if requested_organization_id:
        try:
            selected_organization_id = str(uuid.UUID(requested_organization_id))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_ORGANIZATION_CONTEXT",
                    "message": "The organization context must be a valid UUID.",
                },
            ) from exc

        if selected_organization_id not in memberships:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "ORGANIZATION_ACCESS_DENIED",
                    "message": "You do not belong to the selected organization.",
                },
            )

        ctx = TenantContext(
            organization_id=selected_organization_id,
            broker_id=current_broker.id,
            user_id=str(current_broker.id),
            role=memberships[selected_organization_id],
        )
        current_tenant_ctx.set(ctx)
        return ctx

    if len(organization_ids) != 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ORGANIZATION_CONTEXT_REQUIRED",
                "message": "Select an organization before accessing this resource.",
            },
        )

    selected_org_id = organization_ids[0]
    ctx = TenantContext(
        organization_id=selected_org_id,
        broker_id=current_broker.id,
        user_id=str(current_broker.id),
        role=memberships[selected_org_id],
    )
    current_tenant_ctx.set(ctx)
    return ctx


async def get_current_tenant(
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db),
    requested_organization_id: Optional[str] = Header(
        default=None, alias="X-WefyLabs-Organization-Id"
    ),
) -> TenantContext:
    """Resolve tenant context server-side and validate any workspace selection.

    Security rule:
    - Client headers select only among server-side memberships.
    - Missing membership is forbidden.
    - Multiple memberships require explicit selection.
    - Role never defaults to ADMIN.
    """
    return await _resolve_tenant_context(
        current_broker=current_broker,
        db=db,
        requested_organization_id=requested_organization_id,
    )


async def get_optional_tenant(
    current_broker: Optional[Broker] = Depends(get_optional_broker),
    db: AsyncSession = Depends(get_db),
    requested_organization_id: Optional[str] = Header(
        default=None, alias="X-WefyLabs-Organization-Id"
    ),
) -> Optional[TenantContext]:
    """Resolve optional tenant context.

    No credentials -> None.
    Valid credentials + invalid/missing tenant selection -> fail closed.
    """
    if not current_broker:
        return None

    return await _resolve_tenant_context(
        current_broker=current_broker,
        db=db,
        requested_organization_id=requested_organization_id,
    )


async def require_active_subscription(
    broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
) -> Broker:
    """
    Enforces active subscription or non-expired trial.
    Returns HTTP 403 with code TRIAL_EXPIRED or SUBSCRIPTION_INACTIVE if restricted.
    """
    if broker.subscription_status == "active":
        return broker

    now = datetime.now(timezone.utc)
    trial_end = broker.trial_ends_at
    if trial_end and trial_end.tzinfo is None:
        trial_end = trial_end.replace(tzinfo=timezone.utc)

    if broker.subscription_status == "trial":
        if trial_end and now > trial_end:
            broker.subscription_status = "expired"
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "TRIAL_EXPIRED",
                    "message": "Your 7-day trial has expired. Please upgrade your subscription to continue."
                }
            )
        return broker

    if broker.subscription_status == "expired":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "TRIAL_EXPIRED",
                "message": "Your trial has expired. Please upgrade your subscription to continue."
            }
        )

    if broker.subscription_status == "cancelled":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "SUBSCRIPTION_INACTIVE",
                "message": "Your subscription is cancelled. Please renew to continue."
            }
        )

    return broker
