import uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from app.dependencies import get_db, get_current_broker, get_current_tenant
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.audit_log import AuditLog
from app.models.follow_up_models import CommunicationConsent
from app.models.global_models import ConsentRecord
from app.infrastructure.security.tenant_scope import tenant_owned

router = APIRouter(prefix="/compliance", tags=["Privacy and security evidence"], dependencies=[Depends(get_current_tenant)])

# --- Schemas ---
class AuditLogResponse(BaseModel):
    id: str
    actor_email: str
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: str

class GDPRExportRequest(BaseModel):
    lead_id: uuid.UUID

class GDPRExportResponse(BaseModel):
    lead_id: str
    name: Optional[str]
    phone: str
    country_code: str
    source: str
    pipeline_stage: str
    exported_at: str

class GDPRForgetRequest(BaseModel):
    lead_id: uuid.UUID

class SecurityStatusResponse(BaseModel):
    soc2_readiness: str
    iso27001_readiness: str
    encryption_at_rest: str
    encryption_in_transit: str
    rate_limiting: str
    backup_status: str
    tenant_isolation: str


# --- Endpoints ---

@router.get("/security-status", response_model=SecurityStatusResponse)
async def get_enterprise_security_status(
    current_broker: Broker = Depends(get_current_broker)
):
    """No deployment or independent certification evidence is inferred from source code."""
    return SecurityStatusResponse(
        soc2_readiness="UNKNOWN",
        iso27001_readiness="UNKNOWN",
        encryption_at_rest="UNKNOWN",
        encryption_in_transit="UNKNOWN",
        rate_limiting="UNKNOWN",
        backup_status="UNKNOWN",
        tenant_isolation="UNKNOWN"
    )


@router.get("/audit-logs", response_model=List[AuditLogResponse])
async def get_audit_logs(
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns existing actor-scoped audit records; no certification is inferred.
    """
    stmt = (
        select(AuditLog)
        .where(AuditLog.actor_id == current_broker.id)
        .order_by(AuditLog.created_at.desc())
        .limit(100)
    )
    res = await db.execute(stmt)
    logs = res.scalars().all()

    return [
        AuditLogResponse(
            id=str(l.id),
            actor_email=current_broker.email,
            action=l.action,
            resource_type=l.resource_type,
            resource_id=l.resource_id,
            ip_address=l.ip_address,
            created_at=l.created_at.isoformat() if l.created_at else ""
        )
        for l in logs
    ]


@router.post("/gdpr/export", response_model=GDPRExportResponse)
async def export_lead_gdpr_data(
    req: GDPRExportRequest,
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """
    Exports a limited lead summary, not a complete data-subject export.
    """
    stmt = select(Lead).where(Lead.id == req.lead_id, Lead.broker_id == current_broker.id,
                             tenant_owned(Lead, current_broker.organization_id or current_broker.id, current_broker.id))
    res = await db.execute(stmt)
    lead = res.scalars().first()

    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found or unauthorized")

    # Record Audit Log for GDPR Data Export
    audit = AuditLog(
        actor_id=current_broker.id,
        action="gdpr.export",
        resource_type="lead",
        resource_id=str(lead.id)
    )
    db.add(audit)
    await db.commit()

    return GDPRExportResponse(
        lead_id=str(lead.id),
        name=lead.name,
        phone=lead.phone,
        country_code=getattr(lead, "country_code", "IN") or "IN",
        source=lead.source,
        pipeline_stage=lead.pipeline_stage.value if hasattr(lead.pipeline_stage, "value") else str(lead.pipeline_stage),
        exported_at=lead.updated_at.isoformat() if lead.updated_at else ""
    )


@router.post("/gdpr/forget", status_code=status.HTTP_200_OK)
async def forget_lead_gdpr_data(
    req: GDPRForgetRequest,
    current_broker: Broker = Depends(get_current_broker),
    db: AsyncSession = Depends(get_db)
):
    """
    Suppresses the local lead and reports a partial erasure operation.
    Linked records, retention/holds, backups and providers require separate review.
    """
    stmt = select(Lead).where(Lead.id == req.lead_id, Lead.broker_id == current_broker.id,
                             tenant_owned(Lead, current_broker.organization_id or current_broker.id, current_broker.id))
    res = await db.execute(stmt)
    lead = res.scalars().first()

    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found or unauthorized")

    now = datetime.now(timezone.utc)
    organization_id = uuid.UUID(str(current_broker.organization_id or current_broker.id))
    # Stop local use immediately. This is not a legal determination or a full erasure.
    lead.name = "Anonymized GDPR Subject"
    lead.phone = "erased:" + lead.id.hex[:12]
    lead.email = None
    lead.notes = []
    lead.pipeline_stage = "do_not_contact"
    lead.deleted_at = now
    await db.execute(update(CommunicationConsent).where(
        CommunicationConsent.lead_id == str(lead.id),
        CommunicationConsent.organization_id == str(organization_id),
    ).values(status="OPTED_OUT", withdrawn_timestamp=now))
    suppression = (await db.execute(select(CommunicationConsent).where(
        CommunicationConsent.lead_id == str(lead.id),
        CommunicationConsent.organization_id == str(organization_id),
        CommunicationConsent.channel == "ALL", CommunicationConsent.purpose == "ALL",
    ))).scalar_one_or_none()
    if suppression is None:
        db.add(CommunicationConsent(lead_id=str(lead.id), organization_id=str(organization_id),
                                   channel="ALL", purpose="ALL", status="OPTED_OUT",
                                   source="ERASURE_REQUEST", withdrawn_timestamp=now))
    await db.execute(update(ConsentRecord).where(
        ConsentRecord.lead_id == lead.id, ConsentRecord.organization_id == organization_id,
    ).values(status="WITHDRAWN", withdrawn_at=now))

    # Audit Log
    audit = AuditLog(
        actor_id=current_broker.id,
        action="gdpr.forget",
        resource_type="lead",
        resource_id=str(lead.id)
    )
    db.add(audit)
    await db.commit()

    return {
        "status": "PARTIAL",
        "lead_id": str(lead.id),
        "completed_scopes": ["lead_contact_fields_anonymized", "lead_suppressed", "local_consent_withdrawn"],
        "incomplete_reasons": ["Linked data, files and pending exports require scoped review",
                               "Retention and legal-hold obligations require review",
                               "Backups and third-party deletion have not been verified"],
        "message": "Local contact fields were anonymized and contact suppressed; full erasure is not complete.",
    }
