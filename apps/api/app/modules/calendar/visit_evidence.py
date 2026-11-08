"""Buyer self-report and agent evidence, with narrow one-use response links.

No source here is labeled independent verification. Simulated calendar visits
retain simulated evidence and cannot inflate real attendance results.
"""
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.dependencies import get_current_tenant, get_db
from app.models.calendar_models import SchedulingMeeting, VisitEvidence, VisitResponseLink
from app.models.lead import Lead
from app.models.organization import Organization, OrganizationMember
from app.models.broker import Broker
from app.modules.sales_action.approval_store import fingerprint

router=APIRouter(tags=['Visit evidence'])
MANAGERS={'OWNER','ADMIN','MANAGER'}


def utc(value):
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def resource_hash(meeting,lead):
    return fingerprint({'visit':{key:getattr(meeting,key) for key in
        ['id','organization_id','broker_id','lead_id','start_utc','end_utc','status','calendar_sync_status']},
        'contact':{key:getattr(lead,key) for key in ['id','organization_id','broker_id','email','phone','deleted_at']}})


async def member(db,org_id,broker_id):
    return await db.scalar(select(OrganizationMember.role).join(Organization,
        Organization.id == OrganizationMember.organization_id).join(Broker,Broker.id == OrganizationMember.broker_id)
        .where(OrganizationMember.organization_id == uuid.UUID(str(org_id)),
            OrganizationMember.broker_id == uuid.UUID(str(broker_id)),Organization.deleted_at.is_(None),
            Broker.onboarding_status != 'SUSPENDED').with_for_update(read=True,of=OrganizationMember))


async def visit_parent(db,meeting_id,tenant):
    role=await member(db,tenant.organization_id,tenant.broker_id)
    if not role or role.upper() not in MANAGERS | {'AGENT'}:
        raise HTTPException(403,'Current workspace membership is required.')
    meeting=await db.scalar(select(SchedulingMeeting).where(SchedulingMeeting.id == meeting_id,
        SchedulingMeeting.organization_id == tenant.organization_id).with_for_update()
        .execution_options(populate_existing=True))
    lead=None if meeting is None else await db.scalar(select(Lead).where(Lead.id == meeting.lead_id,
        Lead.organization_id == uuid.UUID(tenant.organization_id),Lead.deleted_at.is_(None)).with_for_update()
        .execution_options(populate_existing=True))
    if lead is None or (role.upper() not in MANAGERS and str(lead.broker_id) != str(tenant.broker_id)):
        raise HTTPException(404,'Visit is unavailable in your current workspace.')
    return meeting,lead


def summarize_evidence(rows, current_hash=None):
    stale=sum(row.resource_hash != current_hash for row in rows) if current_hash else 0
    rows=[row for row in rows if row.resource_hash == current_hash] if current_hash else rows
    superseded={row.supersedes_id for row in rows if row.supersedes_id}
    current=[row for row in rows if row.id not in superseded]
    kinds={row.kind for row in current}
    buyer_rows=[row for row in current if row.kind in {'BUYER_ATTENDED','BUYER_NOT_ATTENDED'}]
    agent_rows=[row for row in current if row.kind in {'AGENT_ATTENDED','AGENT_NOT_ATTENDED'}]
    latest=lambda values:max(values,key=lambda row:(utc(row.recorded_at),row.id)) if values else None
    confirmation=latest([row for row in current if row.kind in {'BUYER_CONFIRMED','BUYER_DECLINED'}])
    buyer=('CONFIRMED_SELF_REPORT' if confirmation.kind == 'BUYER_CONFIRMED' else 'DECLINED_SELF_REPORT') if confirmation else 'NOT_RECORDED'
    buyer_row,agent_row=latest(buyer_rows),latest(agent_rows)
    if 'DISPUTED' in kinds or (buyer_row and agent_row and buyer_row.kind.removeprefix('BUYER_') != agent_row.kind.removeprefix('AGENT_')):
        attendance='DISPUTED'
    elif buyer_row:
        attendance='BUYER_SELF_REPORTED_ATTENDED' if buyer_row.kind == 'BUYER_ATTENDED' else 'BUYER_SELF_REPORTED_NOT_ATTENDED'
    elif agent_row:
        attendance='AGENT_REPORTED_ATTENDED' if agent_row.kind == 'AGENT_ATTENDED' else 'AGENT_REPORTED_NOT_ATTENDED'
    else:
        attendance='EVIDENCE_NOT_RECORDED'
    return {'buyer_confirmation_status':buyer,'attendance_status':attendance,
        'independently_verified':False,'has_simulated_evidence':any(row.is_simulated for row in rows),
        'evidence_count':len(rows),'stale_evidence_count':stale}


