"""Scoped recovery read models over canonical leads, reviews, messages and visits.

This module owns no independent workflow state. Mutations use the existing
sales-action, communication, ingestion and calendar services.
"""
import csv
import io
import json
import uuid
from datetime import UTC, date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Header, Response
from pydantic import BaseModel, Field
from typing import Literal
from app.modules.sales_action.approval_store import POLICY_VERSION
from sqlalchemy import String, cast, func, or_, select

from app.config import settings
from app.dependencies import TenantContext, get_current_broker, get_current_tenant, get_db
from app.infrastructure.security.private_route import PrivateRoute
from app.modules.follow_up.workspace_access import current_workspace, list_current_workspaces
from app.models.calendar_models import SchedulingMeeting, VisitEvidence
from app.models.communication_models import ChannelMessage
from app.models.lead import Lead
from app.modules.autonomous_loop.phase2c_durable_models import PilotApprovalItem
from app.modules.onboarding.csv_import_service import sanitize_csv_cell
from app.modules.sales_action.guards.consent_guard import ConsentGuard
from app.modules.communication.provider_adapters.local_simulation_provider import local_simulation_enabled
from app.modules.follow_up.import_lineage import ImportLineageService
from app.modules.revenue_intelligence.access import require_report
from app.core.domain.import_policy import CSV_IMPORT_POLICY_VERSION

router = APIRouter(prefix='/recovery', tags=['Supervised recovery'],route_class=PrivateRoute)
MANAGERS = {'OWNER', 'ADMIN', 'MANAGER'}


class PermissionedCsvRequest(BaseModel):
    raw_csv:str=Field(min_length=1,max_length=2*1024*1024)
    filename:str=Field(default='permissioned-import.csv',min_length=1,max_length=100)
    authorized_source:Literal[True]
    permission_note:str=Field(min_length=10,max_length=500)
    idempotency_key:uuid.UUID


@router.post('/imports')
async def permissioned_import(payload:PermissionedCsvRequest,db=Depends(get_db),tenant=Depends(get_current_tenant)):
    _,tenant=await active_workspace(db,tenant,exclusive=True)
    if tenant.role.upper() not in MANAGERS:
        raise HTTPException(403,'An owner, admin or manager must attest import permissions.')
    from app.models.ingestion_models import LeadImportBatch
    from app.models.audit_log import AuditLog
    from app.models.broker import Broker
    from app.modules.onboarding.csv_import_service import OnboardingCsvImportService
    from app.modules.onboarding.dto import CsvImportCommitDTO
    from app.modules.sales_action.approval_store import fingerprint
    org_id=uuid.UUID(tenant.organization_id)
    # active_workspace obtained the exclusive import lock before member locks.
    await require_report(db,org_id,tenant.broker_id)
    batch_id=str(uuid.uuid5(uuid.NAMESPACE_URL,f'recovery-import:{org_id}:{payload.idempotency_key}'))
    binding=fingerprint(payload.model_dump(mode='json',exclude={'idempotency_key'}))
    previous=await db.scalar(select(LeadImportBatch).where(LeadImportBatch.id == batch_id,
        LeadImportBatch.organization_id == tenant.organization_id))
    if previous:
        audit=await db.scalar(select(AuditLog).where(AuditLog.organization_id == org_id,
            AuditLog.action == 'recovery.permissioned_import',AuditLog.resource_id == batch_id))
        evidence=audit.new_values if audit else {}
        if evidence.get('request_hash') != binding or previous.status != 'completed':
            raise HTTPException(409,'This import key belongs to another request or an incomplete batch. Review its reconciliation.')
        return dict(evidence['result'],replayed=True)
    broker=await db.get(Broker,tenant.broker_id)
    service=OnboardingCsvImportService(db)
    try:
        preview=await service.preview_csv(broker,payload.raw_csv,filename=payload.filename,include_all_valid=True)
        if preview.invalid_rows_count or preview.validation_errors:
            raise HTTPException(422,'Import has invalid rows. Correct the CSV before committing the batch.')
        if preview.total_rows == 0:
            raise HTTPException(422,'Import contains no contact rows.')
        if preview.preview_items:
            result=await service.commit_import(broker,CsvImportCommitDTO(items=preview.preview_items))
            imported_ids=result.imported_ids;imported=result.imported_count
            duplicates=preview.duplicate_rows_count+result.skipped_count
        else:
            imported_ids=[];imported=0;duplicates=preview.duplicate_rows_count
        if imported+duplicates != preview.total_rows:
            raise HTTPException(409,'Import reconciliation did not balance; no batch may be committed.')
        now=datetime.now(UTC)
        receipt={'batch_id':batch_id,'total_rows':preview.total_rows,'imported_count':imported,
            'duplicate_count':duplicates,'invalid_count':0,'imported_ids':imported_ids,
            'status':'completed','replayed':False,'outreach_consent':'NOT_GRANTED_BY_IMPORT',
            'permission_basis':'OPERATOR_ATTESTATION; NOT_INDEPENDENT_LEGAL_VERIFICATION'}
        lineage=await ImportLineageService(db,actor_id=tenant.broker_id).capture(org_id,imported_ids)
        db.add(LeadImportBatch(id=batch_id,organization_id=tenant.organization_id,user_id=str(tenant.broker_id),
            filename=payload.filename,file_size_bytes=len(payload.raw_csv.encode()),total_records=preview.total_rows,
            processed_records=imported,duplicate_records=duplicates,failed_records=0,status='completed',completed_at=now))
        db.add(AuditLog(organization_id=org_id,actor_id=tenant.broker_id,action='recovery.permissioned_import',
            resource_type='lead_import_batch',resource_id=batch_id,new_values={'request_hash':binding,
                'permission_note':payload.permission_note,'authorized_source':True,'result':receipt,'lineage':lineage,
                'import_policy_version':CSV_IMPORT_POLICY_VERSION}))
        await db.commit()
        return receipt
    except HTTPException:
        await db.rollback();raise
    except ValueError as exc:
        await db.rollback();raise HTTPException(422,str(exc)) from exc


