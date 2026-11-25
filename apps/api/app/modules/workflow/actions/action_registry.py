"""
Action Registry & Domain Service Dispatcher
===========================================
Defines the central catalog of invocable workflow actions and executes them
by dispatching to the appropriate domain service (Calendar, Scoring, Communication,
Predictive Engine, CRM Ops) while enforcing tenant isolation and idempotency.
"""

import logging
import uuid
import hashlib
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.tenancy.scope import require_organization_id
from fastapi import HTTPException
from app.modules.communication.channels import ChannelNotSendableError

logger = logging.getLogger(__name__)


class ActionResult:
    def __init__(
        self,
        status: str,  # SUCCESS | FAILED | SKIPPED
        result_data: Dict[str, Any],
        error_message: Optional[str] = None,
        is_retryable: bool = False,
    ):
        self.status = status
        self.result_data = result_data
        self.error_message = error_message
        self.is_retryable = is_retryable
        self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "result_data": self.result_data,
            "error_message": self.error_message,
            "is_retryable": self.is_retryable,
            "timestamp": self.timestamp,
        }


class ActionRegistry:
    """
    Registry of all domain action handlers in BeetleLabs.
    """

    def __init__(
        self, db: AsyncSession, *, calendar_provider=None, channel_manager=None
    ):
        self.db = db
        self.calendar_provider = calendar_provider
        self.channel_manager = channel_manager

    async def _lead(self, params, context, organization_id):
        from app.models.lead import Lead
        from app.models.organization import Organization, OrganizationMember
        from app.models.broker import Broker

        org_uuid = require_organization_id(organization_id)
        lead_id = (
            params.get("lead_id")
            or context.get("lead_id")
            or context.get("lead", {}).get("id")
        )
        lead_uuid = uuid.UUID(str(lead_id))
        if context.get("lead_id") and str(context["lead_id"]) != str(lead_uuid):
            raise ValueError("Action lead differs from the workflow entity.")
        members = select(OrganizationMember.broker_id).where(
            OrganizationMember.organization_id == org_uuid
        )
        lead = await self.db.scalar(
            select(Lead)
            .where(
                Lead.id == lead_uuid,
                Lead.deleted_at.is_(None),
                Lead.broker_id.in_(members),
                or_(Lead.organization_id == org_uuid,
                    and_(Lead.organization_id.is_(None),Lead.broker_id==org_uuid)),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if lead is None:
            raise ValueError("Action lead is unavailable in this organization.")
        available_org = await self.db.scalar(
            select(Organization.id)
            .where(
                Organization.id == org_uuid,
                Organization.deleted_at.is_(None),
            )
            .with_for_update(read=True)
        )
        owner = await self.db.scalar(
            select(Broker.id)
            .where(
                Broker.id == lead.broker_id,
                or_(
                    Broker.onboarding_status.is_(None),
                    Broker.onboarding_status != "SUSPENDED",
                ),
            )
            .with_for_update(read=True)
        )
        if available_org is None or owner is None:
            raise ValueError("Action organization or owner is unavailable.")
        return lead

    @staticmethod
    def _idempotency_key(action, params, context, organization_id, *, required=True):
        if context.get("workflow_instance_id") and context.get("workflow_node_id"):
            identity = (
                f"{context['workflow_instance_id']}:{context['workflow_node_id']}"
            )
        elif params.get("idempotency_key"):
            identity = str(params["idempotency_key"])
        elif required:
            raise ValueError(
                "A durable workflow node or explicit idempotency key is required."
            )
        else:
            return None
        return hashlib.sha256(
            f"workflow:{organization_id}:{action}:{context.get('lead_id') or params.get('lead_id')}:{identity}".encode()
        ).hexdigest()

    async def execute_action(
        self,
        action_key: str,
        parameters: Dict[str, Any],
        context: Dict[str, Any],
        organization_id: str,
        is_dry_run: bool = False,
    ) -> ActionResult:
        """
        Validates parameters and dispatches execution to the corresponding domain service.
        In dry-run mode, returns simulated execution without external side effects.
        """
        logger.info(
            f"[ACTION_REGISTRY] Executing action '{action_key}' (Dry Run: {is_dry_run})."
        )
        handler = getattr(self, f"_handle_{action_key.replace('.', '_')}", None)
        if not handler:
            return ActionResult(
                "FAILED",
                {},
                f"Action '{action_key}' is not registered in ActionRegistry.",
            )

        if is_dry_run:
            return ActionResult(
                status="SUCCESS",
                result_data={
                    "dry_run": True,
                    "simulated_action": action_key,
                    "parameters_evaluated": parameters,
                    "message": f"Action '{action_key}' simulated successfully without side effects.",
                },
            )

        try:
            return await handler(parameters, context, organization_id)
        except (ValueError, HTTPException,ChannelNotSendableError) as error:
            return ActionResult("FAILED", {}, str(error), is_retryable=False)
        except Exception as e:
            logger.error(
                f"[ACTION_REGISTRY] Execution error for '{action_key}': {e}",
                exc_info=True,
            )
            return ActionResult(
                status="FAILED",
                result_data={},
                error_message="Workflow action execution failed.",
                is_retryable=True,
            )

    # ─── Registered Action Handlers ────────────────────────────────────────────

    async def _handle_scoring_evaluate_lead(
        self, params: Dict[str, Any], context: Dict[str, Any], org_id: str
    ) -> ActionResult:
        lead = await self._lead(params, context, org_id)
        lead_id = str(lead.id)

        from app.modules.lead_intelligence.service import LeadIntelligenceService

        service = LeadIntelligenceService(self.db)
        res = await service.score_and_evaluate_lead(str(lead_id), org_id)
        return ActionResult(
            "SUCCESS",
            {
                "lead_id": str(lead_id),
                "lead_score": res.lead_score,
                "intent_phase": res.intent_phase,
                "temperature": res.temperature,
            },
        )

    async def _handle_calendar_book_viewing(
        self, params: Dict[str, Any], context: Dict[str, Any], org_id: str
    ) -> ActionResult:
        from app.models.property_models import PropertyListing
        from app.models.calendar_models import Meeting, Viewing
        from app.modules.calendar.service import SchedulingOrchestratorService
        from app.modules.calendar.dto.calendar_schemas import BookingRequestDTO
        from app.modules.calendar.providers.provider_interface import (
            MockCalendarProvider,
        )

        lead = await self._lead(params, context, org_id)
        property_id = uuid.UUID(str(params.get("property_id")))
        prop = await self.db.scalar(
            select(PropertyListing)
            .where(
                PropertyListing.id == property_id,
                PropertyListing.organization_id == require_organization_id(org_id),
                PropertyListing.deleted_at.is_(None),
                PropertyListing.status == "available",
            )
            .with_for_update(read=True)
        )
        if prop is None:
            raise ValueError("Viewing property is unavailable in this organization.")
        slot = datetime.fromisoformat(
            str(params.get("slot_start_iso") or params.get("slot_start_utc"))
        )
        duration = params.get("duration_minutes", 45)
        if (
            slot.tzinfo is None
            or slot.utcoffset() is None
            or slot <= datetime.now(timezone.utc)
        ):
            raise ValueError(
                "Viewing requires an explicit future time with a timezone."
            )
        if (
            isinstance(duration, bool)
            or not isinstance(duration, int)
            or not 15 <= duration <= 180
        ):
            raise ValueError("Viewing duration must be 15 to 180 minutes.")
        if params.get("broker_id") and str(params["broker_id"]) != str(lead.broker_id):
            raise ValueError("Viewing broker differs from the current lead owner.")
        service = SchedulingOrchestratorService(
            self.db, provider=self.calendar_provider
        )
        if isinstance(service.provider, MockCalendarProvider):
            raise ValueError(
                "Calendar integration must be configured for a live workflow action."
            )
        key = self._idempotency_key("calendar.book_viewing", params, context, org_id)
        previous = await self.db.scalar(
            select(Meeting).where(
                Meeting.organization_id == str(org_id),
                Meeting.idempotency_key == key,
            )
        )
        if previous is not None:
            stored_slot = (
                previous.start_utc
                if previous.start_utc.tzinfo
                else previous.start_utc.replace(tzinfo=timezone.utc)
            )
            viewing = await self.db.scalar(
                select(Viewing).where(Viewing.meeting_id == previous.id)
            )
            if (
                str(previous.lead_id) != str(lead.id)
                or str(previous.broker_id) != str(lead.broker_id)
                or stored_slot != slot
                or previous.duration_minutes != duration
                or viewing is None
                or str(viewing.property_id) != str(property_id)
            ):
                raise ValueError(
                    "Workflow booking replay differs from its recorded request."
                )
            if previous.status != "CONFIRMED":
                return ActionResult(
                    "FAILED",
                    {"booking_id": previous.id, "booking_status": previous.status},
                    "Recorded booking is no longer confirmed.",
                )
        booking = await service.book_meeting(
            BookingRequestDTO(
                lead_id=str(lead.id),
                broker_id=str(lead.broker_id),
                property_id=str(property_id),
                slot_start_utc=slot,
                duration_minutes=duration,
                idempotency_key=key,
            ),
            str(org_id),
            str(lead.broker_id),
        )
        return ActionResult(
            "SUCCESS",
            {
                "booking_id": booking.id,
                "booking_status": booking.status,
                "lead_id": booking.lead_id,
                "slot_start": booking.start_utc.isoformat(),
                "property_id": str(property_id),
                "confirmation_delivery_status": "NOT_VERIFIED",
            },
        )

    async def _handle_communication_send_whatsapp(
        self, params: Dict[str, Any], context: Dict[str, Any], org_id: str
    ) -> ActionResult:
        from app.models.communication_models import ChannelMessage
        from app.models.broker import Broker
        from app.modules.sales_action.approval_store import ApprovalStore
        from app.modules.communication.delivery_engine.real_delivery_engine import RealDeliveryEngine
        from app.modules.communication.channels import Channel

        lead=await self._lead(params,context,org_id)
        if not lead.phone or (params.get('phone') and params['phone']!=lead.phone):
            raise ValueError('WhatsApp recipient must be the current lead phone.')
        workflow_key=self._idempotency_key('communication.send_whatsapp',params,context,org_id)
        approval=params.get('approved_action_id')
        if not approval:
            raise ValueError('PERSISTED_HUMAN_APPROVAL_REQUIRED')
        if any(params.get(key) for key in ('template_id','template_name','template_variables','content','body','message_body')):
            raise ValueError('Reviewed workflow content cannot be overridden; provider-template overrides are unavailable.')
        actor_id=context.get('broker_id') or lead.broker_id
        decision,lead=await ApprovalStore(self.db).execution(org_id,str(lead.id),approval,actor_id)
        if Channel.normalize(decision.recommended_channel) is not Channel.WHATSAPP:
            raise ValueError('Reviewed workflow channel differs from WhatsApp.')
        actor=await self.db.get(Broker,uuid.UUID(str(actor_id)))
        if actor is None:raise ValueError('Workflow execution actor is unavailable.')
        engine=RealDeliveryEngine(self.db,self.channel_manager)
        from app.modules.communication.channels import ChannelStatusService,ensure_channel_sendable
        await ensure_channel_sendable(Channel.WHATSAPP,ChannelStatusService(engine.channel_manager))
        outcome=await engine.execute_sales_action_delivery(decision,lead,actor,defer_to_queue=True)
        if outcome.status.value not in {'QUEUED','SENT','DELIVERED','READ'}:
            return ActionResult('FAILED',{},'Reviewed contact is blocked or requires a new review.',is_retryable=False)
        key=engine.compute_idempotency_key(str(org_id),str(lead.id),decision.action_id,'whatsapp',decision.draft_message_body)
        message=await self.db.scalar(select(ChannelMessage).where(
            ChannelMessage.organization_id==str(org_id),ChannelMessage.lead_id==str(lead.id),
            ChannelMessage.idempotency_key==key))
        if message is None:raise ValueError('Canonical workflow queue record is unavailable.')
        message.sender_type='AUTOMATION'
        message.content_structured=dict(message.content_structured or {},workflow_idempotency_key=workflow_key)
        await self.db.flush()
        return ActionResult('SUCCESS',{'message_id':message.id,'channel':'WHATSAPP',
            'delivery_status':message.delivery_status,'lead_id':str(lead.id),
            'scheduled_for':outcome.details.get('scheduled_for_utc')})

    async def _handle_recommendation_generate_properties(
        self, params: Dict[str, Any], context: Dict[str, Any], org_id: str
    ) -> ActionResult:
        from app.modules.property_recommendation.service import (
            PropertyRecommendationService,
        )
        from app.modules.property_recommendation.dto import (
            PropertyRecommendationRequestDTO,
        )

        lead = await self._lead(params, context, org_id)
        result = await PropertyRecommendationService(self.db).generate_recommendations(
            PropertyRecommendationRequestDTO(
                lead_id=str(lead.id), top_k=params.get("top_k", 5)
            ),
            str(org_id),
            broker_id=str(lead.broker_id),
        )
        return ActionResult(
            "SUCCESS",
            {
                "lead_id": str(lead.id),
                "recommendation_id": result.recommendation_id,
                "recommended_properties_count": len(result.items),
                "property_ids": [item.property_id for item in result.items],
                "top_match_score": max(
                    (item.match_score for item in result.items), default=None
                ),
            },
        )

    async def _handle_crm_create_task(
        self, params: Dict[str, Any], context: Dict[str, Any], org_id: str
    ) -> ActionResult:
        title = params.get("title", "Follow up with customer")
        lead_id = (
            params.get("lead_id")
            or context.get("lead_id")
            or context.get("lead", {}).get("id")
        )
        broker_id = params.get("broker_id") or context.get("broker_id") or org_id
        task_type = params.get("task_type", "FOLLOW_UP")
        due_at = params.get("due_at")

        from app.modules.follow_up.work_item_service import WorkItemService

        service = WorkItemService(self.db)
        try:
            task = await service.create(
                organization_id=org_id,
                broker_id=str(broker_id),
                task_type=task_type,
                source="WORKFLOW",
                title=title,
                lead_id=str(lead_id) if lead_id else None,
                description=params.get("description"),
                priority=params.get("priority", "normal"),
                due_at=due_at,
                source_workflow_id=str(context.get("workflow_id"))
                if context.get("workflow_id")
                else None,
                idempotency_key=self._idempotency_key(
                    "crm.create_task", params, context, org_id, required=False
                ),
            )
            return ActionResult(
                "SUCCESS",
                {
                    "task_id": str(task.id),
                    "title": task.title,
                    "lead_id": str(lead_id) if lead_id else None,
                    "broker_id": str(broker_id),
                    "status": task.status,
                    "task_type": task.task_type,
                },
            )
        except Exception as exc:
            logger.warning(f"[ActionRegistry] WorkItem creation failed: {exc}")
            return ActionResult("FAILED", {}, str(exc), is_retryable=False)

    async def _handle_predictive_predict_conversion(
        self, params: Dict[str, Any], context: Dict[str, Any], org_id: str
    ) -> ActionResult:
        lead = await self._lead(params, context, org_id)
        lead_id = str(lead.id)
        from app.modules.predictive.service import PredictiveEngineService

        service = PredictiveEngineService(self.db)
        pred = await service.predict_lead_conversion(str(lead_id), org_id, actor_id=context.get('broker_id'))
        return ActionResult(
            "SUCCESS",
            {
                "prediction_id": pred.id,
                "calibrated_probability": pred.calibrated_probability,
                "confidence_level": pred.confidence_level,
            },
        )

    async def _handle_crm_intel_check_sla(
        self, params: Dict[str, Any], context: Dict[str, Any], org_id: str
    ) -> ActionResult:
        from app.modules.crm_intelligence.service import CRMIntelligenceService

        service = CRMIntelligenceService(self.db)
        breaches = await service.check_and_record_sla_breaches(org_id)
        return ActionResult("SUCCESS", {"breaches_detected_count": len(breaches)})
