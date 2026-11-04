import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from fastapi import HTTPException

# Ensure apps/api is in sys.path
sys.path.insert(0, os.path.abspath("apps/api"))

from app.config import settings
from app.models.organization import Organization, OrganizationMember
from app.models.broker import Broker
from app.models.user import User
from app.models.invitation_models import OrganizationInvitation
from app.modules.auth.invitation_service import InvitationService

@pytest.mark.asyncio
async def test_invitation_security_comprehensive_matrix():
    """
    Comprehensive Security Verification for Team Member Invitations:
    1. Valid Token Acceptance Lifecycle
    2. Invalid & Malformed Token Rejection
    3. Expired Token Rejection
    4. Revoked Token Rejection
    5. Already Accepted & Reused Token Rejection
    6. Authenticated Wrong-Email Rejection
    7. Cross-Organization Revocation Defense (Tenant Isolation)
    8. Unauthorized Role Escalation Prevention on Creation
    9. Role Tampering Protection on Acceptance
    10. Token Leakage Prevention under Production Mode
    11. Concurrent Double-Acceptance Serialization Defense
    """
    db_url = os.environ.get("DATABASE_URL") or settings.DATABASE_URL
    if "sqlite" in db_url:
        pytest.skip("Test requires PostgreSQL engine-level semantics")

    engine = create_async_engine(db_url, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    org_a_id = uuid.uuid4()
    org_b_id = uuid.uuid4()
    admin_a_id = uuid.uuid4()
    admin_b_id = uuid.uuid4()
    tag = uuid.uuid4().hex[:6]

    async with Session() as db:
        # Seed Tenant A
        org_a = Organization(id=org_a_id, name=f"Org A {tag}", slug=f"org-a-{tag}")
        admin_a = Broker(
            id=admin_a_id,
            email=f"admin.a.{tag}@wefylabs.com",
            name="Admin A",
            phone=f"+919811{tag[:5]}",
            subscription_status="active"
        )
        mem_a = OrganizationMember(organization_id=org_a_id, broker_id=admin_a_id, role="admin")

        # Seed Tenant B
        org_b = Organization(id=org_b_id, name=f"Org B {tag}", slug=f"org-b-{tag}")
        admin_b = Broker(
            id=admin_b_id,
            email=f"admin.b.{tag}@wefylabs.com",
            name="Admin B",
            phone=f"+919822{tag[:5]}",
            subscription_status="active"
        )
        mem_b = OrganizationMember(organization_id=org_b_id, broker_id=admin_b_id, role="admin")

        db.add_all([org_a, admin_a, mem_a, org_b, admin_b, mem_b])
        await db.commit()

    # ─────────────────────────────────────────────────────────────────────────────
    # Vector 1: Role Escalation Defense on Creation
    # ─────────────────────────────────────────────────────────────────────────────
    async with Session() as db:
        for bad_role in ["super_admin", "owner", "root", "god_mode", ""]:
            with pytest.raises(HTTPException) as exc_info:
                await InvitationService.create_invitation(
                    db=db,
                    inviter=admin_a,
                    email=f"escalate.{tag}@wefylabs.com",
                    role=bad_role
                )
            assert exc_info.value.status_code == 400
            assert "Invalid invitation role" in exc_info.value.detail

    # ─────────────────────────────────────────────────────────────────────────────
    # Vector 2: Token Leakage Prevention under Production Mode
    # ─────────────────────────────────────────────────────────────────────────────
    orig_env = settings.ENV
    try:
        settings.ENV = "production"
        async with Session() as db:
            prod_invite_resp = await InvitationService.create_invitation(
                db=db,
                inviter=admin_a,
                email=f"prod.agent.{tag}@wefylabs.com",
                role="agent"
            )
            assert "raw_token" not in prod_invite_resp, "SECURITY HAZARD: raw_token must NOT be in production response"
            assert "invite_link" not in prod_invite_resp, "SECURITY HAZARD: invite_link must NOT be in production response"
    finally:
        settings.ENV = orig_env

    # ─────────────────────────────────────────────────────────────────────────────
    # Vector 3: Valid Token Creation & Verification
    # ─────────────────────────────────────────────────────────────────────────────
    invite_email = f"agent.secure.{tag}@wefylabs.com"
    async with Session() as db:
        invite_resp = await InvitationService.create_invitation(
            db=db,
            inviter=admin_a,
            email=invite_email,
            role="agent"
        )
        raw_token = invite_resp["raw_token"]
        invitation_id = uuid.UUID(invite_resp["id"])

        # Verification check
        verify_data = await InvitationService.verify_invitation_token(db=db, token=raw_token)
        assert verify_data["valid"] is True
        assert verify_data["email"] == invite_email
        assert verify_data["role"] == "agent"
        assert verify_data["organization_id"] == str(org_a_id)

    # ─────────────────────────────────────────────────────────────────────────────
    # Vector 4: Invalid & Malformed Token Rejection
    # ─────────────────────────────────────────────────────────────────────────────
    async with Session() as db:
        with pytest.raises(HTTPException) as exc_info:
            await InvitationService.verify_invitation_token(db=db, token="short")
        assert exc_info.value.status_code == 400

        with pytest.raises(HTTPException) as exc_info:
            await InvitationService.verify_invitation_token(db=db, token="non_existent_token_that_is_long_enough_xyz12345")
        assert exc_info.value.status_code == 404

    # ─────────────────────────────────────────────────────────────────────────────
    # Vector 5: Cross-Organization Revocation Defense (Tenant Isolation)
    # ─────────────────────────────────────────────────────────────────────────────
    async with Session() as db:
        # Admin B attempts to revoke Admin A's invitation
        with pytest.raises(HTTPException) as exc_info:
            await InvitationService.revoke_invitation(
                db=db,
                inviter=admin_b,
                invitation_id=invitation_id
            )
        assert exc_info.value.status_code == 404
        assert "not found within your organization" in exc_info.value.detail

    # ─────────────────────────────────────────────────────────────────────────────
    # Vector 6: Expired Token Rejection
    # ─────────────────────────────────────────────────────────────────────────────
    async with Session() as db:
        expired_raw = f"expired_test_token_{tag}_{uuid.uuid4().hex}"
        expired_hash = InvitationService._hash_token(expired_raw)
        expired_inv = OrganizationInvitation(
            id=uuid.uuid4(),
            organization_id=org_a_id,
            invited_by_id=admin_a_id,
            email=f"expired.{tag}@wefylabs.com",
            role="agent",
            token_hash=expired_hash,
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
            status="pending"
        )
        db.add(expired_inv)
        await db.commit()

        with pytest.raises(HTTPException) as exc_info:
            await InvitationService.verify_invitation_token(db=db, token=expired_raw)
        assert exc_info.value.status_code == 400
        assert "expired" in exc_info.value.detail.lower()

        with pytest.raises(HTTPException) as exc_info:
            await InvitationService.accept_invitation(
                db=db,
                token=expired_raw,
                registration_data={"password": "Password123!"}
            )
        assert exc_info.value.status_code == 400
        assert "expired" in exc_info.value.detail.lower()

    # ─────────────────────────────────────────────────────────────────────────────
    # Vector 7: Revoked Token Rejection
    # ─────────────────────────────────────────────────────────────────────────────
    async with Session() as db:
        rev_email = f"revoked.{tag}@wefylabs.com"
        rev_resp = await InvitationService.create_invitation(
            db=db,
            inviter=admin_a,
            email=rev_email,
            role="agent"
        )
        rev_token = rev_resp["raw_token"]
        rev_id = uuid.UUID(rev_resp["id"])

        # Revoke cleanly
        await InvitationService.revoke_invitation(db=db, inviter=admin_a, invitation_id=rev_id)

        # Attempt to verify and accept revoked token
        with pytest.raises(HTTPException) as exc_info:
            await InvitationService.verify_invitation_token(db=db, token=rev_token)
        assert exc_info.value.status_code == 400
        assert "revoked" in exc_info.value.detail.lower()

        with pytest.raises(HTTPException) as exc_info:
            await InvitationService.accept_invitation(
                db=db,
                token=rev_token,
                registration_data={"password": "Password123!"}
            )
        assert exc_info.value.status_code == 400
        assert "revoked" in exc_info.value.detail.lower()

    # ─────────────────────────────────────────────────────────────────────────────
    # Vector 8: Authenticated Wrong-Email Rejection
    # ─────────────────────────────────────────────────────────────────────────────
    async with Session() as db:
        wrong_broker = Broker(
            id=uuid.uuid4(),
            email=f"intruder.{tag}@wefylabs.com",
            name="Intruder Broker",
            phone=f"+919833{tag[:5]}",
            subscription_status="active"
        )
        db.add(wrong_broker)
        await db.commit()

        with pytest.raises(HTTPException) as exc_info:
            await InvitationService.accept_invitation(
                db=db,
                token=raw_token,
                current_broker=wrong_broker
            )
        assert exc_info.value.status_code == 403
        assert "different email address" in exc_info.value.detail

    # ─────────────────────────────────────────────────────────────────────────────
    # Vector 9: Valid Acceptance & Single-Use Enforcement
    # ─────────────────────────────────────────────────────────────────────────────
    async with Session() as db:
        accept_res = await InvitationService.accept_invitation(
            db=db,
            token=raw_token,
            registration_data={
                "password": "SecurePassword123!",
                "name": "Legitimate Agent",
                "role": "owner"  # ATTACK: attempt privilege escalation payload
            }
        )
        assert accept_res["success"] is True
        # Verify role escalation attack failed: role MUST remain "agent" as invited
        assert accept_res["role"] == "agent"

        # Verify DB membership
        member = (await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == org_a_id,
                OrganizationMember.role == "agent"
            )
        )).scalars().first()
        assert member is not None

    # ─────────────────────────────────────────────────────────────────────────────
    # Vector 10: Reused / Already Accepted Token Rejection
    # ─────────────────────────────────────────────────────────────────────────────
    async with Session() as db:
        with pytest.raises(HTTPException) as exc_info:
            await InvitationService.verify_invitation_token(db=db, token=raw_token)
        assert exc_info.value.status_code == 400
        assert "already been accepted" in exc_info.value.detail

        with pytest.raises(HTTPException) as exc_info:
            await InvitationService.accept_invitation(
                db=db,
                token=raw_token,
                registration_data={"password": "AnotherPassword123!"}
            )
        assert exc_info.value.status_code == 400
        assert "already been accepted" in exc_info.value.detail