@router.get('/imports/{batch_id}/reversal-preview',summary='Read-only import lineage assessment')
async def import_reversal_preview(batch_id:uuid.UUID,response:Response,db=Depends(get_db),tenant=Depends(get_current_tenant)):
    response.headers['Cache-Control']='no-store'
    return await ImportLineageService(db,actor_id=tenant.broker_id).assess(tenant.organization_id,batch_id)


def lead_scope(tenant):
    scope = [Lead.organization_id == uuid.UUID(tenant.organization_id), Lead.deleted_at.is_(None)]
    if tenant.role.upper() not in MANAGERS:
        scope.append(Lead.broker_id == uuid.UUID(str(tenant.broker_id)))
    return scope


async def active_workspace(db, tenant, *,exclusive=False):
    org,actor,role=await current_workspace(db,getattr(tenant,'organization_id',None),
        getattr(tenant,'broker_id',None),exclusive=exclusive)
    current=TenantContext(organization_id=str(org.id),broker_id=actor,user_id=str(actor),role=role.upper())
    return org,current


@router.get('/workspaces')
async def workspaces(page:int=Query(1,ge=1,le=10000),page_size:int=Query(50,ge=1,le=50),
    db=Depends(get_db),broker=Depends(get_current_broker)):
    return await list_current_workspaces(db,broker.id,page=page,page_size=page_size)


def lead_view(lead):
    return {'id':str(lead.id), 'name':lead.name, 'status':lead.status,
        'pipeline_stage':lead.pipeline_stage, 'owner_id':str(lead.broker_id),
        'last_recorded_message_at':lead.last_message_at,
        'last_buyer_reply_at':None, 'buyer_reply_evidence':'NOT_EVALUATED', 'created_at':lead.created_at,
        'updated_at':lead.updated_at, 'source':lead.source,
        'budget_min':lead.budget_min, 'budget_max':lead.budget_max, 'currency':lead.budget_currency,
        'property_type':lead.property_type, 'locations':lead.preferred_locations or [],
        'readiness':'REVIEW_REQUIRED', 'priority_basis':'RECORDED_MESSAGE_TIME_ASC_NULLS_FIRST',
        'consent_status':'CHECK_IN_ACTION_REVIEW'}


