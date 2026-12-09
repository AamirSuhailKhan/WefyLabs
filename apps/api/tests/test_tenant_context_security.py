import uuid

import pytest
from fastapi import HTTPException, status

from app.dependencies import _normalize_tenant_role, TenantContext


def test_missing_tenant_role_defaults_to_agent_not_admin():
    assert _normalize_tenant_role(None) == "AGENT"
    assert _normalize_tenant_role("") == "AGENT"
    assert _normalize_tenant_role("   ") == "AGENT"


def test_valid_tenant_roles_are_normalized():
    assert _normalize_tenant_role("owner") == "OWNER"
    assert _normalize_tenant_role("admin") == "ADMIN"
    assert _normalize_tenant_role("manager") == "MANAGER"
    assert _normalize_tenant_role("agent") == "AGENT"
    assert _normalize_tenant_role("viewer") == "VIEWER"


def test_unknown_tenant_role_fails_closed():
    with pytest.raises(HTTPException) as exc:
        _normalize_tenant_role("super_root")

    assert exc.value.status_code == status.HTTP_403_FORBIDDEN
    assert exc.value.detail["code"] == "INVALID_ORGANIZATION_ROLE"


def test_background_tenant_context_never_defaults_to_admin():
    org_id = str(uuid.uuid4())
    ctx = TenantContext.for_background_task(organization_id=org_id)

    assert ctx.organization_id == org_id
    assert ctx.role == "AGENT"
    assert ctx.is_background is True


def test_system_tenant_context_never_defaults_to_admin():
    org_id = str(uuid.uuid4())
    ctx = TenantContext.for_system_operation(organization_id=org_id)

    assert ctx.organization_id == org_id
    assert ctx.role == "AGENT"
    assert ctx.is_background is True
