"""
WefyLabs Canonical Entitlement Engine & Pre-Action Authorization Service
========================================================================
Authoritative server-side entitlement evaluation and consumption:
- Deterministic, fail-closed enforcement outside the LLM.
- Multi-tenant isolated via organization_id.
- Evaluates Subscription lifecycle (ACTIVE, TRIALING, PAST_DUE with grace, CANCELLED, EXPIRED).
- Supports boolean capabilities, integer limits, unlimited quotas, and overage policies.
- Append-only consumption and pre-action reservation/commit tracking.
"""
from __future__ import annotations

import uuid
import hashlib
import json
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from dataclasses import dataclass

from sqlalchemy import select, and_, or_, func, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.billing_models import (
    Subscription as CanonicalSubscription,
    Plan,
    PlanVersion,
    EntitlementGrant,
    EntitlementConsumption,
    EntitlementReservation,
    BillingPeriod,
    BillingPeriodStatus,
    EntitlementType,
    LimitEnforcementPolicy,
)


def _to_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Ensures datetime has UTC tzinfo even if SQLite/driver stripped it."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class EntitlementExceededError(Exception):
    """Raised when an action exceeds the authorized entitlement quota under a HARD_LIMIT policy."""
    def __init__(self, key: str, requested: int, limit: Optional[int], current: int, reason: str):
        self.key = key
        self.requested = requested
        self.limit = limit
        self.current = current
        self.reason = reason
        super().__init__(f"Entitlement '{key}' exceeded: current={current}, limit={limit}, requested={requested}. Reason: {reason}")


class SubscriptionInactiveError(Exception):
    """Raised when an organization attempts paid actions without an active or grace subscription."""
    pass


@dataclass
class EntitlementCheckResult:
    allowed: bool
    entitlement_key: str
    current_usage: int
    limit_value: Optional[int]
    remaining: Optional[int]
    policy: str
    reason: Optional[str] = None
    subscription_status: str = "NONE"
    replayed: bool = False
    reserved_usage: int = 0


@dataclass(frozen=True)
class QuotaReservationResult:
    id: uuid.UUID
    organization_id: uuid.UUID
    entitlement_key: str
    quantity: int
    status: str
    expires_at: datetime
    billing_period_id: Optional[uuid.UUID]
    actual_quantity: Optional[int] = None
    replayed: bool = False
    newly_submitted: bool = False


