"""Versioned import postimages and authorized read-only observations.

Hashes cover lead columns only. They do not prove independent source authority,
cryptographic immutability, side-effect eligibility or complete compensation.
No method reverses a batch, edits a contact or backfills historical lineage.
"""
import re
import uuid
from datetime import UTC, datetime

from sqlalchemy import String, cast, func, literal, select, union_all
from sqlalchemy.orm import aliased

from app.infrastructure.security.lead_read_access import denied
from app.models.audit_log import AuditLog
from app.models.ingestion_models import LeadImportBatch
from app.models.communication_models import ChannelMessage
from app.models.crm_models import Activity, Task
from app.models.follow_up import FollowUp
from app.models.follow_up_models import FollowUpEnrollment, FollowUpExecution
from app.models.identity_models import Identity, IdentityLink
from app.models.memory_models import MemoryRecord
from app.models.outbox_models import OutboxEvent, OutboxStatus
from app.models.lead import Lead
from app.modules.revenue_intelligence.access import WorkspaceReport
from app.modules.sales_action.approval_store import fingerprint

LINEAGE_VERSION = 'recovery-import-postimage-v1'


def column_names():
    return sorted(attribute.key for attribute in Lead.__mapper__.column_attrs)


def row_digest(lead):
    return fingerprint({'version':LINEAGE_VERSION,
        'columns':{name:getattr(lead,name) for name in column_names()}})