class LinkRequest(BaseModel):
    purpose:Literal['CONFIRM_VISIT','REPORT_ATTENDANCE']


class TokenRequest(BaseModel):
    token:str=Field(min_length=43,max_length=43,pattern=r'^[A-Za-z0-9_-]+$')


class BuyerResponse(TokenRequest):
    answer:Literal['YES','NO']


class AgentEvidenceRequest(BaseModel):
    kind:Literal['AGENT_ATTENDED','AGENT_NOT_ATTENDED','DISPUTED']
    note:str=Field(min_length=1,max_length=500)
    supersedes_id:str | None=Field(default=None,max_length=36)


@router.post('/calendar/bookings/{meeting_id}/response-links')
async def issue_link(meeting_id:str,payload:LinkRequest,response:Response,db=Depends(get_db),tenant=Depends(get_current_tenant)):
    meeting,lead=await visit_parent(db,meeting_id,tenant)
    if meeting.status == 'CANCELLED':
        raise HTTPException(409,'A cancelled visit cannot receive a new response link.')
    now=datetime.now(UTC)
    recent=await db.scalar(select(func.count()).select_from(VisitResponseLink).where(
        VisitResponseLink.organization_id == uuid.UUID(tenant.organization_id),VisitResponseLink.meeting_id == meeting.id,
        VisitResponseLink.created_at >= now-timedelta(days=1)))
    if recent >= 20:
        raise HTTPException(429,'Response link limit reached for this visit. Review existing responses.')
    raw=secrets.token_urlsafe(32)
    expiry=now+timedelta(hours=48)
    if payload.purpose == 'CONFIRM_VISIT':
        expiry=min(expiry,utc(meeting.end_utc))
    if expiry <= now:
        raise HTTPException(409,'This appointment has ended. Use an attendance response link.')
    db.add(VisitResponseLink(token_hash=hashlib.sha256(raw.encode()).hexdigest(),
        organization_id=uuid.UUID(tenant.organization_id),meeting_id=meeting.id,lead_id=lead.id,
        purpose=payload.purpose,resource_hash=resource_hash(meeting,lead),created_by=tenant.broker_id,
        created_at=now,expires_at=expiry))
    await db.commit();response.headers['Cache-Control']='no-store'
    return {'response_path':'/visit-response#'+raw,'expires_at':expiry,'purpose':payload.purpose,
        'delivery_status':'NOT_SENT','evidence_basis':'BUYER_LINK_SELF_REPORT',
        'is_simulated':meeting.calendar_sync_status == 'SIMULATED'}


async def response_parent(db,raw):
    key=hashlib.sha256(raw.encode()).hexdigest()
    link=await db.scalar(select(VisitResponseLink).where(VisitResponseLink.token_hash == key)
        .with_for_update().execution_options(populate_existing=True))
    if link is None or link.used_at is not None or utc(link.expires_at) <= datetime.now(UTC):
        raise HTTPException(404,'This response link is unavailable, expired or already used.')
    meeting=await db.scalar(select(SchedulingMeeting).where(SchedulingMeeting.id == link.meeting_id,
        SchedulingMeeting.organization_id == str(link.organization_id)).with_for_update()
        .execution_options(populate_existing=True))
    lead=await db.scalar(select(Lead).where(Lead.id == link.lead_id,Lead.organization_id == link.organization_id,
        Lead.deleted_at.is_(None)).with_for_update().execution_options(populate_existing=True))
    role=await member(db,link.organization_id,link.created_by)
    if not meeting or not lead or not role or meeting.status == 'CANCELLED' or \
       (role.upper() not in MANAGERS and lead.broker_id != link.created_by) or resource_hash(meeting,lead) != link.resource_hash:
        raise HTTPException(404,'This response link no longer matches the current appointment.')
    return link,meeting,lead