@router.get('/queue')
async def queue(q: str = Query('', max_length=100), page: int = Query(1, ge=1, le=10000),
                page_size: int = Query(25, ge=1, le=50), db=Depends(get_db), tenant=Depends(get_current_tenant)):
    org,tenant = await active_workspace(db, tenant)
    scope = lead_scope(tenant)
    if q.strip():
        literal = '%'+q.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        scope.append(or_(Lead.name.ilike(literal, escape='\\'), Lead.phone.ilike(literal, escape='\\')))
    total = await db.scalar(select(func.count()).select_from(Lead).where(*scope))
    leads = list((await db.scalars(select(Lead).where(*scope)
        .order_by(Lead.last_message_at.asc().nullsfirst(), Lead.created_at, Lead.id)
        .offset((page-1)*page_size).limit(page_size))).all())
    ids = [str(row.id) for row in leads]
    pending = list((await db.execute(select(PilotApprovalItem.lead_id,func.count()).where(
        PilotApprovalItem.organization_id == tenant.organization_id, PilotApprovalItem.lead_id.in_(ids),
        PilotApprovalItem.policy_version == POLICY_VERSION,
        PilotApprovalItem.approval_status == 'PENDING', PilotApprovalItem.expires_at > datetime.now(UTC))
        .group_by(PilotApprovalItem.lead_id))).all()) if ids else []
    reviews = dict(pending)
    return {'items':[dict(lead_view(lead), pending_reviews=reviews.get(str(lead.id),0)) for lead in leads],
        'total':total, 'page':page, 'page_size':page_size, 'as_of':datetime.now(UTC),
        'workspace':{'name':org.name, 'role':tenant.role, 'id':tenant.organization_id},
        'live_external_actions_enabled':settings.LIVE_EXTERNAL_ACTIONS_ENABLED,
        'local_simulation_enabled':bool(org.is_demo and local_simulation_enabled(tenant.organization_id)),
        'scope':'Current workspace; agents see assigned contacts; legacy unassigned contacts excluded',
        'partial':False, 'quota_status':'NOT_VERIFIED'}


@router.get('/leads/{lead_id}')
async def detail(lead_id:uuid.UUID, db=Depends(get_db), tenant=Depends(get_current_tenant)):
    org,tenant=await active_workspace(db, tenant)
    lead = await db.scalar(select(Lead).where(Lead.id == lead_id,*lead_scope(tenant)))
    if lead is None:
        raise HTTPException(404,'Contact is unavailable in your recovery queue.')
    messages = list((await db.scalars(select(ChannelMessage).where(
        ChannelMessage.organization_id == tenant.organization_id,ChannelMessage.lead_id == str(lead.id))
        .order_by(ChannelMessage.created_at.desc(),ChannelMessage.id.desc()).limit(51))).all())
    proposals = list((await db.scalars(select(PilotApprovalItem).where(
        PilotApprovalItem.organization_id == tenant.organization_id,PilotApprovalItem.lead_id == str(lead.id),
        PilotApprovalItem.policy_version == POLICY_VERSION)
        .order_by(PilotApprovalItem.submitted_at.desc()).limit(10))).all())
    consent = {}
    for channel in ['EMAIL','WHATSAPP','WEB']:
        permitted, status, reason = await ConsentGuard(db).evaluate_consent(str(lead.id),tenant.organization_id,channel)
        consent[channel] = {'permitted':permitted,'status':status.value,'reason':reason}
    return {'lead':dict(lead_view(lead),phone=lead.phone,email=lead.email),'consent':consent,
        'messages':[{'id':msg.id,'direction':msg.direction,'body':msg.content,'channel':msg.channel,
            'status':msg.delivery_status,'at':msg.created_at,'provider_id':msg.provider_message_id,
            'sent_at':msg.sent_at,'delivered_at':msg.delivered_at} for msg in messages[:50]],
        'timeline_partial':len(messages)>50,
        'proposals':[{'id':item.approval_id,'status':item.approval_status,'body':item.proposed_content,
            'reviewed_by':item.reviewed_by,'reviewed_at':item.reviewed_at,'expires_at':item.expires_at,
            'decision':json.loads(item.reasoning)} for item in proposals],
        'as_of':datetime.now(UTC),'live_external_actions_enabled':settings.LIVE_EXTERNAL_ACTIONS_ENABLED,
        'local_simulation_enabled':bool(org.is_demo and local_simulation_enabled(tenant.organization_id))}