class ImportLineageService(WorkspaceReport):
    async def capture(self, organization_id, imported_ids):
        """Observe only IDs accepted by the server's create-only CSV caller."""
        org_id, _ = await self._require_report(organization_id)
        ids = [uuid.UUID(str(value)) for value in imported_ids]
        if len(ids) != len(set(ids)):
            raise ValueError('Imported identifiers cannot be reconciled')
        rows = (await self.db.scalars(select(Lead).where(Lead.organization_id==org_id,
            Lead.id.in_(ids),Lead.deleted_at.is_(None)).with_for_update(read=True)
            .execution_options(populate_existing=True))).all() if ids else []
        if {row.id for row in rows} != set(ids):
            raise ValueError('Imported contacts cannot be reconciled to the selected workspace')
        return {'version':LINEAGE_VERSION,'column_names':column_names(),
            'created_digests':{str(row.id):row_digest(row) for row in sorted(rows,key=lambda row:str(row.id))},
            'captured_at_utc':datetime.now(UTC).isoformat(), 'scope':'LEAD_COLUMNS_ONLY',
            'effect_review_status':'NOT_EVALUATED'}

    async def assess(self, organization_id, batch_id):
        org_id, _ = await self._require_report(organization_id)
        batch_id = str(uuid.UUID(str(batch_id)))
        batch = await self.db.scalar(select(LeadImportBatch).where(LeadImportBatch.id==batch_id,
            LeadImportBatch.organization_id==str(org_id)).with_for_update(read=True)
            .execution_options(populate_existing=True))
        if batch is None:
            raise denied(404,'Import batch unavailable in the selected workspace')
        audits = (await self.db.scalars(select(AuditLog).where(AuditLog.organization_id==org_id,
            AuditLog.action=='recovery.permissioned_import',AuditLog.resource_type=='lead_import_batch',
            AuditLog.resource_id==batch_id).with_for_update(read=True)
            .execution_options(populate_existing=True))).all()
        unavailable = 'Import lineage unavailable; historical or inconsistent evidence cannot be reconstructed as an original postimage.'
        if batch.status != 'completed' or len(audits) != 1:
            raise denied(503,unavailable)
        values = audits[0].new_values
        if not isinstance(values,dict):
            raise denied(503,unavailable)
        lineage = values.get('lineage')
        result = values.get('result')
        if not isinstance(lineage,dict) or not isinstance(result,dict):
            raise denied(503,unavailable)
        digests = lineage.get('created_digests')
        recorded_ids = result.get('imported_ids')
        if (lineage.get('version') != LINEAGE_VERSION or lineage.get('column_names') != column_names()
            or lineage.get('scope') != 'LEAD_COLUMNS_ONLY' or not isinstance(digests,dict)
            or not isinstance(recorded_ids,list) or result.get('batch_id') != batch_id
            or type(result.get('imported_count')) is not int):
            raise denied(503,unavailable)
        try:
            ids = [uuid.UUID(str(value)) for value in recorded_ids]
        except (ValueError,TypeError,AttributeError):
            raise denied(503,unavailable) from None
        if (len(ids) != len(set(ids)) or set(digests) != {str(value) for value in ids}
            or result['imported_count'] != len(ids) or batch.processed_records != len(ids)
            or any(not isinstance(value,str) or re.fullmatch(r'[0-9a-f]{64}',value) is None for value in digests.values())):
            raise denied(503,unavailable)
        rows = (await self.db.scalars(select(Lead).where(Lead.organization_id==org_id,
            Lead.id.in_(ids),Lead.deleted_at.is_(None)).with_for_update(read=True)
            .execution_options(populate_existing=True))).all() if ids else []
        try:
            changed = sum(row_digest(row) != digests[str(row.id)] for row in rows)
        except (TypeError,ValueError):
            raise denied(503,unavailable) from None
        return {'batch_id':batch_id,'lineage_status':'RECORDED_POSTIMAGE',
            'lineage_version':LINEAGE_VERSION,'recorded_imported_rows':len(ids),
            'matched_rows':len(rows)-changed,'changed_rows':changed,'missing_rows':len(ids)-len(rows),
            'scope':'ACTIVE_LEAD_COLUMNS_IN_SELECTED_WORKSPACE',
            'related_record_observations':await self._observe_related_records(org_id,ids),
            'effect_review_status':'NOT_EVALUATED','reversal_status':'UNAVAILABLE',
            'reason':'Row hashes do not evaluate contact activity, queued or in-flight work, consent, retention or compensation.'}


    async def _observe_related_records(self, org_id, imported_ids):
        """Called only after current authority and original receipt validation.

        One statement snapshot for fixed named-table counts. This neither claims
        workers nor proves when/why an association or shared identity was created.
        """
        org=str(org_id)
        active=select(Lead.id).where(Lead.organization_id==org_id,
            Lead.id.in_(imported_ids),Lead.deleted_at.is_(None)).cte('import_active_leads')
        uuid_ids=select(active.c.id)
        string_ids=select(cast(active.c.id,String))
        definitions=[
            ('tasks',Task,[Task.organization_id==org,Task.lead_id.in_(uuid_ids)]),
            ('activities',Activity,[Activity.organization_id==org,Activity.lead_id.in_(uuid_ids)]),
            ('legacy_followups',FollowUp,[FollowUp.lead_id.in_(uuid_ids)]),
            ('followup_executions',FollowUpExecution,[FollowUpExecution.organization_id==org,
                FollowUpExecution.lead_id.in_(string_ids)]),
            ('followup_enrollments',FollowUpEnrollment,[FollowUpEnrollment.organization_id==org,
                FollowUpEnrollment.lead_id.in_(string_ids)]),
            ('channel_messages',ChannelMessage,[ChannelMessage.organization_id==org,
                ChannelMessage.lead_id.in_(string_ids)]),
            ('memory_records',MemoryRecord,[MemoryRecord.organization_id==org,MemoryRecord.lead_id.in_(string_ids)]),
            ('identity_links',IdentityLink,[IdentityLink.organization_id==org,IdentityLink.lead_id.in_(string_ids)]),
            ('outbox_events',OutboxEvent,[OutboxEvent.tenant_id==org,OutboxEvent.aggregate_id.in_(string_ids)]),
            ('outbox_unfinished_events',OutboxEvent,[OutboxEvent.tenant_id==org,
                OutboxEvent.aggregate_id.in_(string_ids),OutboxEvent.status!=OutboxStatus.PROCESSED]),
        ]
        queries=[select(literal(name).label('category'),func.count().label('records'))
            .select_from(model).where(*conditions) for name,model,conditions in definitions]
        linked=select(Identity.id.label('identity_id')).join(IdentityLink,IdentityLink.identity_id==Identity.id).where(
            Identity.organization_id==org,IdentityLink.organization_id==org,
            IdentityLink.lead_id.in_(string_ids)).distinct().cte('import_linked_identities')
        queries.append(select(literal('linked_identities').label('category'),func.count().label('records'))
            .select_from(linked))
        other_link=aliased(IdentityLink)
        other_lead=aliased(Lead)
        shared=select(1).select_from(other_link).join(other_lead,other_link.lead_id==cast(other_lead.id,String)).where(
            other_link.identity_id==linked.c.identity_id,other_link.organization_id==org,
            other_link.is_active.is_(True),other_lead.organization_id==org_id,
            other_lead.deleted_at.is_(None),other_lead.id.not_in(uuid_ids)).exists()
        queries.append(select(literal('linked_identities_with_other_active_leads').label('category'),
            func.count().label('records')).select_from(linked).where(shared))
        result=await self.db.execute(union_all(*queries))
        return {'version':'import-related-counts-v1','coverage':'PARTIAL_NAMED_TABLES',
            'scope':'ACTIVE_IMPORTED_LEADS_IN_SELECTED_WORKSPACE',
            'consistency':'ONE_STATEMENT_SNAPSHOT; NOT_A_WORKER_FENCE',
            'causality':'ASSOCIATIONS_ONLY; NOT_PROOF_CREATED_BY_IMPORT',
            'counts':{category:int(count) for category,count in result.all()},
            'unassessed':['PREEXISTING_ROW_MUTATIONS','UNLINKED_NOTIFICATIONS',
                'BROKER_OR_EXTERNAL_QUEUES','IN_FLIGHT_PROVIDER_WORK','OTHER_TABLES_RETENTION_AND_COMPENSATION']}