@router.post('/visit-response/preview')
async def preview(payload:TokenRequest,response:Response,db=Depends(get_db)):
    link,meeting,_=await response_parent(db,payload.token)
    response.headers['Cache-Control']='no-store'
    return {'purpose':link.purpose,'start_utc':meeting.start_utc,'end_utc':meeting.end_utc,
        'timezone':meeting.customer_timezone,'is_simulated':meeting.calendar_sync_status == 'SIMULATED',
        'evidence_basis':'BUYER_LINK_SELF_REPORT'}


@router.post('/visit-response')
async def respond(payload:BuyerResponse,response:Response,db=Depends(get_db)):
    link,meeting,lead=await response_parent(db,payload.token)
    now=datetime.now(UTC)
    if link.purpose == 'REPORT_ATTENDANCE' and now < utc(meeting.start_utc):
        raise HTTPException(409,'Attendance can be reported only after the appointment has started.')
    positive=payload.answer == 'YES'
    kind=('BUYER_CONFIRMED' if positive else 'BUYER_DECLINED') if link.purpose == 'CONFIRM_VISIT' else \
        ('BUYER_ATTENDED' if positive else 'BUYER_NOT_ATTENDED')
    db.add(VisitEvidence(organization_id=link.organization_id,meeting_id=meeting.id,lead_id=lead.id,
        kind=kind,resource_hash=link.resource_hash,source='BUYER_LINK_SELF_REPORT',response_link_hash=link.token_hash,
        is_simulated=meeting.calendar_sync_status == 'SIMULATED',observed_at=now))
    link.used_at=now
    await db.commit();response.headers['Cache-Control']='no-store'
    return {'status':'RECORDED','kind':kind,'independently_verified':False,
        'is_simulated':meeting.calendar_sync_status == 'SIMULATED'}


@router.post('/calendar/bookings/{meeting_id}/evidence')
async def record_agent(meeting_id:str,payload:AgentEvidenceRequest,db=Depends(get_db),tenant=Depends(get_current_tenant)):
    meeting,lead=await visit_parent(db,meeting_id,tenant)
    now=datetime.now(UTC)
    if payload.kind != 'DISPUTED' and now < utc(meeting.start_utc):
        raise HTTPException(409,'Attendance can be reported only after the appointment has started.')
    previous=None
    if payload.supersedes_id:
        previous=await db.scalar(select(VisitEvidence).where(VisitEvidence.id == payload.supersedes_id,
            VisitEvidence.organization_id == uuid.UUID(tenant.organization_id),VisitEvidence.meeting_id == meeting.id))
        if not previous or previous.source != 'HUMAN_AGENT' or (previous.actor_id != tenant.broker_id and tenant.role.upper() not in MANAGERS):
            raise HTTPException(404,'Only an authorized agent report can be corrected; buyer evidence is preserved.')
        replacement=await db.scalar(select(VisitEvidence.id).where(VisitEvidence.supersedes_id == previous.id).limit(1))
        if replacement:
            raise HTTPException(409,'This report has already been corrected. Refresh the evidence history.')
    item=VisitEvidence(organization_id=uuid.UUID(tenant.organization_id),meeting_id=meeting.id,lead_id=lead.id,
        kind=payload.kind,resource_hash=resource_hash(meeting,lead),source='HUMAN_AGENT',actor_id=tenant.broker_id,note=payload.note,
        supersedes_id=previous.id if previous else None,is_simulated=meeting.calendar_sync_status == 'SIMULATED',observed_at=now)
    db.add(item);await db.commit()
    return {'id':item.id,'status':'RECORDED','independently_verified':False,'is_simulated':item.is_simulated}


@router.get('/calendar/bookings/{meeting_id}/evidence')
async def history(meeting_id:str,db=Depends(get_db),tenant=Depends(get_current_tenant)):
    meeting,lead=await visit_parent(db,meeting_id,tenant)
    rows=list((await db.scalars(select(VisitEvidence).where(VisitEvidence.organization_id == uuid.UUID(tenant.organization_id),
        VisitEvidence.meeting_id == meeting_id).order_by(VisitEvidence.recorded_at,VisitEvidence.id).limit(500))).all())
    return {**summarize_evidence(rows,resource_hash(meeting,lead)),'items':[{'id':row.id,'kind':row.kind,'source':row.source,'actor_id':row.actor_id,
        'note':row.note,'supersedes_id':row.supersedes_id,'is_simulated':row.is_simulated,'observed_at':row.observed_at,
        'recorded_at':row.recorded_at} for row in rows],'history_limit':500,'partial':len(rows)==500}
