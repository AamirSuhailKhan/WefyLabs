"""One quota unit buys one persisted aggregate CSV artifact, not proof of download."""
import hashlib
import json
import logging
import uuid

from fastapi import HTTPException
from fastapi.responses import Response
from sqlalchemy import select

from app.models.audit_log import AuditLog
from app.models.billing_models import EntitlementReservation
from app.models.broker import Broker
from app.models.organization import Organization,OrganizationMember
from app.modules.billing.services.budget_transactions import BudgetTransactions
from app.modules.billing.services.entitlement_service import EntitlementExceededError

logger=logging.getLogger(__name__)
UNIT='generated_aggregate_csv'


def csv_response(body,*,replayed):
    return Response(body,media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':'attachment; filename="recovery-cohort.csv"','Cache-Control':'no-store',
        'Idempotency-Replayed':'true' if replayed else 'false','X-Quota-Unit':UNIT})


async def bounded_export(db,tenant,start,end,key,generate):
    org_id=uuid.UUID(tenant.organization_id)
    actor=uuid.UUID(str(tenant.broker_id))
    role=await db.scalar(select(OrganizationMember.role).join(Organization,
        Organization.id==OrganizationMember.organization_id).join(Broker,Broker.id==OrganizationMember.broker_id).where(
        OrganizationMember.organization_id==org_id,OrganizationMember.broker_id==actor,
        Organization.deleted_at.is_(None),Broker.onboarding_status!='SUSPENDED')
        .with_for_update(read=True,of=OrganizationMember))
    if not role or role.upper() not in {'OWNER','ADMIN','MANAGER'}:
        raise HTTPException(403,'An owner, admin or manager is required for a cohort export.')
    if end<start or (end-start).days>366:
        raise HTTPException(422,'Select a valid cohort window of at most 366 days.')
    try:key=str(uuid.UUID(key))
    except (ValueError,TypeError,AttributeError):
        raise HTTPException(422,'A UUID Idempotency-Key header is required for an export request.') from None
    try:budget=BudgetTransactions(db,org_id)
    except ValueError:
        raise HTTPException(503,'Durable export budgets require the PostgreSQL service.') from None
    reference='recovery-export:'+key
    binding=hashlib.sha256(json.dumps({'organization_id':str(org_id),'actor_id':str(actor),
        'start':start.isoformat(),'end':end.isoformat(),'format':'aggregate_csv_v1','unit':UNIT},
        sort_keys=True,separators=(',',':')).encode()).hexdigest()
    existing=await db.scalar(select(AuditLog).where(AuditLog.organization_id==org_id,
        AuditLog.action=='recovery.cohort_export',AuditLog.resource_id==reference))
    if existing is not None:
        evidence=existing.new_values or {}
        body=evidence.get('csv_body')
        row=await db.scalar(select(EntitlementReservation).where(
            EntitlementReservation.organization_id==org_id,EntitlementReservation.entitlement_key=='exports',
            EntitlementReservation.action_reference==reference))
        if (evidence.get('request_sha256')!=binding or not isinstance(body,str) or len(body)>100_000
            or evidence.get('csv_sha256')!=hashlib.sha256(body.encode()).hexdigest()
            or row is None or str(row.id)!=evidence.get('reservation_id') or row.request_fingerprint!=binding
            or row.quantity!=1):
            raise HTTPException(409,'This export key conflicts with prior request or artifact evidence.')
        # The stored artifact proves this local unit was generated. A lost
        # settlement acknowledgement can be reconciled without generating again.
        await budget.settle(row.id,1)
        await db.commit()
        return csv_response(body,replayed=True)
    try:
        reservation=await budget.reserve('exports',1,action_reference=reference,request_fingerprint=binding)
    except EntitlementExceededError:
        raise HTTPException(429,'Export allowance is exhausted or unavailable. No export was generated.') from None
    except ValueError:
        prior=await db.scalar(select(EntitlementReservation).where(
            EntitlementReservation.organization_id==org_id,EntitlementReservation.entitlement_key=='exports',
            EntitlementReservation.action_reference==reference))
        if prior is not None and prior.request_fingerprint!=binding:
            raise HTTPException(409,'This export key belongs to another request.') from None
        raise HTTPException(429,'A finite export allowance is required. No export was generated.') from None
    if reservation.status!='RESERVED':
        raise HTTPException(409,'This export attempt needs reconciliation; do not repeat it with a fresh key.')
    try:
        body,contacts=await generate()
        if not isinstance(body,str) or len(body)>100_000:
            raise ValueError('Aggregate export exceeds the bounded artifact size')
    except BaseException:
        # This request has not claimed or persisted any generated artifact.
        # If another same-key request already claimed it, keep that hold.
        try:await budget.release(reservation.id,'LOCAL_GENERATION_FAILED_BEFORE_HANDOFF')
        except Exception as exc:logger.warning('Export hold release unavailable (%s)',type(exc).__name__)
        raise
    try:claim=await budget.claim(reservation.id)
    except (ValueError,EntitlementExceededError):
        raise HTTPException(409,'Export authorization changed or expired; review the existing attempt.') from None
    if not claim.newly_submitted:
        raise HTTPException(409,'This export is already being materialized; retry the same key after reconciliation.')
    try:
        db.add(AuditLog(organization_id=org_id,actor_id=actor,action='recovery.cohort_export',
            resource_type='cohort',resource_id=reference,new_values={'request_sha256':binding,
                'reservation_id':str(reservation.id),'csv_sha256':hashlib.sha256(body.encode()).hexdigest(),
                'csv_body':body,'contacts':contacts,'format':'aggregate_csv','contains_contact_pii':False,
                'unit':UNIT,'units':1}))
        await db.commit()
        await budget.settle(reservation.id,1)
    except BaseException:
        await db.rollback()
        try:await budget.unknown(reservation.id,'ARTIFACT_OR_SETTLEMENT_ACKNOWLEDGEMENT_UNCERTAIN')
        except Exception as exc:logger.warning('Export outcome remains submitted (%s)',type(exc).__name__)
        raise
    return csv_response(body,replayed=False)