@router.get('/visits')
async def visits(page:int=Query(1,ge=1,le=10000),db=Depends(get_db),tenant=Depends(get_current_tenant)):
    _,tenant=await active_workspace(db,tenant)
    scope=[SchedulingMeeting.organization_id == tenant.organization_id,
        SchedulingMeeting.lead_id.in_(select(Lead.id).where(*lead_scope(tenant)))]
    total=await db.scalar(select(func.count()).select_from(SchedulingMeeting).where(*scope))
    rows=list((await db.scalars(select(SchedulingMeeting).where(*scope)
        .order_by(SchedulingMeeting.start_utc.desc(),SchedulingMeeting.id).offset((page-1)*25).limit(25))).all())
    from app.modules.calendar.visit_evidence import resource_hash, summarize_evidence
    leads={str(lead.id):lead for lead in (await db.scalars(select(Lead).where(
        Lead.id.in_([row.lead_id for row in rows]),*lead_scope(tenant)))).all()} if rows else {}
    evidence=list((await db.scalars(select(VisitEvidence).where(
        VisitEvidence.organization_id == uuid.UUID(tenant.organization_id),
        VisitEvidence.meeting_id.in_([row.id for row in rows])).order_by(VisitEvidence.recorded_at.desc(),VisitEvidence.id)
        .limit(1001))).all()) if rows else []
    partial=len(evidence)>1000
    grouped={row.id:[] for row in rows}
    for event in evidence[:1000]:
        grouped[event.meeting_id].append(event)
    return {'items':[{'id':row.id,'lead_id':str(row.lead_id),'title':row.title,'status':row.status,
        'start_utc':row.start_utc,'end_utc':row.end_utc,'customer_timezone':row.customer_timezone,
        **(summarize_evidence(grouped[row.id],resource_hash(row,leads[str(row.lead_id)])) if not partial else
            {'buyer_confirmation_status':'UNKNOWN_PARTIAL_HISTORY','attendance_status':'UNKNOWN_PARTIAL_HISTORY'}),
        'calendar_sync_status':row.calendar_sync_status} for row in rows],
        'total':total,'page':page,'page_size':25,'as_of':datetime.now(UTC),'evidence_partial':partial}