class EntitlementService:
    """
    Central entitlement and quota enforcement service.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_active_subscription(self, organization_id: uuid.UUID) -> Optional[CanonicalSubscription]:
        """
        Resolves current subscription for the organization.
        """
        stmt = (
            select(CanonicalSubscription)
            .where(CanonicalSubscription.organization_id == organization_id)
            .options(
                selectinload(CanonicalSubscription.plan_version).selectinload(PlanVersion.entitlements)
            )
            .order_by(CanonicalSubscription.created_at.desc())
            .execution_options(populate_existing=True)
        )
        return (await self.db.execute(stmt)).scalars().first()

    async def get_current_billing_period(
        self,
        organization_id: uuid.UUID,
        subscription_id: uuid.UUID
    ) -> Optional[BillingPeriod]:
        """
        Resolves open billing period for the organization.
        """
        now = datetime.now(timezone.utc)
        stmt = (
            select(BillingPeriod)
            .where(
                and_(
                    BillingPeriod.organization_id == organization_id,
                    BillingPeriod.subscription_id == subscription_id,
                    BillingPeriod.period_start <= now,
                    BillingPeriod.period_end > now,
                    BillingPeriod.status == BillingPeriodStatus.OPEN.value,
                )
            )
        )
        periods = (await self.db.execute(stmt.limit(2))).scalars().all()
        # Missing, closed, stale or overlapping periods cannot silently reset
        # billable usage into an arbitrary ledger window.
        return periods[0] if len(periods) == 1 else None

    async def check_entitlement(
        self,
        organization_id: uuid.UUID,
        entitlement_key: str,
        requested_quantity: int = 1
    ) -> EntitlementCheckResult:
        """
        Deterministic, server-side entitlement check.
        Returns EntitlementCheckResult detailing if allowed, limits, and reasons.
        """
        if type(requested_quantity) is not int or requested_quantity < 0:
            raise ValueError('Requested entitlement quantity must be a nonnegative integer.')
        now = datetime.now(timezone.utc)
        sub = await self.get_active_subscription(organization_id)

        # 1. Check custom overrides / direct grants first
        stmt_grant = (
            select(EntitlementGrant)
            .where(
                and_(
                    EntitlementGrant.organization_id == organization_id,
                    EntitlementGrant.entitlement_key == entitlement_key,
                    EntitlementGrant.is_active == True,
                    EntitlementGrant.valid_from <= now,
                )
            )
            .order_by(EntitlementGrant.created_at.desc())
            .execution_options(populate_existing=True)
        )
        grant = (await self.db.execute(stmt_grant)).scalars().first()
        if grant:
            valid_to_utc = _to_utc(grant.valid_to)
            if valid_to_utc and valid_to_utc < now:
                grant = None

        # 2. If no subscription and no override grant, fail closed
        if not sub and not grant:
            return EntitlementCheckResult(
                allowed=False,
                entitlement_key=entitlement_key,
                current_usage=0,
                limit_value=0,
                remaining=0,
                policy=LimitEnforcementPolicy.HARD_LIMIT.value,
                reason="No active subscription found for organization.",
                subscription_status="NONE"
            )

        sub_status = sub.status if sub else "OVERRIDE"

        def inactive(reason):
            return EntitlementCheckResult(allowed=False,entitlement_key=entitlement_key,
                current_usage=0,limit_value=0,remaining=0,policy=LimitEnforcementPolicy.HARD_LIMIT.value,
                reason=reason,subscription_status=sub_status)

        # 3. Check Subscription Lifecycle & Grace Period
        if sub:
            if sub.status not in {'ACTIVE','TRIALING','PAST_DUE','CANCEL_AT_PERIOD_END'}:
                return inactive(f'Subscription is not in an eligible lifecycle state ({sub.status}).')
            period_start,period_end=_to_utc(sub.current_period_start),_to_utc(sub.current_period_end)
            if not period_start or not period_end or period_end <= period_start or period_start > now:
                return inactive('Subscription period is invalid or has not started.')
            grace_end=_to_utc(sub.grace_ends_at)
            valid_grace=sub.status == 'PAST_DUE' and grace_end is not None and grace_end > now
            if period_end <= now and not valid_grace:
                return inactive('Subscription period has ended; recorded renewal is required.')
            if sub.status == 'TRIALING':
                trial_end=_to_utc(sub.trial_ends_at)
                if trial_end is None or trial_end <= now:
                    return inactive('Trial has ended or its expiry is not recorded.')
            if sub.status == 'PAST_DUE' and not valid_grace:
                return inactive('Subscription past due and grace period expired.')

        # 4. Resolve limit & policy
        limit_val: Optional[int] = None
        policy: str = LimitEnforcementPolicy.HARD_LIMIT.value

        if grant:
            if grant.boolean_value is not None:
                return EntitlementCheckResult(
                    allowed=grant.boolean_value,
                    entitlement_key=entitlement_key,
                    current_usage=0,
                    limit_value=None,
                    remaining=None,
                    policy=LimitEnforcementPolicy.HARD_LIMIT.value,
                    reason="Granted via custom organization override.",
                    subscription_status=sub_status
                )
            limit_val = grant.limit_value
        elif sub and sub.plan_version:
            matching_ent = next(
                (e for e in sub.plan_version.entitlements if e.entitlement_key == entitlement_key),
                None
            )
            if not matching_ent:
                return EntitlementCheckResult(
                    allowed=False,
                    entitlement_key=entitlement_key,
                    current_usage=0,
                    limit_value=0,
                    remaining=0,
                    policy=LimitEnforcementPolicy.HARD_LIMIT.value,
                    reason=f"Feature '{entitlement_key}' not included in plan {sub.plan_version.plan_id}.",
                    subscription_status=sub_status
                )

            if matching_ent.entitlement_type == EntitlementType.BOOLEAN.value:
                return EntitlementCheckResult(
                    allowed=bool(matching_ent.boolean_value),
                    entitlement_key=entitlement_key,
                    current_usage=0,
                    limit_value=None,
                    remaining=None,
                    policy=matching_ent.enforcement_policy,
                    reason=None if matching_ent.boolean_value else "Feature disabled in plan.",
                    subscription_status=sub_status
                )

            if matching_ent.entitlement_type == EntitlementType.UNLIMITED.value or matching_ent.limit_value is None:
                return EntitlementCheckResult(
                    allowed=True,
                    entitlement_key=entitlement_key,
                    current_usage=0,
                    limit_value=None,
                    remaining=None,
                    policy=LimitEnforcementPolicy.UNLIMITED.value,
                    reason=None,
                    subscription_status=sub_status
                )

            limit_val = matching_ent.limit_value
            policy = matching_ent.enforcement_policy

        # 5. Calculate current usage in period
        current_period = await self.get_current_billing_period(organization_id, sub.id) if sub else None
        if sub and current_period is None:
            return inactive('Exactly one current open billing period is required for metered usage.')
        period_id = current_period.id if current_period else None

        usage_stmt = select(func.coalesce(func.sum(EntitlementConsumption.quantity), 0)).where(
            and_(
                EntitlementConsumption.organization_id == organization_id,
                EntitlementConsumption.entitlement_key == entitlement_key,
            )
        )
        if period_id:
            usage_stmt = usage_stmt.where(EntitlementConsumption.billing_period_id == period_id)

        current_usage = int((await self.db.execute(usage_stmt)).scalar() or 0)
        held_stmt=select(func.coalesce(func.sum(EntitlementReservation.quantity),0)).where(
            EntitlementReservation.organization_id==organization_id,
            EntitlementReservation.entitlement_key==entitlement_key,
            or_(EntitlementReservation.status.in_(['SUBMITTED','UNKNOWN']),
                and_(EntitlementReservation.status=='RESERVED',EntitlementReservation.expires_at>now)))
        if period_id:
            held_stmt=held_stmt.where(EntitlementReservation.billing_period_id==period_id)
        reserved_usage=int((await self.db.execute(held_stmt)).scalar() or 0)
        pressure=current_usage+reserved_usage
        remaining = max(0, limit_val - pressure) if limit_val is not None else None

        if limit_val is not None and (pressure + requested_quantity) > limit_val:
            if policy == LimitEnforcementPolicy.HARD_LIMIT.value:
                return EntitlementCheckResult(
                    allowed=False,
                    entitlement_key=entitlement_key,
                    current_usage=current_usage,
                    reserved_usage=reserved_usage,
                    limit_value=limit_val,
                    remaining=remaining,
                    policy=policy,
                    reason=f"Quota of {limit_val} reached for {entitlement_key} (current: {current_usage}).",
                    subscription_status=sub_status
                )
            elif policy in (LimitEnforcementPolicy.SOFT_LIMIT.value, LimitEnforcementPolicy.OVERAGE.value):
                # Allowed with warning / overage charge
                return EntitlementCheckResult(
                    allowed=True,
                    entitlement_key=entitlement_key,
                    current_usage=current_usage,
                    reserved_usage=reserved_usage,
                    limit_value=limit_val,
                    remaining=0,
                    policy=policy,
                    reason="Soft limit / overage policy active.",
                    subscription_status=sub_status
                )

        return EntitlementCheckResult(
            allowed=True,
            entitlement_key=entitlement_key,
            current_usage=current_usage,
            reserved_usage=reserved_usage,
            limit_value=limit_val,
            remaining=remaining,
            policy=policy,
            reason=None,
            subscription_status=sub_status
        )

    async def consume_entitlement(
        self,
        organization_id: uuid.UUID,
        entitlement_key: str,
        quantity: int = 1,
        action_reference: Optional[str] = None
    ) -> EntitlementCheckResult:
        """
        Verifies entitlement and writes consumption record atomically.
        Raises EntitlementExceededError if hard limit violated.
        """
        if type(quantity) is not int or quantity <= 0:
            raise ValueError('Consumed entitlement quantity must be a positive integer.')
        organization_id=uuid.UUID(str(organization_id))
        if not entitlement_key or len(entitlement_key)>100:
            raise ValueError('A valid entitlement key is required.')
        if action_reference is not None and (not isinstance(action_reference,str) or not action_reference.strip() or len(action_reference)>255):
            raise ValueError('Action reference must contain1through255characters.')
        # PostgreSQL transaction locks serialize the check/write gap across
        # independent API/worker processes, including direct grants without a
        # subscription row. The lock is released only by commit/rollback. A hash
        # collision can merely serialize two organizations; reads remain scoped.
        await self._lock_organization(organization_id)
        if action_reference is not None:
            existing=(await self.db.execute(select(EntitlementConsumption).where(
                EntitlementConsumption.organization_id == organization_id,
                EntitlementConsumption.entitlement_key == entitlement_key,
                EntitlementConsumption.action_reference == action_reference).limit(2))).scalars().all()
            if len(existing)>1:
                raise ValueError('Historical duplicate action consumption requires reconciliation.')
            if existing:
                if existing[0].quantity != quantity:
                    raise ValueError('Action reference is bound to another quantity.')
                replay=await self.check_entitlement(organization_id,entitlement_key,requested_quantity=0)
                replay.replayed=True
                await self.db.commit()
                return replay
            reserved=await self.db.scalar(select(EntitlementReservation.id).where(
                EntitlementReservation.organization_id==organization_id,
                EntitlementReservation.entitlement_key==entitlement_key,
                EntitlementReservation.action_reference==action_reference))
            if reserved is not None:
                raise ValueError('Action reference is bound to a reservation; settle that record.')
        check = await self.check_entitlement(organization_id, entitlement_key, requested_quantity=quantity)
        if not check.allowed:
            raise EntitlementExceededError(
                key=entitlement_key,
                requested=quantity,
                limit=check.limit_value,
                current=check.current_usage,
                reason=check.reason or "Quota exceeded."
            )

        sub = await self.get_active_subscription(organization_id)
        current_period = await self.get_current_billing_period(organization_id, sub.id) if sub else None

        consumption = EntitlementConsumption(
            organization_id=organization_id,
            entitlement_key=entitlement_key,
            billing_period_id=current_period.id if current_period else None,
            quantity=quantity,
            action_reference=action_reference,
            consumed_at=datetime.now(timezone.utc),
        )
        self.db.add(consumption)
        await self.db.commit()

        # Recalculate remaining
        new_usage = check.current_usage + quantity
        new_remaining = max(0, check.limit_value - new_usage) if check.limit_value is not None else None
        return EntitlementCheckResult(
            allowed=True,
            entitlement_key=entitlement_key,
            current_usage=new_usage,
            limit_value=check.limit_value,
            remaining=new_remaining,
            policy=check.policy,
            reason=None,
            subscription_status=check.subscription_status
        )

    async def _lock_organization(self, organization_id):
        if self.db.get_bind().dialect.name=='postgresql':
            isolation=(await self.db.execute(text('SHOW transaction_isolation'))).scalar_one()
            if isolation.lower()!='read committed':
                raise ValueError('Quota writes require READ COMMITTED isolation so a waiting caller sees committed capacity.')
            key=int.from_bytes(hashlib.blake2b(('wefylabs:entitlement:'+str(organization_id)).encode(),digest_size=8).digest(),signed=True)
            await self.db.execute(text('SELECT pg_advisory_xact_lock(:key)'),{'key':key})
        else:
            from app.models.organization import Organization
            await self.db.execute(select(Organization.id).where(Organization.id==organization_id).with_for_update())

    @asynccontextmanager
    async def _reservation_transaction(self, organization_id):
        """Own the durable budget transaction; callers must use a dedicated session."""
        try:
            await self._lock_organization(organization_id)
            yield
            await self.db.commit()
        except BaseException:
            await self.db.rollback()
            raise

    @staticmethod
    def _reservation_result(row, *, replayed=False, newly_submitted=False):
        state=row.status
        if state=='RESERVED' and _to_utc(row.expires_at)<=datetime.now(timezone.utc):state='EXPIRED'
        return QuotaReservationResult(id=row.id,organization_id=row.organization_id,
            entitlement_key=row.entitlement_key,quantity=row.quantity,status=state,
            expires_at=_to_utc(row.expires_at),billing_period_id=row.billing_period_id,
            actual_quantity=row.actual_quantity,replayed=replayed,newly_submitted=newly_submitted)

    @staticmethod
    def _positive_units(quantity):
        if type(quantity) is not int or not 1<=quantity<=2**31-1:
            raise ValueError('Reserved quantity must be a positive bounded integer.')

    @staticmethod
    def _reason(reason):
        if not isinstance(reason,str) or not reason.strip() or len(reason)>255:
            raise ValueError('A controlled resolution reason of 1 through 255 characters is required.')

    async def _reservation(self, organization_id, reservation_id):
        try:reservation_id=uuid.UUID(str(reservation_id))
        except (ValueError,TypeError):raise ValueError('Reservation is unavailable.') from None
        row=await self.db.scalar(select(EntitlementReservation).where(
            EntitlementReservation.id==reservation_id,EntitlementReservation.organization_id==organization_id)
            .with_for_update().execution_options(populate_existing=True))
        if row is None:raise ValueError('Reservation is unavailable.')
        return row

    async def _period_id(self, organization_id):
        sub=await self.get_active_subscription(organization_id)
        period=await self.get_current_billing_period(organization_id,sub.id) if sub else None
        return period.id if period else None

    async def reserve_entitlement(self, organization_id, entitlement_key, quantity=1, *,
                                  action_reference, request_fingerprint, ttl_seconds=300):
        """Reserve finite capacity before work; never extend an idempotent hold.

        The shared organization lock makes ordinary consumption respect holds.
        This owns commit/rollback and must run in a dedicated budget session.
        No provider/model call is performed by this primitive.
        """
        self._positive_units(quantity)
        if not isinstance(entitlement_key,str) or not entitlement_key.strip() or len(entitlement_key)>100:
            raise ValueError('A valid entitlement key is required.')
        if not isinstance(action_reference,str) or not action_reference.strip() or len(action_reference)>255:
            raise ValueError('A bounded action reference is required.')
        if not isinstance(request_fingerprint,str) or re.fullmatch('[0-9a-f]{64}',request_fingerprint) is None:
            raise ValueError('A SHA256 request fingerprint is required.')
        if type(ttl_seconds) is not int or not 1<=ttl_seconds<=900:
            raise ValueError('Unsubmitted reservation lifetime must be 1 through 900 seconds.')
        organization_id=uuid.UUID(str(organization_id))
        async with self._reservation_transaction(organization_id):
            return await self._reserve_locked(organization_id,entitlement_key,quantity,
                action_reference,request_fingerprint,ttl_seconds)

    async def _reserve_locked(self,organization_id,entitlement_key,quantity,
                              action_reference,request_fingerprint,ttl_seconds):
        from app.models.organization import Organization
        active_org=await self.db.scalar(select(Organization.id).where(
            Organization.id==organization_id,Organization.deleted_at.is_(None)))
        if active_org is None:raise ValueError('Reservation organization is unavailable.')
        existing=await self.db.scalar(select(EntitlementReservation).where(
            EntitlementReservation.organization_id==organization_id,
            EntitlementReservation.entitlement_key==entitlement_key,
            EntitlementReservation.action_reference==action_reference).with_for_update()
            .execution_options(populate_existing=True))
        if existing is not None:
            if existing.quantity!=quantity or existing.request_fingerprint!=request_fingerprint:
                raise ValueError('Action reference is bound to another quantity or request fingerprint.')
            if existing.status=='RESERVED' and _to_utc(existing.expires_at)<=datetime.now(timezone.utc):
                existing.status='EXPIRED';existing.settled_at=datetime.now(timezone.utc)
            return self._reservation_result(existing,replayed=True)
        consumed=await self.db.scalar(select(EntitlementConsumption.id).where(
            EntitlementConsumption.organization_id==organization_id,
            EntitlementConsumption.entitlement_key==entitlement_key,
            EntitlementConsumption.action_reference==action_reference).limit(1))
        if consumed is not None:raise ValueError('Action reference is already bound to consumed work.')
        check=await self.check_entitlement(organization_id,entitlement_key,quantity)
        if check.limit_value is None:
            raise ValueError('A finite integer entitlement is required before reserving external work.')
        if not check.allowed or check.current_usage+check.reserved_usage+quantity>check.limit_value:
            raise EntitlementExceededError(entitlement_key,quantity,check.limit_value,check.current_usage+check.reserved_usage,
                check.reason or 'Reserved and consumed capacity reaches the hard ceiling.')
        now=datetime.now(timezone.utc)
        row=EntitlementReservation(id=uuid.uuid4(),organization_id=organization_id,
            entitlement_key=entitlement_key,action_reference=action_reference,request_fingerprint=request_fingerprint,
            billing_period_id=await self._period_id(organization_id),quantity=quantity,status='RESERVED',
            created_at=now,expires_at=now+timedelta(seconds=ttl_seconds))
        self.db.add(row)
        return self._reservation_result(row)

    async def claim_reservation(self, organization_id, reservation_id):
        """Only newly_submitted=True authorizes one external handoff attempt."""
        organization_id=uuid.UUID(str(organization_id))
        async with self._reservation_transaction(organization_id):
            row=await self._reservation(organization_id,reservation_id)
            if row.status in {'SUBMITTED','UNKNOWN','COMMITTED'}:
                return self._reservation_result(row,replayed=True)
            if row.status=='EXPIRED' or (row.status=='RESERVED' and _to_utc(row.expires_at)<=datetime.now(timezone.utc)):
                row.status='EXPIRED';row.settled_at=datetime.now(timezone.utc)
                await self.db.commit()
                raise ValueError('Reservation expired before external handoff.')
            if row.status!='RESERVED':raise ValueError('Reservation is no longer available for handoff.')
            from app.models.organization import Organization
            if await self.db.scalar(select(Organization.id).where(
                    Organization.id==organization_id,Organization.deleted_at.is_(None))) is None:
                raise ValueError('Reservation organization is unavailable.')
            check=await self.check_entitlement(organization_id,row.entitlement_key,0)
            if not check.allowed or check.limit_value is None or check.current_usage+check.reserved_usage>check.limit_value:
                raise EntitlementExceededError(row.entitlement_key,row.quantity,check.limit_value,
                    check.current_usage+check.reserved_usage,check.reason or 'Current budget no longer authorizes this hold.')
            if row.billing_period_id!=await self._period_id(organization_id):
                raise ValueError('Reservation is bound to a previous billing window; new authorization is required.')
            row.status='SUBMITTED';row.submitted_at=datetime.now(timezone.utc)
            return self._reservation_result(row,newly_submitted=True)

    async def commit_reservation(self, organization_id, reservation_id, *, actual_quantity):
        """Settle known usage once against the original window, even after renewal."""
        if type(actual_quantity) is not int or not 0<=actual_quantity<=2**31-1:
            raise ValueError('Actual usage must be a nonnegative bounded integer.')
        organization_id=uuid.UUID(str(organization_id))
        async with self._reservation_transaction(organization_id):
            row=await self._reservation(organization_id,reservation_id)
            return await self._settle_locked(organization_id,row,actual_quantity)

    async def _settle_locked(self,organization_id,row,actual_quantity):
        if row.status=='COMMITTED':
            if row.actual_quantity!=actual_quantity:raise ValueError('Settlement is bound to another actual quantity.')
            return self._reservation_result(row,replayed=True)
        if row.status not in {'SUBMITTED','UNKNOWN'}:raise ValueError('Only handed-off work can be settled.')
        if actual_quantity>row.quantity:raise ValueError('Actual quantity exceeds its bound; retain capacity for reconciliation.')
        prior=await self.db.scalar(select(EntitlementConsumption.id).where(
            EntitlementConsumption.organization_id==organization_id,
            EntitlementConsumption.entitlement_key==row.entitlement_key,
            EntitlementConsumption.action_reference==row.action_reference).limit(1))
        if prior is not None:raise ValueError('Consumption reference is already bound; reconciliation is required.')
        consumption=EntitlementConsumption(id=uuid.uuid4(),organization_id=organization_id,
            entitlement_key=row.entitlement_key,billing_period_id=row.billing_period_id,
            quantity=actual_quantity,action_reference=row.action_reference,consumed_at=datetime.now(timezone.utc))
        self.db.add(consumption);await self.db.flush()
        row.status='COMMITTED';row.actual_quantity=actual_quantity;row.consumption_id=consumption.id
        row.settled_at=datetime.now(timezone.utc)
        return self._reservation_result(row)

    async def release_reservation(self, organization_id, reservation_id, *, reason):
        """Only an unused pre-handoff hold is releasable; uncertainty stays held."""
        self._reason(reason);organization_id=uuid.UUID(str(organization_id))
        async with self._reservation_transaction(organization_id):
            row=await self._reservation(organization_id,reservation_id)
            if row.status=='RELEASED':return self._reservation_result(row,replayed=True)
            if row.status!='RESERVED':raise ValueError('Submitted, uncertain or settled capacity cannot be released as unused.')
            row.status='RELEASED';row.settled_at=datetime.now(timezone.utc);row.resolution_reason=reason
            return self._reservation_result(row)

    async def mark_reservation_unknown(self, organization_id, reservation_id, *, reason):
        self._reason(reason);organization_id=uuid.UUID(str(organization_id))
        async with self._reservation_transaction(organization_id):
            row=await self._reservation(organization_id,reservation_id)
            if row.status=='UNKNOWN':return self._reservation_result(row,replayed=True)
            if row.status!='SUBMITTED':raise ValueError('Only a submitted attempt can become uncertain.')
            row.status='UNKNOWN';row.uncertain_at=datetime.now(timezone.utc);row.resolution_reason=reason
            return self._reservation_result(row)

    @staticmethod
    def _bundle_binding(quantities,action_reference,request_fingerprint):
        if type(quantities) is not dict or not 1<=len(quantities)<=16:
            raise ValueError('An operation requires one through sixteen finite limits.')
        for key,quantity in quantities.items():
            if not isinstance(key,str) or not key.strip() or len(key)>100:
                raise ValueError('A bounded entitlement key is required.')
            EntitlementService._positive_units(quantity)
        if not isinstance(action_reference,str) or not action_reference.strip() or len(action_reference)>255:
            raise ValueError('A bounded operation reference is required.')
        if not isinstance(request_fingerprint,str) or re.fullmatch('[0-9a-f]{64}',request_fingerprint) is None:
            raise ValueError('An operation SHA256 request fingerprint is required.')
        ordered=dict(sorted(quantities.items()))
        fingerprint=hashlib.sha256(json.dumps({'version':1,'quantities':ordered,
            'request_sha256':request_fingerprint},sort_keys=True,separators=(',',':')).encode()).hexdigest()
        return ordered,fingerprint

    async def _bundle_rows(self,organization_id,quantities,action_reference,fingerprint):
        rows=list((await self.db.scalars(select(EntitlementReservation).where(
            EntitlementReservation.organization_id==organization_id,
            EntitlementReservation.action_reference==action_reference).order_by(EntitlementReservation.entitlement_key)
            .with_for_update().execution_options(populate_existing=True))).all())
        if (len(rows)!=len(quantities) or {row.entitlement_key for row in rows}!=set(quantities)
            or any(row.request_fingerprint!=fingerprint or row.quantity!=quantities[row.entitlement_key] for row in rows)):
            raise ValueError('Operation reservation manifest is unavailable or changed.')
        if len({row.billing_period_id for row in rows})!=1:
            raise ValueError('Operation reservations belong to different billing windows.')
        return rows

    async def reserve_bundle(self,organization_id,*,quantities,action_reference,request_fingerprint,ttl_seconds=300):
        """Reserve every operation limit in one dedicated durable transaction."""
        quantities,fingerprint=self._bundle_binding(quantities,action_reference,request_fingerprint)
        if type(ttl_seconds) is not int or not 1<=ttl_seconds<=900:
            raise ValueError('Unsubmitted reservation lifetime must be one through900seconds.')
        organization_id=uuid.UUID(str(organization_id))
        async with self._reservation_transaction(organization_id):
            existing=list((await self.db.scalars(select(EntitlementReservation.entitlement_key).where(
                EntitlementReservation.organization_id==organization_id,
                EntitlementReservation.action_reference==action_reference))).all())
            if existing and set(existing)!=set(quantities):
                raise ValueError('Operation reference is bound to another limit manifest.')
            results={}
            for key,quantity in quantities.items():
                results[key]=await self._reserve_locked(organization_id,key,quantity,
                    action_reference,fingerprint,ttl_seconds)
            if len({row.billing_period_id for row in results.values()})!=1:
                raise ValueError('Billing window changed while reserving the operation.')
            return results

    async def claim_bundle(self,organization_id,*,quantities,action_reference,request_fingerprint):
        """Only one caller may hand off an operation; limits cannot be omitted."""
        quantities,fingerprint=self._bundle_binding(quantities,action_reference,request_fingerprint)
        organization_id=uuid.UUID(str(organization_id))
        async with self._reservation_transaction(organization_id):
            rows=await self._bundle_rows(organization_id,quantities,action_reference,fingerprint)
            if all(row.status in {'SUBMITTED','UNKNOWN','COMMITTED'} for row in rows):
                return {row.entitlement_key:self._reservation_result(row,replayed=True) for row in rows}
            now=datetime.now(timezone.utc)
            if any(row.status!='RESERVED' or _to_utc(row.expires_at)<=now for row in rows):
                raise ValueError('The complete operation is no longer available for handoff.')
            from app.models.organization import Organization
            if await self.db.scalar(select(Organization.id).where(
                Organization.id==organization_id,Organization.deleted_at.is_(None))) is None:
                raise ValueError('Operation organization is unavailable.')
            period_id=await self._period_id(organization_id)
            for row in rows:
                check=await self.check_entitlement(organization_id,row.entitlement_key,0)
                if not check.allowed or check.limit_value is None or check.current_usage+check.reserved_usage>check.limit_value:
                    raise EntitlementExceededError(row.entitlement_key,row.quantity,check.limit_value,
                        check.current_usage+check.reserved_usage,check.reason or 'Current operation allowance is unavailable.')
                if row.billing_period_id!=period_id:
                    raise ValueError('Operation is bound to a previous billing window.')
            for row in rows:
                row.status='SUBMITTED';row.submitted_at=now
            return {row.entitlement_key:self._reservation_result(row,newly_submitted=True) for row in rows}

    async def settle_bundle(self,organization_id,*,quantities,action_reference,request_fingerprint,actual_quantities):
        """Atomically settle known units and retain every unknown component."""
        quantities,fingerprint=self._bundle_binding(quantities,action_reference,request_fingerprint)
        if type(actual_quantities) is not dict or set(actual_quantities)!=set(quantities):
            raise ValueError('Settlement must identify every original operation limit.')
        for key,actual in actual_quantities.items():
            if actual is not None and (type(actual) is not int or not 0<=actual<=quantities[key]):
                raise ValueError('Known operation usage must stay within its original bound.')
        organization_id=uuid.UUID(str(organization_id))
        async with self._reservation_transaction(organization_id):
            rows=await self._bundle_rows(organization_id,quantities,action_reference,fingerprint)
            if any(row.status not in {'SUBMITTED','UNKNOWN','COMMITTED'} for row in rows):
                raise ValueError('Only handed-off operations can be settled.')
            results={}
            for row in rows:
                actual=actual_quantities[row.entitlement_key]
                if actual is None:
                    if row.status=='SUBMITTED':
                        row.status='UNKNOWN';row.uncertain_at=datetime.now(timezone.utc)
                        row.resolution_reason='OPERATION_USAGE_OR_COST_UNVERIFIED'
                    results[row.entitlement_key]=self._reservation_result(row,replayed=row.status=='COMMITTED')
                else:
                    results[row.entitlement_key]=await self._settle_locked(organization_id,row,actual)
            return results

    async def release_bundle(self,organization_id,*,quantities,action_reference,request_fingerprint,reason):
        """Release a known unused operation; submitted capacity is never refunded."""
        quantities,fingerprint=self._bundle_binding(quantities,action_reference,request_fingerprint)
        self._reason(reason);organization_id=uuid.UUID(str(organization_id))
        async with self._reservation_transaction(organization_id):
            rows=await self._bundle_rows(organization_id,quantities,action_reference,fingerprint)
            if any(row.status not in {'RESERVED','EXPIRED','RELEASED'} for row in rows):
                raise ValueError('A submitted or uncertain operation cannot be released as unused.')
            for row in rows:
                if row.status=='RESERVED':
                    row.status='RELEASED';row.settled_at=datetime.now(timezone.utc);row.resolution_reason=reason
            return {row.entitlement_key:self._reservation_result(row) for row in rows}

    async def get_effective_entitlements(self, organization_id: uuid.UUID) -> Dict[str, Any]:
        """
        Returns complete mapping of entitlements, limits, usage, and status for dashboard & API.
        """
        sub = await self.get_active_subscription(organization_id)
        if not sub or not sub.plan_version:
            return {
                "subscription_status": "NONE",
                "plan_code": "none",
                "entitlements": {},
            }

        # Refreshing subscription evidence expires cached relationships. Resolve
        # the plan explicitly rather than triggering implicit async lazy I/O.
        plan_code = await self.db.scalar(select(Plan.code).where(Plan.id==sub.plan_version.plan_id)) or "unknown"
        entitlements_map: Dict[str, Any] = {}

        for ent in sub.plan_version.entitlements:
            check = await self.check_entitlement(organization_id, ent.entitlement_key, requested_quantity=0)
            entitlements_map[ent.entitlement_key] = {
                "type": ent.entitlement_type,
                "limit": check.limit_value,
                "used": check.current_usage,
                "reserved": check.reserved_usage,
                "remaining": check.remaining,
                "allowed": check.allowed,
                "policy": check.policy,
                "boolean_value": ent.boolean_value,
            }

        return {
            "subscription_status": sub.status,
            "plan_code": plan_code,
            "plan_interval": sub.plan_version.interval,
            "period_start": sub.current_period_start.isoformat(),
            "period_end": sub.current_period_end.isoformat(),
            "trial_ends_at": sub.trial_ends_at.isoformat() if sub.trial_ends_at else None,
            "entitlements": entitlements_map,
        }
