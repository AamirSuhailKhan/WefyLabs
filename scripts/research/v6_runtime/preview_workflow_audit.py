"""Read-only selected postconditions for the owned synthetic import/evidence run."""
import hashlib
import json
from pathlib import Path
import subprocess

from preview_api_runtime import LABEL, clean_environment, docker

AUDIT = r'''
import asyncio,json,sys,uuid
from urllib.parse import urlsplit
from sqlalchemy import select,func,text
import app.models
from app.config import settings
from app.database import AsyncSessionLocal,engine
from app.models.organization import Organization
from app.models.lead import Lead
from app.models.ingestion_models import LeadImportBatch
from app.models.audit_log import AuditLog
from app.models.calendar_models import SchedulingMeeting,VisitEvidence
from app.models.global_models import ConsentRecord
from app.models.follow_up_models import CommunicationConsent
from app.models.follow_up import FollowUp
from app.models.outbox_models import OutboxEvent
from app.models.communication_models import ChannelMessage,OutboundQueue
from app.modules.autonomous_loop.phase2c_durable_models import PilotApprovalItem
p=json.load(sys.stdin);f=p['fixture'];w=p['workflow']
assert urlsplit(settings.DATABASE_URL).hostname=='postgres'
assert settings.APPLICATION_PROFILE=='recovery_preview' and not settings.LIVE_EXTERNAL_ACTIONS_ENABLED
async def audit():
    checks={}
    async with AsyncSessionLocal.begin() as db:
        assert db.bind.dialect.name=='postgresql'
        await db.execute(text('SET TRANSACTION READ ONLY'))
        checks['read_only_transaction']=await db.scalar(text('SHOW transaction_read_only'))=='on'
        orgs=[uuid.UUID(value) for value in f['org_ids']]
        records=list((await db.scalars(select(Organization).where(Organization.id.in_(orgs)))).all())
        checks['owned_synthetic_namespaces']=len(records)==3 and all(row.is_demo and
            row.settings.get('v6_fixture_run')==f['run_id'] for row in records)
        counts=[await db.scalar(select(func.count()).select_from(Lead).where(Lead.organization_id==oid)) for oid in orgs]
        checks['exact_scoped_contact_counts']=counts==[2,1,1]
        batches=list((await db.scalars(select(LeadImportBatch).where(LeadImportBatch.organization_id.in_(f['org_ids'])))).all())
        checks['one_balanced_completed_import']=len(batches)==1 and batches[0].id==w['batch_id'] and (
            batches[0].total_records,batches[0].processed_records,batches[0].duplicate_records,
            batches[0].failed_records,batches[0].status)==(2,1,1,0,'completed')
        rows=list((await db.scalars(select(AuditLog).where(AuditLog.organization_id==orgs[0],
            AuditLog.action=='recovery.permissioned_import',AuditLog.resource_id==w['batch_id']))).all())
        checks['one_attested_receipt_audit']=len(rows)==1 and rows[0].new_values['authorized_source'] is True and (
            rows[0].new_values['result']['imported_ids']==w['imported_ids'] and
            rows[0].new_values['result']['outreach_consent']=='NOT_GRANTED_BY_IMPORT')
        imported=await db.get(Lead,uuid.UUID(w['imported_ids'][0]))
        checks['new_contact_owner_and_unknown_budget']=imported.organization_id==orgs[0] and str(imported.broker_id)==f['actor_ids'][0] and (
            imported.budget_currency is None and imported.budget_min is None and imported.budget_max is None)
        checks['no_selected_consent_records']=not await db.scalar(select(func.count()).select_from(ConsentRecord).where(
            ConsentRecord.lead_id==imported.id)) and not await db.scalar(select(func.count()).select_from(CommunicationConsent).where(
            CommunicationConsent.lead_id==str(imported.id)))
        checks['no_imported_followups']=not await db.scalar(select(func.count()).select_from(FollowUp).where(FollowUp.lead_id==imported.id))
        checks['no_scoped_outbound_messages']=not await db.scalar(select(func.count()).select_from(ChannelMessage).where(
            ChannelMessage.organization_id.in_(f['org_ids']),ChannelMessage.direction=='outbound'))
        checks['no_scoped_dispatch_queue']=not await db.scalar(select(func.count()).select_from(OutboundQueue).where(
            OutboundQueue.organization_id.in_(f['org_ids'])))
        if w.get('draft_action_id'):
            proposal=await db.scalar(select(PilotApprovalItem).where(PilotApprovalItem.approval_id==w['draft_action_id'],
                PilotApprovalItem.organization_id==f['org_ids'][0],PilotApprovalItem.lead_id==f['lead_ids'][0]))
            checks['internal_draft_remains_unapproved_and_cancelled_by_pause']=bool(proposal and not proposal.is_approved
                and proposal.approval_status=='CANCELLED' and proposal.reviewed_by is None)
        events=list((await db.scalars(select(OutboxEvent).where(OutboxEvent.tenant_id==str(orgs[0]),
            OutboxEvent.event_type=='domain_event.dispatch'))).all())
        checks['single_observational_import_fact']=len(events)==1 and events[0].payload['event_type']=='LeadImported'
        visits=list((await db.scalars(select(SchedulingMeeting).where(SchedulingMeeting.organization_id.in_(f['org_ids'])))).all())
        checks['only_seeded_simulated_visit']=len(visits)==1 and visits[0].id==w['meeting_id'] and visits[0].calendar_sync_status=='SIMULATED'
        evidence=list((await db.scalars(select(VisitEvidence).where(VisitEvidence.meeting_id==w['meeting_id']))).all())
        if w.get('buyer_evidence_ids'):
            buyer=[row for row in evidence if row.source=='BUYER_LINK_SELF_REPORT']
            checks['one_use_simulated_buyer_attendance_report']=len(evidence)==3 and len(buyer)==1 and (
                set(row.id for row in buyer)==set(w['buyer_evidence_ids']) and
                {row.kind for row in buyer}=={'BUYER_NOT_ATTENDED'} and
                all(row.is_simulated and row.organization_id==orgs[0] for row in buyer))
            evidence=[row for row in evidence if row.source=='HUMAN_AGENT']
        checks['two_retained_agent_reports_with_correction']=len(evidence)==2 and set(row.id for row in evidence)==set(w['evidence_ids']) and (
            all(row.source=='HUMAN_AGENT' and row.is_simulated and row.organization_id==orgs[0] for row in evidence) and
            sum(row.supersedes_id is not None for row in evidence)==1 and
            {row.kind for row in evidence}=={'AGENT_ATTENDED','AGENT_NOT_ATTENDED'})
    await engine.dispose()
    return {'successful':all(checks.values()),'checks':checks,
        'scope':'Selected read-only SQL postconditions only; retained synthetic data, no task execution/complete graph/erasure/rights or release certificate.'}
print('WORKFLOW_AUDIT_RESULT='+json.dumps(asyncio.run(audit())))
'''


compile(AUDIT, __file__+':child', 'exec')


def audit_workflow(runtime, fixture, workflow, *, fixture_run_id=None):
    current = json.loads(docker('inspect', runtime.name))[0]
    if (current['Config']['Labels'].get('wefylabs.v6.workspace') != LABEL
            or current['Config']['Labels'].get('wefylabs.v6.run') != runtime.run_id):
        raise RuntimeError('Audit target ownership differs')
    payload = {'fixture': fixture | {'run_id': fixture_run_id or runtime.run_id}, 'workflow': workflow}
    process = subprocess.run(['docker', 'exec', '-i', runtime.name, 'python', '-c', AUDIT],
                             input=json.dumps(payload), env=clean_environment(), capture_output=True,
                             text=True, encoding='utf-8', errors='replace', timeout=60)
    lines = [line.split('=', 1)[1] for line in process.stdout.splitlines() if line.startswith('WORKFLOW_AUDIT_RESULT=')]
    if process.returncode or len(lines) != 1:
        raise RuntimeError('Read-only workflow audit failed; no raw logs printed')
    return json.loads(lines[0]) | {'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                                 'audit_code_sha256': hashlib.sha256(AUDIT.encode()).hexdigest()}