async def cohort_results(db,tenant,start,end):
    org,tenant=await active_workspace(db,tenant)
    if end < start or (end-start).days > 366:
        raise HTTPException(422,'Choose a cohort window of at most367days, with end on or after start.')
    # date.max is a valid inclusive input, but has no representable next day.
    # PostgreSQL and the SQLite fixtures both store microsecond timestamps.
    upper_bound=(Lead.created_at <= datetime.combine(end,time.max,UTC) if end == date.max
        else Lead.created_at < datetime.combine(end+timedelta(days=1),time.min,UTC))
    scope=lead_scope(tenant)+[Lead.created_at >= datetime.combine(start,time.min,UTC),
        upper_bound]
    cohort=select(Lead.id).where(*scope)
    all_msg_scope=[ChannelMessage.organization_id == tenant.organization_id,
        ChannelMessage.lead_id.in_(select(cast(Lead.id,String)).where(*scope))]
    msg_scope=all_msg_scope+[ChannelMessage.provider_name != 'local_simulation']
    async def messages(*extra):
        return await db.scalar(select(func.count()).select_from(ChannelMessage).where(*msg_scope,*extra)) or 0
    outbound=[ChannelMessage.direction == 'outbound']
    delivered=['sent','delivered','read']
    total=await db.scalar(select(func.count()).select_from(Lead).where(*scope)) or 0
    confirmed_contacts=await db.scalar(select(func.count(func.distinct(ChannelMessage.lead_id))).where(
        *msg_scope,*outbound,ChannelMessage.delivery_status.in_(delivered))) or 0
    replied_contacts=await db.scalar(select(func.count(func.distinct(ChannelMessage.lead_id))).where(
        *msg_scope,ChannelMessage.direction == 'inbound')) or 0
    visits_count=await db.scalar(select(func.count()).select_from(SchedulingMeeting).where(
        SchedulingMeeting.organization_id == tenant.organization_id,SchedulingMeeting.lead_id.in_(cohort),
        SchedulingMeeting.status != 'CANCELLED',SchedulingMeeting.calendar_sync_status != 'SIMULATED')) or 0
    simulated_visits=await db.scalar(select(func.count()).select_from(SchedulingMeeting).where(
        SchedulingMeeting.organization_id == tenant.organization_id,SchedulingMeeting.lead_id.in_(cohort),
        SchedulingMeeting.status != 'CANCELLED',SchedulingMeeting.calendar_sync_status == 'SIMULATED')) or 0
    simulated_accepted=await db.scalar(select(func.count()).select_from(ChannelMessage).where(
        *all_msg_scope,ChannelMessage.provider_name == 'local_simulation',ChannelMessage.direction == 'outbound',
        ChannelMessage.delivery_status == 'accepted')) or 0
    simulated_replies=await db.scalar(select(func.count()).select_from(ChannelMessage).where(
        *all_msg_scope,ChannelMessage.provider_name == 'local_simulation',ChannelMessage.direction == 'inbound')) or 0
    # Only complete, current, non-simulated response histories can contribute
    # buyer self-report counts. No source currently proves independent attendance.
    from app.modules.calendar.visit_evidence import resource_hash, summarize_evidence
    proof=list((await db.execute(select(VisitEvidence,SchedulingMeeting,Lead)
        .join(SchedulingMeeting,VisitEvidence.meeting_id == SchedulingMeeting.id)
        .join(Lead,VisitEvidence.lead_id == Lead.id).where(*scope,
            VisitEvidence.organization_id == uuid.UUID(tenant.organization_id),
            SchedulingMeeting.organization_id == tenant.organization_id,
            SchedulingMeeting.lead_id == Lead.id,SchedulingMeeting.status != 'CANCELLED',
            VisitEvidence.is_simulated.is_(False),SchedulingMeeting.calendar_sync_status != 'SIMULATED')
        .order_by(VisitEvidence.recorded_at.desc(),VisitEvidence.id).limit(5001))).all())
    evidence_partial=len(proof)>5000
    grouped={};hashes={}
    for event,meeting,lead in proof[:5000]:
        grouped.setdefault(meeting.id,[]).append(event);hashes[meeting.id]=resource_hash(meeting,lead)
    summaries=[summarize_evidence(rows,hashes[meeting_id]) for meeting_id,rows in grouped.items()]
    buyer_confirmed=None if evidence_partial else sum(row['buyer_confirmation_status'] == 'CONFIRMED_SELF_REPORT' for row in summaries)
    buyer_attended=None if evidence_partial else sum(row['attendance_status'] == 'BUYER_SELF_REPORTED_ATTENDED' for row in summaries)
    return {'cohort_start':start,'cohort_end':end,'cohort_timezone':'UTC','as_of':datetime.now(UTC),
        'is_demo_workspace':org.is_demo,
        'simulation':{'messages_accepted':simulated_accepted,'buyer_fixture_replies':simulated_replies,'booked_visits':simulated_visits},
        'definitions':'Contacts created during the inclusive UTC window; recorded outcomes observed to as_of. Counts are not causal attribution.',
        'contacts':total,'messages_attempted':await messages(*outbound),
        'messages_accepted_only':await messages(*outbound,ChannelMessage.delivery_status.in_(['accepted','submitted','pending','queued'])),
        'messages_sent_or_better':await messages(*outbound,ChannelMessage.delivery_status.in_(delivered)),
        'messages_failed_or_suppressed':await messages(*outbound,ChannelMessage.delivery_status.in_(['failed','blocked','cancelled'])),
        'messages_unknown':await messages(*outbound,ChannelMessage.delivery_status.in_(['sending','unknown'])),
        'contacts_with_confirmed_send':confirmed_contacts,'contacts_with_any_recorded_reply':replied_contacts,
        'reply_rate_of_cohort':round(replied_contacts/total,4) if total else None,
        'booked_visits':visits_count,'buyer_confirmed_visits':buyer_confirmed,
        'buyer_self_reported_attended_visits':buyer_attended,'independently_verified_attendance':None,
        'evidence_partial':evidence_partial,
        'provider_cost':None,'cost_currency':None,'roi':None,'quota_status':'NOT_VERIFIED',
        'limitations':['Buyer link responses are self-reports. Simulated, stale and disputed attendance evidence does not establish independent attendance.',
            'Provider cost, quota readiness and attributable revenue are unverified. No ROI estimate is asserted.']}


@router.get('/results')
async def results(start:date,end:date,db=Depends(get_db),tenant=Depends(get_current_tenant)):
    return await cohort_results(db,tenant,start,end)


@router.get('/results.csv')
async def export_results(start:date,end:date,idempotency_key:str|None=Header(default=None,alias='Idempotency-Key'),
                         db=Depends(get_db),tenant=Depends(get_current_tenant)):
    from app.modules.follow_up.export_budget import bounded_export
    async def generate():
        data=await cohort_results(db,tenant,start,end)
        output=io.StringIO(newline='');writer=csv.writer(output)
        writer.writerow(['metric','value','basis'])
        for key,value in data.items():
            if not isinstance(value,(list,dict)):
                writer.writerow([sanitize_csv_cell(key),sanitize_csv_cell('UNKNOWN' if value is None else value),
                    'RECORDED_LOCAL_DATA; NOT_CAUSAL_ATTRIBUTION'])
            elif key=='simulation':
                for metric,number in value.items():
                    writer.writerow([sanitize_csv_cell('simulation.'+metric),sanitize_csv_cell(number),'SIMULATED_LOCAL_ONLY'])
        return output.getvalue(),data['contacts']
    return await bounded_export(db,tenant,start,end,idempotency_key,generate)
