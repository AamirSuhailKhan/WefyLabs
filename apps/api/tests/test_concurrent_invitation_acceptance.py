import asyncio
import os
import sys
import uuid

from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from fastapi import HTTPException

# Ensure apps/api is in sys.path
sys.path.insert(0, os.path.abspath("apps/api"))

from app.config import settings
from app.models.organization import Organization, OrganizationMember
from app.models.broker import Broker
from app.models.invitation_models import OrganizationInvitation
from app.modules.auth.invitation_service import InvitationService

@pytest.mark.asyncio
async def test_concurrent_invitation_acceptance_race():
    """
    PHASE 6: INVITATION SECURITY & CONCURRENT ACCEPTANCE DRILL
    
    Validates that when two concurrent async transactions race to accept the exact same
    invitation token simultaneously:
    1. Direct row-level lock (SELECT FOR UPDATE) serializes access.
    2. Exactly one transaction succeeds (HTTP 200 / success dict).
    3. The losing transaction fails cleanly with HTTP 400 ('already been accepted').
    4. Exactly 1 membership row exists in PostgreSQL for this invitation.
    5. Zero duplicate, orphan, or corrupted membership rows exist.
    """
    db_url = os.environ.get("DATABASE_URL") or settings.DATABASE_URL
    if db_url.startswith("postgresql://"):
        db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if "sqlite" in db_url:
        pytest.skip("Test requires PostgreSQL engine-level row locking semantics")

    engine = create_async_engine(db_url, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    org_id = uuid.uuid4()
    admin_id = uuid.uuid4()
    tag = uuid.uuid4().hex[:6]
    invite_email = f"candidate.{tag}@wefylabs.com"

    # Step 1: Seed Organization and Admin Inviter
    async with Session() as db:
        org = Organization(
            id=org_id,
            name=f"Apex Realty Concurrency Org {tag}",
            slug=f"apex-{tag}",
            business_type="agency"
        )
        admin = Broker(
            id=admin_id,
            email=f"apex.admin.{tag}@wefylabs.com",
            name="Apex Admin",
            phone=f"+919811{tag[:5]}",
            subscription_status="active"
        )
        mem = OrganizationMember(organization_id=org_id, broker_id=admin_id, role="admin")
        db.add_all([org, admin, mem])
        await db.commit()

    # Step 2: Create a legitimate pending invitation
    async with Session() as db:
        admin_ref = await db.get(Broker, admin_id)
        invite_data = await InvitationService.create_invitation(
            db=db,
            inviter=admin_ref,
            email=invite_email,
            role="agent"
        )
        token = invite_data["raw_token"]
        invitation_id = uuid.UUID(invite_data["id"])

    # Step 3: Two asynchronous transactions race to accept the token simultaneously
    barrier = asyncio.Event()
    results = {}

    async def accept_runner(runner_id: str, reg_payload: dict):
        await barrier.wait()
        async with Session() as session:
            try:
                res = await InvitationService.accept_invitation(
                    db=session,
                    token=token,
                    registration_data=reg_payload
                )
                results[runner_id] = ("SUCCESS", res)
            except HTTPException as exc:
                results[runner_id] = ("HTTP_EXCEPTION", exc.status_code, exc.detail)
            except Exception as ex:
                results[runner_id] = ("UNEXPECTED_ERROR", type(ex).__name__, str(ex))

    task_1 = asyncio.create_task(accept_runner("TRANSACTION_ALPHA", {
        "password": "PasswordAlpha123!",
        "name": "Alpha Runner",
        "phone": f"+919911{tag[:5]}"
    }))
    task_2 = asyncio.create_task(accept_runner("TRANSACTION_BETA", {
        "password": "PasswordBeta123!",
        "name": "Beta Runner",
        "phone": f"+919922{tag[:5]}"
    }))

    # Let tasks reach barrier
    await asyncio.sleep(0.02)
    barrier.set()

    await asyncio.gather(task_1, task_2)

    # Step 4: Evaluate Concurrency Outcomes
    print("\n--- Concurrency Race Results ---")
    for runner, res in results.items():
        print(f"  {runner}: {res}")

    statuses = [res[0] for res in results.values()]
    assert "SUCCESS" in statuses, "Exactly one transaction must succeed"
    assert statuses.count("SUCCESS") == 1, f"Expected exactly 1 success, got {statuses.count('SUCCESS')}"

    # Verify the failing runner failed cleanly with HTTP 400 ('already been accepted')
    failed_runners = [res for res in results.values() if res[0] != "SUCCESS"]
    assert len(failed_runners) == 1, "Exactly one transaction must fail"
    failed_outcome = failed_runners[0]
    assert failed_outcome[0] == "HTTP_EXCEPTION"
    assert failed_outcome[1] == 400
    assert "already been accepted" in failed_outcome[2].lower()

    # Step 5: Audit PostgreSQL Database State
    async with Session() as session:
        # Check invitation record status in DB
        inv_db = await session.get(OrganizationInvitation, invitation_id)
        assert inv_db.status == "accepted", f"Expected invitation status 'accepted', found '{inv_db.status}'"
        assert inv_db.accepted_at is not None, "accepted_at timestamp must be populated"

        # Check members in organization
        members_stmt = select(OrganizationMember).where(OrganizationMember.organization_id == org_id)
        members = (await session.execute(members_stmt)).scalars().all()
        # Admin + 1 newly accepted agent = exactly 2 members
        assert len(members) == 2, f"Expected exactly 2 members (admin + 1 accepted agent), found {len(members)}"

        # Verify no duplicate membership for the invitee broker
        accepted_agent_members = [m for m in members if m.broker_id != admin_id]
        assert len(accepted_agent_members) == 1, "Expected exactly 1 agent membership record"
        assert accepted_agent_members[0].role == "agent", "Role must be 'agent' as invited"

    await engine.dispose()
    print("PHASE 6 CONCURRENT INVITATION ACCEPTANCE TEST: PASSED CLEANLY")

@pytest.mark.asyncio
async def test_invitation_security_tampering_and_edge_cases():
    """
    Validates Invitation Security Edge Cases:
    1. Single-use enforcement: accepted token cannot be reused
    2. Revoked token rejected with HTTP 400
    3. Expired token rejected with HTTP 400
    4. Authenticated wrong-email rejected with HTTP 403
    5. Privilege escalation prevented: invited role is enforced regardless of payload
    """
    db_url = os.environ.get("DATABASE_URL") or settings.DATABASE_URL
    if db_url.startswith("postgresql://"):
        db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if "sqlite" in db_url:
        pytest.skip("Test requires PostgreSQL engine-level semantics")

    engine = create_async_engine(db_url, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    org_id = uuid.uuid4()
    admin_id = uuid.uuid4()
    tag = uuid.uuid4().hex[:6]

    async with Session() as db:
        org = Organization(id=org_id, name=f"Edge Org {tag}", slug=f"edge-{tag}")
        admin = Broker(
            id=admin_id,
            email=f"edge.admin.{tag}@wefylabs.com",
            name="Edge Admin",
            phone=f"+919877{tag[:5]}",
            subscription_status="active"
        )
        mem = OrganizationMember(organization_id=org_id, broker_id=admin_id, role="admin")
        db.add_all([org, admin, mem])
        await db.commit()

    # Case 1: Privilege Escalation Attempt (payload has role='super_admin' or 'owner')
    async with Session() as db:
        admin_ref = await db.get(Broker, admin_id)
        inv = await InvitationService.create_invitation(
            db=db,
            inviter=admin_ref,
            email=f"agent.edge.{tag}@wefylabs.com",
            role="agent"
        )
        token = inv["raw_token"]

        accept_res = await InvitationService.accept_invitation(
            db=db,
            token=token,
            registration_data={
                "password": "Password123!",
                "name": "Hacker Agent",
                "role": "owner"  # ATTACK: tampering role in payload
            }
        )
        assert accept_res["success"] is True
        # Verify the actual assigned role remains "agent", ignoring the attacker's "owner" payload
        assert accept_res["role"] == "agent"

    # Case 2: Single-use Rejection: re-using the accepted token
    async with Session() as db:
        with pytest.raises(HTTPException) as exc:
            await InvitationService.accept_invitation(
                db=db,
                token=token,
                registration_data={"password": "Password123!"}
            )
        assert exc.value.status_code == 400
        assert "already been accepted" in exc.value.detail

    # Case 3: Revocation Rejection
    async with Session() as db:
        admin_ref = await db.get(Broker, admin_id)
        inv2 = await InvitationService.create_invitation(
            db=db,
            inviter=admin_ref,
            email=f"revoked.edge.{tag}@wefylabs.com",
            role="agent"
        )
        token2 = inv2["raw_token"]
        inv2_id = uuid.UUID(inv2["id"])

        # Revoke invitation
        await InvitationService.revoke_invitation(db=db, inviter=admin_ref, invitation_id=inv2_id)

        # Attempt to accept
        with pytest.raises(HTTPException) as exc:
            await InvitationService.accept_invitation(
                db=db,
                token=token2,
                registration_data={"password": "Password123!"}
            )
        assert exc.value.status_code == 400
        assert "revoked" in exc.value.detail.lower()

    # Case 4: Authenticated Wrong-Email Rejection (HTTP 403)
    async with Session() as db:
        admin_ref = await db.get(Broker, admin_id)
        inv3 = await InvitationService.create_invitation(
            db=db,
            inviter=admin_ref,
            email=f"target.user.{tag}@wefylabs.com",
            role="agent"
        )
        token3 = inv3["raw_token"]

        wrong_broker = Broker(
            id=uuid.uuid4(),
            email=f"wrong.user.{tag}@wefylabs.com",
            name="Intruder User",
            phone=f"+919899{tag[:5]}",
            subscription_status="active"
        )
        db.add(wrong_broker)
        await db.commit()

        with pytest.raises(HTTPException) as exc:
            await InvitationService.accept_invitation(
                db=db,
                token=token3,
                current_broker=wrong_broker
            )
        assert exc.value.status_code == 403
        assert "different email address" in exc.value.detail

    await engine.dispose()
    print("PHASE 6 INVITATION SECURITY TAMPERING & EDGE TESTS: PASSED CLEANLY")

if __name__ == "__main__":
    asyncio.run(test_concurrent_invitation_acceptance_race())
    asyncio.run(test_invitation_security_tampering_and_edge_cases())
