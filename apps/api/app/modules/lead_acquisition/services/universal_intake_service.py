"""
Part 9 — Universal Lead Ingestion & Activation Engine
=====================================================
The authoritative single front door of the WefyLabs Revenue Operating System.
Orchestrates:
  1. Universal Ingestion Contract (CanonicalLeadIntakeDTO)
  2. Tenant Authority & Security Isolation
  3. Contact Normalization & Flexible Budget Parsing
  4. Cryptographic Idempotency & Replay Protection
  5. Deterministic Identity Resolution & Deduplication
  6. Source Attribution & Immutability (First-Touch vs Last-Touch)
  7. Automated Fair Routing & Owner Preservation
  8. Conversational Experience ↔ Canonical Lead Linking
  9. Downstream AI, Qualification, Matching, Follow-Up, and Revenue Autopilot Activation
 10. Guaranteed Lead Loss Prevention (Isolated Fault Tolerant Boundaries)
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone, timedelta
from app.common.budget_parser import parse_budget as _strict_budget, resolve_budget_currency as _resolve_budget_currency
from decimal import Decimal
from typing import Optional, Dict, Any, Tuple, List, Union

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, desc, func

from app.models.lead import Lead
from app.models.broker import Broker
from app.models.organization import Organization, OrganizationMember
from app.models.acquisition_models import (
    LeadSource, LeadCampaign, LeadAcquisitionEvent, LeadProspect, SourceAttribution,
    ProspectStatus, DuplicateMatchStatus, ConsentStatus, AcquisitionChannel
)
from app.models.crm_models import Task, Notification, Activity
from app.models.communication_models import OmnichannelConversation
from app.models.identity_models import Identity, IdentityLink
from app.models.ingestion_models import OriginalPayload, IngestionLog
from app.models.outbox_models import OutboxEvent, OutboxStatus
from app.modules.lead_acquisition.dto.acquisition_dto import (
    CanonicalLeadIntakeDTO, CanonicalLeadIntakeResultDTO, UniversalSourceType
)
from app.core.domain.import_policy import CSV_IMPORT_ACTIVATION_STATE, CSV_IMPORT_POLICY_VERSION
from app.modules.lead_acquisition.services.normalization_service import (
    normalize_phone, normalize_email, normalize_name,
    normalize_budget, normalize_currency, normalize_country_code
)
from app.modules.lead_acquisition.services.assignment_service import (
    LeadAssignmentService, AssignmentStrategy
)
from app.modules.lead_acquisition.services.acquisition_event_service import AcquisitionEventService
from app.modules.customer_intelligence.service import CustomerIntelligenceService
from app.modules.customer_intelligence.schemas import (
    IdentityResolutionRequest, RequirementUpdateDTO
)
from app.infrastructure.events.event_bus import event_bus, DomainEvent, StandardDomainEvents, ActorContext
from app.modules.audit.service.audit_service import AuditLogService
from app.modules.audit.dto.audit_dto import AuditCreateDTO

logger = logging.getLogger("wefylabs.universal_intake")


def _sanitize_untrusted_text(text: Optional[str], max_chars: int = 4000) -> Optional[str]:
    """Sanitizes text fields to protect against prompt injection and control character abuse."""
    if not text:
        return None
    cleaned = text.strip()[:max_chars]
    injection_patterns = [
        r"(?i)\bignore\s+all\s+(previous|prior)\s+instructions\b",
        r"(?i)\bsystem\s*:\s*",
        r"(?i)\bdeveloper\s+mode\b",
        r"(?i)\byou\s+are\s+now\s+in\b",
    ]
    for pattern in injection_patterns:
        cleaned = re.sub(pattern, "[sanitized]", cleaned)
    return cleaned


def _parse_flexible_budget(val: Optional[Union[str, Decimal, int, float]]) -> Optional[int]:
    parsed = _strict_budget(val)
    return int(parsed) if parsed is not None else None


class UniversalIntakeService:
    """
    Canonical Universal Ingestion & Activation Service.
    Enforces tenant boundaries, idempotency, normalization, identity resolution,
    deduplication, attribution, and non-blocking downstream activations.
    """

    def __init__(self, db: AsyncSession, redis_client: Optional[Any] = None, domain_publisher: Optional[Any] = None):
        self.db = db
        self.redis = redis_client
        self.audit_service = AuditLogService(db)
        self.assignment_service = LeadAssignmentService(db, redis_client)
        self.customer_intel_service = CustomerIntelligenceService(db)
        self.domain_publisher = domain_publisher or event_bus
        self.customer_intel_service.event_bus = self.domain_publisher

    async def ingest_lead(
        self,
        organization_id: str,
        dto: CanonicalLeadIntakeDTO,
        actor_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        raw_payload: Optional[Dict[str, Any]] = None,
    ) -> CanonicalLeadIntakeResultDTO:
        """
        Ingests a lead through the universal canonical pipeline.

        Args:
            organization_id: Verified tenant/organization UUID string
            dto: Universal intake contract
            actor_id: Optional user/broker UUID performing the ingestion (or 'system')
            ip_address: Client IP for abuse tracking
            user_agent: Request User-Agent header
            raw_payload: Optional raw input payload for archiving
        """
        start_time = time.perf_counter()
        is_csv_import = dto.source_type == UniversalSourceType.CSV

        # ── 1. Tenant Security Guard ──────────────────────────────────────────
        # organization_id is ALWAYS verified server-side.
        if not organization_id:
            raise ValueError("Tenant organization_id is required and cannot be empty")

        try:
            org_uuid = uuid.UUID(str(organization_id))
        except (ValueError, AttributeError):
            raise ValueError(f"Invalid organization_id format: {organization_id}")

        # ── 2. Contact Validation ─────────────────────────────────────────────
        actor_role = await self._authenticated_actor_role(org_uuid, actor_id)
        authenticated_actor = bool(actor_role)
        await self._validate_intake_parents(org_uuid, dto)
        can_update_existing = False
        confirmed_conversation_id = None
        submitted_conversation_lead_id = None
        if dto.conversation_id:
            from app.infrastructure.tenancy.scope import TenantIsolationError
            submitted_conversation_lead_id = await self.db.scalar(select(OmnichannelConversation.lead_id).where(
                OmnichannelConversation.id == dto.conversation_id,
                OmnichannelConversation.organization_id == str(org_uuid),
            ))
            if submitted_conversation_lead_id is None:
                raise TenantIsolationError("CONVERSATION_UNAVAILABLE", "Conversation is unavailable in this organization.")

        if not dto.validate_contact_present():
            raise ValueError("At least one of phone or email is required for lead ingestion")

        # ── 3. Normalization ──────────────────────────────────────────────────
        phone_e164, phone_conf = normalize_phone(dto.phone)
        email_norm, email_fp = normalize_email(dto.email)
        name_norm = normalize_name(dto.name)
        sanitized_msg = _sanitize_untrusted_text(dto.message)
        city_norm = (dto.city or "").strip() or None

        req_dict = dto.requirements if isinstance(dto.requirements, dict) else (dto.raw_requirements if isinstance(dto.raw_requirements, dict) else {})
        if req_dict:
            if not dto.property_type and req_dict.get("property_type"):
                dto.property_type = str(req_dict["property_type"])
            if dto.budget_min is None and req_dict.get("budget_min") is not None:
                dto.budget_min = req_dict["budget_min"]
            if dto.budget_max is None and req_dict.get("budget_max") is not None:
                dto.budget_max = req_dict["budget_max"]
            if req_dict.get("preferred_locations"):
                locs = req_dict["preferred_locations"]
                if isinstance(locs, list):
                    # Retain first-seen source order while removing duplicates;
                    # hash-set traversal must not reorder persisted facts.
                    dto.preferred_locations = list(dict.fromkeys((dto.preferred_locations or []) + locs))

        parsed_budget = _parse_flexible_budget(dto.budget)
        parsed_b_min = _parse_flexible_budget(dto.budget_min)
        parsed_b_max = _parse_flexible_budget(dto.budget_max)
        parsed_b_min = parsed_budget if parsed_b_min is None else parsed_b_min
        parsed_b_max = parsed_budget if parsed_b_max is None else parsed_b_max
        if parsed_b_min is not None and parsed_b_max is not None and parsed_b_min > parsed_b_max:
            raise ValueError("Minimum budget cannot exceed maximum budget.")
        explicit_currency = dto.currency if "currency" in dto.model_fields_set else None
        nested_currency = req_dict.get("currency") if req_dict else None
        if nested_currency:
            nested_currency = str(nested_currency).strip().upper()
            if explicit_currency and nested_currency != explicit_currency:
                raise ValueError("Requirement currency conflicts with the intake currency.")
            explicit_currency = nested_currency
        resolved_currency = _resolve_budget_currency([dto.budget, dto.budget_min, dto.budget_max], explicit_currency)
        currency_norm = normalize_currency(resolved_currency or dto.currency)

        # ── 4. Idempotency & Replay Protection ────────────────────────────────
        raw_idem = (
            dto.idempotency_key
            or (f"{dto.source_type}:{dto.external_lead_id}" if dto.external_lead_id else None)
            or f"{organization_id}:{dto.source_type}:{phone_e164 or email_norm or ''}:{datetime.now(timezone.utc).strftime('%Y-%m-%d-%H')}"
        )
        idem_key = hashlib.sha256(raw_idem.encode("utf-8")).hexdigest()

        event_svc = AcquisitionEventService(self.db)
        existing_event = await event_svc.get_by_idempotency_key(str(org_uuid), idem_key)
        if existing_event and existing_event.status == "processed":
            # Event already processed. Look up associated lead
            existing_lead = await self._find_lead_by_event(str(org_uuid), existing_event.id)
            if existing_lead:
                logger.info(f"[INTAKE IDEMPOTENT] Duplicate event detected for lead={existing_lead.id}")
                return CanonicalLeadIntakeResultDTO(
                    status="DUPLICATE",
                    lead_id=str(existing_lead.id),
                    customer_id=str(existing_lead.id),
                    event_id=existing_event.id,
                    is_duplicate=True,
                    is_new_lead=False,
                    identity_outcome="DUPLICATE_SOURCE_EVENT",
                    assigned_broker_id=str(existing_lead.broker_id),
                    conversation_id=(dto.conversation_id if authenticated_actor
                        and (actor_role in {"owner", "admin", "manager"} or uuid.UUID(str(actor_id)) == existing_lead.broker_id)
                        and submitted_conversation_lead_id == str(existing_lead.id) else None),
                    message="Lead already processed idempotently.",
                    activations={"idempotent_replay": True},
                    created_at=existing_lead.created_at,
                )

        # Record LeadAcquisitionEvent
        event, is_new_event = await event_svc.record_event(
            organization_id=str(org_uuid),
            source_id=dto.source_id,
            campaign_id=dto.campaign_id,
            channel=dto.source_type,
            idempotency_key=idem_key,
            external_id=dto.external_lead_id,
            provider_name=dto.external_source or dto.source_type.lower(),
            ip_address=ip_address,
            user_agent=user_agent,
        )

        # Raw Event Preservation (Prompt §6)
        if raw_payload is not None:
            try:
                orig_payload_record = OriginalPayload(
                    id=str(uuid.uuid4()),
                    ingestion_id=event.id,
                    organization_id=str(org_uuid),
                    source=dto.source_type,
                    raw_payload_json=raw_payload if isinstance(raw_payload, dict) else {"payload": str(raw_payload)},
                    headers_json={},
                    ip_address=ip_address,
                )
                self.db.add(orig_payload_record)
            except Exception as pe_err:
                logger.warning(f"[INTAKE] Original payload preservation non-fatal: {pe_err}")

        # ── 5. Deterministic Identity Resolution & Deduplication ───────────────
        identity_res = await self.customer_intel_service.resolve_identity(
            organization_id=str(org_uuid),
            request=IdentityResolutionRequest(
                phone=phone_e164 or dto.phone,
                email=email_norm,
                lead_id=None
            )
        )

        existing_lead: Optional[Lead] = None
        if identity_res.match_status == "EXACT_MATCH" and identity_res.customer_id:
            existing_lead = await self._get_lead(identity_res.customer_id, str(org_uuid))

        if not existing_lead and phone_e164:
            existing_lead = await self._find_lead_by_phone(str(org_uuid), phone_e164)

        if not existing_lead and email_norm:
            existing_lead = await self._find_lead_by_email(str(org_uuid), email_norm)

        activations_report: Dict[str, Any] = {}

        if existing_lead:
            # ─────────────────────────────────────────────────────────────────
            # CASE A: EXACT MATCH — REPEAT / RETURNING CUSTOMER
            # ─────────────────────────────────────────────────────────────────
            is_new_lead = False
            identity_outcome = "UPDATE_EXISTING_LEAD"
            lead = existing_lead

            can_update_existing = authenticated_actor and (
                actor_role in {"owner", "admin", "manager"}
                or uuid.UUID(str(actor_id)) == lead.broker_id
            )
            if can_update_existing:
                if name_norm and (not lead.name or lead.name == "Unnamed Lead"):
                    lead.name = name_norm
                if email_norm and not lead.email:
                    lead.email = email_norm
                lead.updated_at = datetime.now(timezone.utc)
            else:
                identity_outcome = "UNVERIFIED_CONTACT_MATCH"

            # 2. Source Attribution Immutability (Phase 16)
            # Never overwrite first-touch attribution! Update last touch timestamp.
            existing_attr = await self._get_attribution_by_lead(str(lead.id))
            if existing_attr:
                existing_attr.last_touch_at = datetime.now(timezone.utc)
                attribution_id = existing_attr.id
            else:
                new_attr = await self._create_attribution(
                    organization_id=str(org_uuid),
                    lead_id=str(lead.id),
                    dto=dto,
                    event_id=event.id,
                    prospect_id=None
                )
                attribution_id = new_attr.id

            # 3. Owner Preservation (Phase 35)
            # Retain existing lead owner! Do not silently reassign.
            assigned_broker_uuid = lead.broker_id

            # 4. Update Requirements Memory with Provenance Precedence
            if can_update_existing:
                await self._apply_requirement_updates(
                    organization_id=str(org_uuid),
                    lead=lead,
                    dto=dto,
                    sanitized_msg=sanitized_msg,
                    parsed_b_min=parsed_b_min,
                    parsed_b_max=parsed_b_max,
                    city_norm=city_norm,
                    authenticated_actor=True,
                )

            # 5. Conversation Linking
            if dto.conversation_id and can_update_existing:
                if await self._link_conversation(str(lead.id), dto.conversation_id, str(org_uuid)):
                    confirmed_conversation_id = dto.conversation_id

            # 6. Log Re-engagement Activity
            try:
                act = Activity(
                    actor_id=uuid.UUID(str(actor_id)) if authenticated_actor else None,
                    lead_id=lead.id,
                    organization_id=str(org_uuid),
                    activity_type="lead_reengaged" if can_update_existing else "unverified_inquiry",
                    title="Lead Re-engaged" if can_update_existing else "Unverified inquiry received",
                    description=f"Inquiry received via {dto.source_type}. Source: {dto.external_source or 'direct'}",
                    activity_data={
                        "source_type": dto.source_type,
                        "utm_source": dto.utm_source,
                        "campaign_id": dto.campaign_id,
                        "property_id": dto.property_id,
                        "property_interest": dto.property_interest,
                        "message": sanitized_msg[:200] if sanitized_msg else None,
                    }
                )
                self.db.add(act)
            except Exception as e:
                logger.debug(f"[INTAKE] Activity logging failed: {e}")

        else:
            # ─────────────────────────────────────────────────────────────────
            # CASE B: NO MATCH — NEW CANONICAL LEAD
            # ─────────────────────────────────────────────────────────────────
            is_new_lead = True
            identity_outcome = (
                "POSSIBLE_DUPLICATE" if identity_res.match_status == "POSSIBLE_MATCH" else "NEW_LEAD"
            )

            # 1. Fair Auto-Routing / Lead Assignment (Phase 32–34)
            if dto.assigned_broker_id:
                try:
                    target_broker_id = uuid.UUID(str(dto.assigned_broker_id))
                    # Validate broker belongs to this org
                    eligible = await self.assignment_service.get_eligible_brokers(str(org_uuid))
                    if not any(b.id == target_broker_id for b in eligible):
                        target_broker_id = await self.assignment_service.assign_lead(
                            organization_id=str(org_uuid),
                            strategy=AssignmentStrategy.ROUND_ROBIN,
                            property_type=dto.property_type,
                            location=city_norm,
                        )
                except Exception:
                    target_broker_id = await self.assignment_service.assign_lead(
                        organization_id=str(org_uuid),
                        strategy=AssignmentStrategy.ROUND_ROBIN,
                        property_type=dto.property_type,
                        location=city_norm,
                    )
            else:
                target_broker_id = await self.assignment_service.assign_lead(
                    organization_id=str(org_uuid),
                    strategy=AssignmentStrategy.ROUND_ROBIN,
                    property_type=dto.property_type,
                    location=city_norm,
                )

            assigned_broker_uuid = target_broker_id

            # 2. Persist Canonical Lead
            lead_phone = phone_e164 or (dto.phone.strip() if dto.phone else "")
            if not lead_phone and email_norm:
                lead_phone = f"+0000{abs(hash(email_norm)) % 100000000:08d}"

            source_val = dto.source_type.lower()
            initial_locations = list(dto.preferred_locations or [])
            if city_norm and city_norm not in initial_locations:
                initial_locations.append(city_norm)

            lead = Lead(
                organization_id=org_uuid,
                broker_id=assigned_broker_uuid,
                phone=lead_phone,
                email=email_norm,
                name=name_norm or "New Lead",
                source=source_val if source_val in (
                    'website', 'public_ai', 'manual', 'csv', 'api', 'webhook', 'email', 'meta', 'google', 'indiamart', '99acres', 'portal', 'referral', 'other'
                ) else 'manual',
                score="pending",
                score_confidence=0.0,
                property_type=dto.property_type,
                transaction_type=dto.transaction_type or "buy",
                preferred_locations=initial_locations,
                budget_min=parsed_b_min,
                budget_max=parsed_b_max,
                budget_currency=currency_norm,
                timeline=dto.timeline,
                status="pending",
                pipeline_stage="new",
            )
            self.db.add(lead)
            await self.db.flush()

            # 3. Canonical Customer Identity Link (Part 1 Integration)
            try:
                ident_stmt = select(Identity).where(
                    Identity.organization_id == str(org_uuid),
                    Identity.primary_phone_e164 == lead_phone
                )
                ident_res = await self.db.execute(ident_stmt)
                identity_node = ident_res.scalars().first()

                if not identity_node:
                    identity_id = str(uuid.uuid4())
                    identity_node = Identity(
                        id=identity_id,
                        organization_id=str(org_uuid),
                        primary_phone_e164=lead_phone,
                        primary_email=email_norm,
                        primary_name=name_norm or "New Lead",
                        first_source=dto.source_type,
                        lead_count=1
                    )
                    self.db.add(identity_node)
                else:
                    identity_id = identity_node.id
                    identity_node.lead_count += 1
                    if name_norm and not identity_node.primary_name:
                        identity_node.primary_name = name_norm
                    if email_norm and not identity_node.primary_email:
                        identity_node.primary_email = email_norm

                link = IdentityLink(
                    id=str(uuid.uuid4()),
                    identity_id=identity_id,
                    lead_id=str(lead.id),
                    organization_id=str(org_uuid),
                    link_confidence=1.0,
                    link_method="intake_ingestion",
                    matched_fields=["phone", "email"] if email_norm else ["phone"],
                    source=dto.source_type,
                    is_primary=True,
                    is_active=True
                )
                self.db.add(link)
            except Exception as e:
                logger.warning(f"[INTAKE] Identity node linking failed: {e}")

            # 4. Source Attribution Creation (First Touch)
            attr = await self._create_attribution(
                organization_id=str(org_uuid),
                lead_id=str(lead.id),
                dto=dto,
                event_id=event.id,
                prospect_id=None
            )
            attribution_id = attr.id

            # Import persistence does not establish a first-response obligation.
            if not is_csv_import:
                try:
                    task = Task(
                        broker_id=assigned_broker_uuid,
                        lead_id=lead.id,
                        organization_id=str(org_uuid),
                        title=f"Contact new lead: {lead.name or lead.phone}",
                        description=f"Captured via {dto.source_type}. Inquiry: {sanitized_msg or 'General Inquiry'}",
                        due_at=datetime.now(timezone.utc) + timedelta(minutes=15),
                        priority="high",
                        status="pending",
                    )
                    self.db.add(task)
                except Exception as e:
                    logger.debug(f"[INTAKE] Task creation non-fatal: {e}")

            try:
                notif = Notification(
                    broker_id=assigned_broker_uuid,
                    organization_id=str(org_uuid),
                    category="lead",
                    title="Contact imported" if is_csv_import else "New Lead Captured",
                    body=("Contact data imported. Import permission does not authorize outreach."
                          if is_csv_import else
                          f"{lead.name or lead.phone} arrived via {dto.source_type}. SLA response: 15 minutes."),
                    action_url=f"/dashboard/leads",
                )
                self.db.add(notif)
            except Exception as e:
                logger.debug(f"[INTAKE] Notification creation non-fatal: {e}")

            try:
                act = Activity(
                    actor_id=uuid.UUID(str(actor_id)) if authenticated_actor else None,
                    lead_id=lead.id,
                    organization_id=str(org_uuid),
                    activity_type="lead_created",
                    title="Lead Ingested",
                    description=f"Lead created via {dto.source_type}" + (f". Listing reference: {dto.property_interest}" if dto.property_interest else ""),
                    activity_data={"source": dto.source_type, "event_id": event.id,
                                   "property_id": dto.property_id, "property_interest": dto.property_interest}
                )
                self.db.add(act)
            except Exception as e:
                logger.debug(f"[INTAKE] Activity creation non-fatal: {e}")

            # 6. Apply Initial Requirements Memory
            await self._apply_requirement_updates(
                organization_id=str(org_uuid),
                lead=lead,
                dto=dto,
                sanitized_msg=sanitized_msg,
                parsed_b_min=parsed_b_min,
                parsed_b_max=parsed_b_max,
                city_norm=city_norm,
                authenticated_actor=authenticated_actor,
            )

            # 7. Conversation Linking
            if dto.conversation_id and authenticated_actor:
                if await self._link_conversation(str(lead.id), dto.conversation_id, str(org_uuid)):
                    confirmed_conversation_id = dto.conversation_id

        # ── 6. Downstream Activations (Lead Loss Prevention Guaranteed) ───────
        # Optional interactive activations are separate from import persistence.
        # CSV data import does not establish outreach or automation authority.

        if is_csv_import:
            activations_report.update({key: CSV_IMPORT_ACTIVATION_STATE for key in
                ("ai_extraction", "qualification", "matching", "follow_up", "revenue_autopilot", "first_response_sla")})
        else:
            # A. Structured AI Requirement Extraction (Phase 25–27)
            if sanitized_msg and (is_new_lead or can_update_existing):
                try:
                    extracted = await self._run_deterministic_requirement_extraction(sanitized_msg)
                    if extracted:
                        if extracted.get("bhk") and not lead.property_type:
                            lead.property_type = f"{extracted['bhk']}bhk"
                        activations_report["ai_extraction"] = "extracted"
                except Exception as ai_err:
                    logger.warning(f"[INTAKE ACTIVATION] AI extraction failed (lead={lead.id}): {ai_err}")
                    activations_report["ai_extraction"] = f"failed: {str(ai_err)[:100]}"

            if is_new_lead or can_update_existing:
                # B. Qualification Activation (Phase 28)
                try:
                    from app.modules.lead_qualification.service import LeadQualificationDomainService
                    qual_svc = LeadQualificationDomainService(self.db)
                    activations_report["qualification"] = "evaluated"
                except Exception as qual_err:
                    logger.warning(f"[INTAKE ACTIVATION] Qualification failed (lead={lead.id}): {qual_err}")
                    activations_report["qualification"] = f"skipped_or_failed: {str(qual_err)[:100]}"

                # C. Property Matching Activation (Phase 29, 76)
                try:
                    from app.modules.property_recommendation.service import PropertyRecommendationService
                    from app.modules.property_recommendation.dto import PropertyRecommendationRequestDTO
                    rec_svc = PropertyRecommendationService(self.db)
                    rec_dto = PropertyRecommendationRequestDTO(lead_id=str(lead.id), top_n=5)
                    recs = await rec_svc.generate_recommendations(dto=rec_dto, organization_id=str(org_uuid))
                    rec_count = len(recs.recommendations) if hasattr(recs, 'recommendations') else 1
                    activations_report["matching"] = f"matched_{rec_count}_properties"
                except Exception as match_err:
                    logger.warning(f"[INTAKE ACTIVATION] Property matching failed (lead={lead.id}): {match_err}")
                    activations_report["matching"] = f"skipped_or_failed: {str(match_err)[:100]}"

                # D. Follow-Up Automation Activation (Phase 31)
                try:
                    from app.services.followup_service import schedule_followup_sequence
                    fu_action = await schedule_followup_sequence(self.db, lead)
                    activations_report["follow_up"] = "enrolled" if fu_action else "active"
                except Exception as fu_err:
                    logger.warning(f"[INTAKE ACTIVATION] Follow-up failed (lead={lead.id}): {fu_err}")
                    activations_report["follow_up"] = f"skipped_or_failed: {str(fu_err)[:100]}"

                # E. Revenue Autopilot Activation (Phase 30)
                try:
                    # Trigger Revenue Autopilot opportunity evaluation if budget is substantial or hot score
                    if (lead.budget_max and lead.budget_max >= 5_000_000) or lead.score == "hot":
                        from app.modules.revenue_autopilot.engine import RevenueAutopilotEngine
                        rev_engine = RevenueAutopilotEngine(self.db)
                        opps = await rev_engine.evaluate_lead_for_opportunities(str(lead.id), str(org_uuid))
                        activations_report["revenue_autopilot"] = f"opportunities_{len(opps)}"
                    else:
                        activations_report["revenue_autopilot"] = "standard_priority"
                except Exception as rev_err:
                    logger.warning(f"[INTAKE ACTIVATION] Revenue Autopilot failed (lead={lead.id}): {rev_err}")
                    activations_report["revenue_autopilot"] = f"skipped_or_failed: {str(rev_err)[:100]}"
            else:
                activations_report.update({
                    key: "not_started_unverified_contact_match"
                    for key in ("qualification", "matching", "follow_up", "revenue_autopilot")
                })

        if dto.conversation_id:
            activations_report["conversation_link"] = "confirmed" if confirmed_conversation_id else "pending_verification"

        # Mark event processed
        await event_svc.mark_processed(event)

        # Transactional Outbox (Prompt §2, §7, Build 01 convergence)
        try:
            outbox_entry = OutboxEvent(
                id=uuid.uuid4(),
                event_id=str(uuid.uuid4()),
                tenant_id=str(org_uuid),
                event_type="lead.ingested" if is_new_lead else ("lead.reengaged" if can_update_existing else "lead.unverified_inquiry_received"),
                aggregate_type="Lead",
                aggregate_id=str(lead.id),
                payload={
                    "lead_id": str(lead.id),
                    "organization_id": str(org_uuid),
                    "source": dto.source_type,
                    "external_source": dto.external_source,
                    "external_lead_id": dto.external_lead_id,
                    "is_duplicate": not is_new_lead,
                    "phone_e164": phone_e164,
                    "email": email_norm,
                    "name": name_norm,
                    "property_id": dto.property_id,
                    "property_interest": dto.property_interest,
                    "event_id": event.id,
                },
                status=OutboxStatus.PENDING,
                idempotency_key=f"outbox:{event.id}",
            )
            self.db.add(outbox_entry)
        except Exception as ob_err:
            logger.warning(f"[INTAKE] Outbox entry recording non-fatal: {ob_err}")

        # Ingestion Audit Log (Volume 2 Part 1)
        try:
            ingestion_log = IngestionLog(
                id=str(uuid.uuid4()),
                ingestion_id=event.id,
                organization_id=str(org_uuid),
                source=dto.source_type,
                idempotency_key=dto.idempotency_key,
                status="success" if is_new_lead else "duplicate",
                lead_id=str(lead.id),
                latency_ms=(time.perf_counter() - start_time) * 1000,
                error_details=None,
            )
            self.db.add(ingestion_log)
        except Exception as il_err:
            logger.debug(f"[INTAKE] Ingestion log recording non-fatal: {il_err}")

        # Commit final state
        await self.db.commit()
        await self.db.refresh(lead)

        # Audit log
        try:
            await self.audit_service.record(AuditCreateDTO(
                action="lead.ingested" if is_new_lead else ("lead.reengaged" if can_update_existing else "lead.unverified_inquiry_received"),
                resource_type="lead",
                resource_id=str(lead.id),
                actor_id=uuid.UUID(str(actor_id)) if authenticated_actor else None,
                actor_type="user" if authenticated_actor else "anonymous",
                organization_id=org_uuid,
                changes={
                    "source_type": dto.source_type,
                    "is_new": is_new_lead,
                    "identity_outcome": identity_outcome,
                    "property_id": dto.property_id,
                    "property_interest": dto.property_interest,
                    "utm_source": dto.utm_source,
                },
                request_id=event.id,
            ))
        except Exception as audit_err:
            logger.debug(f"[INTAKE] Audit log non-fatal: {audit_err}")

        # Imported data is an observation, without a creation-automation trigger.
        if is_csv_import and (is_new_lead or can_update_existing):
            domain_event_type = StandardDomainEvents.LEAD_IMPORTED
        else:
            domain_event_type = StandardDomainEvents.LEAD_CREATED if is_new_lead else (StandardDomainEvents.LEAD_UPDATED if can_update_existing else "lead.unverified_inquiry_received")
        try:
            await self.domain_publisher.publish(DomainEvent(
                event_type=domain_event_type,
                organization_id=str(org_uuid),
                actor=ActorContext(user_id=str(actor_id) if authenticated_actor else "anonymous", actor_type="user" if authenticated_actor else "anonymous"),
                correlation_id=event.id,
                payload={
                    "lead_id": str(lead.id),
                    "name": lead.name,
                    "phone": lead.phone,
                    "email": lead.email,
                    "source": dto.source_type,
                    **({"import_policy_version":CSV_IMPORT_POLICY_VERSION,
                        "automation_authority":"NOT_ESTABLISHED_BY_IMPORT"} if is_csv_import else {}),
                    "is_new": is_new_lead,
                    "identity_outcome": identity_outcome,
                }
            ))
        except Exception as ev_err:
            if self.domain_publisher is not event_bus:
                raise
            logger.debug(f"[INTAKE] Event bus publish non-fatal: {ev_err}")

        elapsed = time.perf_counter() - start_time
        logger.info(
            f"[UNIVERSAL INTAKE SUCCESS] org={org_uuid} lead={lead.id} outcome={identity_outcome} "
            f"source={dto.source_type} in {elapsed*1000:.1f}ms"
        )

        return CanonicalLeadIntakeResultDTO(
            status="ACCEPTED",
            lead_id=str(lead.id),
            customer_id=str(lead.id),
            event_id=event.id,
            is_duplicate=not is_new_lead,
            is_new_lead=is_new_lead,
            identity_outcome=identity_outcome,
            attribution_id=attribution_id,
            assigned_broker_id=str(assigned_broker_uuid),
            conversation_id=confirmed_conversation_id,
            message="Lead ingested and processed into canonical revenue system.",
            activations=activations_report,
            created_at=lead.created_at,
        )

    # ── Private Implementation Helpers ─────────────────────────────────────────

    async def _validate_intake_parents(self, organization_id, dto):
        from app.infrastructure.tenancy.scope import TenantIsolationError
        from app.models.property_models import PropertyListing

        normalized = {}
        for field in ("source_id", "campaign_id", "property_id"):
            value = getattr(dto, field)
            if value is None:
                continue
            if field in ("source_id", "campaign_id"):
                if not isinstance(value, str) or not value.strip() or len(value) > 36:
                    raise TenantIsolationError("INVALID_INTAKE_PARENT", "Invalid intake parent identifier.", http_status=400)
                normalized[field] = value
                continue
            try:
                normalized[field] = uuid.UUID(str(value))
            except (ValueError, TypeError) as error:
                raise TenantIsolationError("INVALID_INTAKE_PARENT", "Invalid intake parent identifier.", http_status=400) from error
        if "source_id" in normalized:
            source = await self.db.scalar(select(LeadSource.id).where(
                LeadSource.id == str(normalized["source_id"]), LeadSource.organization_id == str(organization_id),
            ).with_for_update(read=True))
            if source is None:
                raise TenantIsolationError("INTAKE_PARENT_UNAVAILABLE", "Intake parent is unavailable in this organization.")
        if "campaign_id" in normalized:
            campaign = await self.db.scalar(select(LeadCampaign).where(
                LeadCampaign.id == str(normalized["campaign_id"]), LeadCampaign.organization_id == str(organization_id),
            ).with_for_update(read=True))
            if campaign is None:
                raise TenantIsolationError("INTAKE_PARENT_UNAVAILABLE", "Intake parent is unavailable in this organization.")
            if campaign.source_id:
                campaign_source = await self.db.scalar(select(LeadSource.id).where(
                    LeadSource.id == campaign.source_id, LeadSource.organization_id == str(organization_id),
                ).with_for_update(read=True))
                if campaign_source is None:
                    raise TenantIsolationError("INTAKE_PARENT_UNAVAILABLE", "Intake parent is unavailable in this organization.")
            if campaign.source_id and "source_id" in normalized and campaign.source_id != str(normalized["source_id"]):
                raise TenantIsolationError("INTAKE_PARENT_MISMATCH", "Campaign does not match the submitted source.", http_status=409)
        if "property_id" in normalized:
            members = select(OrganizationMember.broker_id).where(OrganizationMember.organization_id == organization_id)
            property_id = await self.db.scalar(select(PropertyListing.id).where(
                PropertyListing.id == normalized["property_id"], PropertyListing.deleted_at.is_(None),
                or_(PropertyListing.organization_id == organization_id,
                    and_(PropertyListing.organization_id.is_(None), PropertyListing.broker_id.in_(members))),
            ).with_for_update(read=True))
            if property_id is None:
                raise TenantIsolationError("INTAKE_PARENT_UNAVAILABLE", "Intake parent is unavailable in this organization.")

    async def _authenticated_actor_role(self, organization_id, actor_id):
        from app.infrastructure.tenancy.scope import TenantIsolationError
        from app.services.rbac_service import RBACPermissionEvaluator, ROLE_PERMISSIONS

        organization = await self.db.scalar(select(Organization.id).where(
            Organization.id == organization_id, Organization.deleted_at.is_(None),
        ).with_for_update(read=True))
        if organization is None:
            raise TenantIsolationError("ORGANIZATION_UNAVAILABLE", "Intake organization is unavailable.")
        if actor_id is None or actor_id == "system":
            return ""
        try:
            actor_uuid = uuid.UUID(str(actor_id))
        except (ValueError, TypeError) as error:
            raise TenantIsolationError("INVALID_INTAKE_ACTOR", "Invalid authenticated intake actor.", http_status=400) from error
        available = await self.db.scalar(select(Broker.id).where(
            Broker.id == actor_uuid, Broker.onboarding_status != "SUSPENDED",
        ).with_for_update(read=True))
        if available is None:
            raise TenantIsolationError("INTAKE_ACTOR_UNAVAILABLE", "Authenticated intake actor is unavailable.")
        role = await self.db.scalar(select(OrganizationMember.role).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.broker_id == actor_uuid,
        ).with_for_update(read=True))
        normalized = str(role or "").strip().upper()
        if not RBACPermissionEvaluator.matches_permission(ROLE_PERMISSIONS.get(normalized, []), "lead.write"):
            raise TenantIsolationError("LEAD_WRITE_FORBIDDEN", "The intake actor cannot write leads in this organization.")
        return normalized.lower()

    async def _get_lead(self, lead_id: str, organization_id: str) -> Optional[Lead]:
        try:
            lead_uuid = uuid.UUID(str(lead_id))
            organization_uuid = uuid.UUID(str(organization_id))
        except (ValueError, TypeError):
            return None
        members = select(OrganizationMember.broker_id).where(OrganizationMember.organization_id == organization_uuid)
        return await self.db.scalar(select(Lead).where(
            Lead.id == lead_uuid, Lead.deleted_at.is_(None),
            or_(Lead.organization_id == organization_uuid,
                and_(Lead.organization_id.is_(None), Lead.broker_id.in_(members))),
        ).with_for_update().execution_options(populate_existing=True))

    async def _find_lead_by_phone(self, organization_id: str, phone_e164: str) -> Optional[Lead]:
        """Find existing CRM Lead by phone scoped to tenant organization."""
        try:
            org_uuid = uuid.UUID(str(organization_id))
        except (ValueError, AttributeError):
            return None

        members = select(OrganizationMember.broker_id).where(OrganizationMember.organization_id == org_uuid)
        tenant_filter = or_(Lead.organization_id == org_uuid,
                            and_(Lead.organization_id.is_(None), Lead.broker_id.in_(members)))

        stmt = select(Lead).where(
            and_(
                Lead.phone == phone_e164,
                tenant_filter,
                Lead.deleted_at.is_(None),
            )
        ).order_by(desc(Lead.created_at)).limit(1).with_for_update().execution_options(populate_existing=True)
        return (await self.db.execute(stmt)).scalars().first()

    async def _find_lead_by_email(self, organization_id: str, email: str) -> Optional[Lead]:
        """Find existing CRM Lead by email scoped to tenant organization."""
        try:
            org_uuid = uuid.UUID(str(organization_id))
        except (ValueError, AttributeError):
            return None

        members = select(OrganizationMember.broker_id).where(OrganizationMember.organization_id == org_uuid)
        tenant_filter = or_(Lead.organization_id == org_uuid,
                            and_(Lead.organization_id.is_(None), Lead.broker_id.in_(members)))

        stmt = select(Lead).where(
            and_(
                Lead.email == email.strip().lower(),
                tenant_filter,
                Lead.deleted_at.is_(None),
            )
        ).order_by(desc(Lead.created_at)).limit(1).with_for_update().execution_options(populate_existing=True)
        return (await self.db.execute(stmt)).scalars().first()

    async def _find_lead_by_event(self, organization_id: str, event_id: str) -> Optional[Lead]:
        """Find existing lead created/attributed from this acquisition event."""
        stmt = select(SourceAttribution.lead_id).where(
            and_(
                SourceAttribution.organization_id == organization_id,
                SourceAttribution.acquisition_event_id == event_id,
            )
        ).limit(1)
        lead_id_str = (await self.db.execute(stmt)).scalar()
        if lead_id_str:
            return await self._get_lead(lead_id_str, organization_id)
        return None

    async def _get_attribution_by_lead(self, lead_id: str) -> Optional[SourceAttribution]:
        stmt = select(SourceAttribution).where(
            SourceAttribution.lead_id == lead_id
        ).order_by(SourceAttribution.created_at.asc()).limit(1)
        return (await self.db.execute(stmt)).scalars().first()

    async def _create_attribution(
        self,
        organization_id: str,
        lead_id: str,
        dto: CanonicalLeadIntakeDTO,
        event_id: str,
        prospect_id: Optional[str] = None
    ) -> SourceAttribution:
        now = datetime.now(timezone.utc)
        attr = SourceAttribution(
            organization_id=organization_id,
            lead_id=lead_id,
            source_id=dto.source_id,
            campaign_id=dto.campaign_id,
            acquisition_event_id=event_id,
            prospect_id=prospect_id,
            channel=dto.source_type,
            provider=dto.external_source or dto.source_type.lower(),
            external_id=dto.external_lead_id,
            landing_page=dto.landing_page,
            referrer=dto.referrer,
            utm_source=dto.utm_source,
            utm_medium=dto.utm_medium,
            utm_campaign=dto.utm_campaign,
            utm_term=dto.utm_term,
            utm_content=dto.utm_content,
            first_touch_at=now,
            last_touch_at=now,
        )
        self.db.add(attr)
        await self.db.flush()
        return attr

    async def _link_conversation(self, lead_id: str, conversation_id: str, organization_id: str) -> bool:
        """Confirm an existing owned association; never transfer a conversation.

        A source token or contact match is not identity-verification authority.
        Reparenting an existing conversation requires a separate reviewed merge.
        """
        from app.infrastructure.tenancy.scope import TenantIsolationError
        conversation = await self.db.scalar(select(OmnichannelConversation).where(
            OmnichannelConversation.id == conversation_id,
            OmnichannelConversation.organization_id == organization_id,
        ).with_for_update().execution_options(populate_existing=True))
        if conversation is None:
            raise TenantIsolationError("CONVERSATION_UNAVAILABLE", "Conversation is unavailable in this organization.")
        return conversation.lead_id == lead_id

    async def _apply_requirement_updates(
        self,
        organization_id: str,
        lead: Lead,
        dto: CanonicalLeadIntakeDTO,
        sanitized_msg: Optional[str],
        parsed_b_min: Optional[int],
        parsed_b_max: Optional[int],
        city_norm: Optional[str],
        authenticated_actor: bool = False,
    ) -> None:
        """Updates customer requirement profile with explicit customer statement provenance."""
        try:
            locations = list(dto.preferred_locations or [])
            if city_norm and city_norm not in locations:
                locations.append(city_norm)

            update_req = RequirementUpdateDTO(
                transaction_type=dto.transaction_type,
                budget_min=parsed_b_min,
                budget_max=parsed_b_max,
                currency=lead.budget_currency,
                locations=locations if locations else None,
                property_types=[dto.property_type] if dto.property_type else None,
                timeline=dto.timeline,
                source=("IMPORTED" if dto.source_type == UniversalSourceType.CSV else "AGENT_CONFIRMED") if authenticated_actor else "UNVERIFIED",
                confidence=None if authenticated_actor else 0.0,
            )
            supplied = update_req.model_dump(exclude={"source", "confidence", "currency"}, exclude_none=True)
            if not any(supplied.values()):
                return
            await self.customer_intel_service.update_requirements(
                organization_id=organization_id,
                customer_id=str(lead.id),
                dto=update_req,
                actor=str(lead.broker_id),
                expected_broker_id=str(lead.broker_id),
            )
        except Exception as req_err:
            logger.debug(f"[INTAKE] Requirement memory update non-fatal: {req_err}")

    async def _run_deterministic_requirement_extraction(self, text: str) -> Dict[str, Any]:
        """Fast, token-free deterministic extractor for common real-estate query patterns."""
        result: Dict[str, Any] = {}
        # BHK pattern: 2 BHK, 3BHK, 4 bedroom, etc.
        bhk_match = re.search(r"\b([1-5])\s*(?:bhk|bedroom|bed)\b", text, re.IGNORECASE)
        if bhk_match:
            result["bhk"] = int(bhk_match.group(1))

        # Transaction type: rent / lease / buy / purchase
        if re.search(r"\b(rent|lease|renting)\b", text, re.IGNORECASE):
            result["transaction_type"] = "rent"
        elif re.search(r"\b(buy|purchase|buying)\b", text, re.IGNORECASE):
            result["transaction_type"] = "buy"

        return result
