"""
Master Build 06 — Governed Action Executor & Authorization Gateway
===================================================================
Enforces the enterprise execution contract:
  READ → SUGGEST → CONFIRM → EXECUTE

The approval gate binds the current actor and exact parameters. Known invalid,
unsupported and no-op requests preserve approval. Observed queue, simulation and
handoff states remain distinct. Consumption is caller-transaction scoped; this
legacy executor does not establish a durable pre-transport fence across crashes
or caller rollback. Reconcile UNKNOWN outcomes before retrying.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Union

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai_gateway.action_auth import AIActionAuthorizer
from app.infrastructure.tenancy.scope import require_organization_id
from app.modules.ai_agent.action_policy import NextBestActionType, ProposedActionDTO

logger = logging.getLogger(__name__)


@dataclass
class ActionResultDTO:
    """
    Standardized, truthful execution outcome returned by ActionExecutor.
    """
    action_type: NextBestActionType
    success: bool
    status: str                         # Observed effect, NOOP, INVALID_INPUT, NOT_IMPLEMENTED or UNKNOWN
    execution_id: str
    authorization_id: Optional[str] = None
    side_effect_id: Optional[str] = None
    error_message: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)
    executed_at: Optional[datetime] = None
    recorded_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_type": self.action_type.value,
            "success": self.success,
            "status": self.status,
            "execution_id": self.execution_id,
            "authorization_id": self.authorization_id,
            "side_effect_id": self.side_effect_id,
            "error_message": self.error_message,
            "details": self.details,
            "executed_at": self.executed_at.isoformat() if self.executed_at else None,
            "recorded_at": self.recorded_at.isoformat(),
        }


class GovernedActionExecutor:
    """
    Governed executor coordinating action authorization, parameter integrity verification,
    idempotent dispatch to domain subsystems, and truthful result auditing.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.authorizer = AIActionAuthorizer(db)

    async def execute(
        self,
        *,
        organization_id: Union[str, uuid.UUID],
        actor_id: str,
        proposal: ProposedActionDTO,
        parameters: Optional[Dict[str, Any]] = None,
        authorization_token: Optional[Union[str, uuid.UUID]] = None,
        authorization_id: Optional[Union[str, uuid.UUID]] = None,
        idempotency_key: Optional[str] = None,
    ) -> ActionResultDTO:
        auth_id = authorization_token or authorization_id
        return await self.execute_proposed_action(
            organization_id=organization_id,
            actor_id=actor_id,
            proposal=proposal,
            parameters=parameters,
            authorization_id=auth_id,
            idempotency_key=idempotency_key,
        )

    async def execute_proposed_action(
        self,
        *,
        organization_id: Union[str, uuid.UUID],
        actor_id: str,
        proposal: ProposedActionDTO,
        parameters: Optional[Dict[str, Any]] = None,
        authorization_id: Optional[Union[str, uuid.UUID]] = None,
        idempotency_key: Optional[str] = None,
    ) -> ActionResultDTO:
        """
        Executes a proposed action through the governed verification gate:
          1. Validates tenant boundary.
          2. If authorization is required, validates:
             - Authorization exists for this tenant
             - Not expired
             - Status is usable ('authorized')
             - Action type and resource match
             - Parameters hash exactly matches authorized hash
             - Consumes authorization on execution (single-use)
          3. Checks known non-execution before consuming the approval.
          4. Dispatches with an approval-derived subsystem idempotency key.
          5. Reports the subsystem observation, preserving UNKNOWN on errors.
        Caller rollback/crash durability is not established by this method.
        """
        org = require_organization_id(organization_id)
        exec_id = str(uuid.uuid4())
        action_type = proposal.action_type
        params = parameters if parameters is not None else proposal.parameters
        auth_id = authorization_id or proposal.authorization_id
        has_approval = False
        auth_args = None

        # ── Step 1: Authorization Gate (Enforces Token Integrity, Expiry & Replay Protection) ──
        approval_actions = {
            NextBestActionType.ASK_QUALIFICATION, NextBestActionType.SEND_PROPERTY,
            NextBestActionType.FOLLOW_UP, NextBestActionType.SCHEDULE_APPOINTMENT,
            NextBestActionType.CONFIRM_APPOINTMENT, NextBestActionType.HANDOFF_HUMAN,
        }
        if proposal.requires_authorization or action_type in approval_actions or auth_id:
            if not auth_id:
                logger.warning(
                    f"[ActionExecutor] Action {action_type.value} rejected: authorization required but absent."
                )
                return ActionResultDTO(
                    action_type=action_type,
                    success=False,
                    status="REJECTED",
                    execution_id=exec_id,
                    error_message="Authorization required for this action but authorization_id was not provided.",
                )

            resource_type = str(params.get("resource_type", "lead"))
            resource_id = str(params.get("resource_id", params.get("lead_id", "default")))

            try:
                # Hold the approval lock through policy evaluation. A known
                # pre-dispatch denial must not consume the reviewed action.
                auth_args = dict(authorization_id=auth_id, organization_id=org,
                    actor_id=actor_id, action_type=action_type.value,
                    resource_type=resource_type, resource_id=resource_id, parameters=params)
                await self.authorizer.verify(**auth_args, consume=False)
                has_approval = True
            except Exception as exc:
                logger.warning("[ActionExecutor] Authorization verification failed: %s", type(exc).__name__)
                return ActionResultDTO(
                    action_type=action_type,
                    success=False,
                    status="REJECTED",
                    execution_id=exec_id,
                    authorization_id=str(auth_id),
                    error_message=str(exc) if isinstance(exc, (PermissionError, ValueError)) else "Action authorization is unavailable.",
                )

        # ── Step 2: Phase 2 Governance Enforcement Gate (Sections 4, 5, 6) ─────
        from app.modules.autonomous_loop.phase2_governance import get_policy_engine, Phase2ActionType

        _NBA_TO_PHASE2 = {
            NextBestActionType.NO_ACTION: Phase2ActionType.NO_ACTION,
            NextBestActionType.ASK_QUALIFICATION: Phase2ActionType.UPDATE_QUALIFICATION_PROFILE,
            NextBestActionType.SEND_PROPERTY: Phase2ActionType.SEND_PROPERTY_RECOMMENDATIONS,
            NextBestActionType.ANSWER_QUESTION: Phase2ActionType.SUMMARIZE_LEAD,
            NextBestActionType.HANDLE_OBJECTION: Phase2ActionType.LOG_OBJECTION,
            NextBestActionType.FOLLOW_UP: Phase2ActionType.SEND_FOLLOW_UP,
            NextBestActionType.SCHEDULE_APPOINTMENT: Phase2ActionType.SCHEDULE_SITE_VISIT,
            NextBestActionType.CONFIRM_APPOINTMENT: Phase2ActionType.SCHEDULE_SITE_VISIT,
            NextBestActionType.HANDOFF_HUMAN: Phase2ActionType.TRIGGER_HUMAN_HANDOFF,
            NextBestActionType.WAIT: Phase2ActionType.NO_ACTION,
        }
        phase2_act = _NBA_TO_PHASE2.get(action_type, Phase2ActionType.NO_ACTION)
        policy_decision = get_policy_engine().evaluate(str(org), phase2_act, has_human_approval=has_approval)
        if not policy_decision.is_permitted:
            logger.warning(
                f"[GovernedActionExecutor] Action {action_type.value} BLOCKED by Phase 2 Governance: {policy_decision.block_reason}"
            )
            return ActionResultDTO(
                action_type=action_type,
                success=False,
                status="BLOCKED",
                execution_id=exec_id,
                authorization_id=str(auth_id) if auth_id else None,
                error_message=policy_decision.block_reason,
                details={
                    "governance_blocked": True,
                    "execution_mode": policy_decision.execution_mode.value,
                    "decision_id": policy_decision.decision_id,
                },
            )

        # ── Step 2: Dispatch to Underlying Domain Subsystem ───────────────────
        no_effect = self._non_execution_result(action_type, params, exec_id, str(auth_id) if auth_id else None)
        if no_effect is not None:
            return no_effect

        try:
            if auth_args is not None:
                await self.authorizer.verify(**auth_args, consume=True)
            return await self._dispatch(
                org=org,
                actor_id=actor_id,
                action_type=action_type,
                params=params,
                exec_id=exec_id,
                auth_id=str(auth_id) if auth_id else None,
                idempotency_key=idempotency_key,
            )
        except Exception as exc:
            logger.error("[ActionExecutor] Uncertain dispatch outcome: %s", type(exc).__name__)
            return ActionResultDTO(
                action_type=action_type,
                success=False,
                status="UNKNOWN",
                execution_id=exec_id,
                authorization_id=str(auth_id) if auth_id else None,
                error_message="Action outcome is unavailable. Reconcile before retrying.",
                details={"retryable": False},
            )

    @staticmethod
    def _non_execution_result(action_type, params, exec_id, auth_id):
        status = None
        message = None
        if action_type in {NextBestActionType.NO_ACTION, NextBestActionType.WAIT}:
            status, message = "NOOP", "No action was performed."
        elif action_type in {NextBestActionType.ANSWER_QUESTION, NextBestActionType.HANDLE_OBJECTION}:
            status, message = "NOT_IMPLEMENTED", "Use the reviewed draft workflow; this action performs no mutation."
        elif action_type in {NextBestActionType.ASK_QUALIFICATION, NextBestActionType.SEND_PROPERTY, NextBestActionType.FOLLOW_UP}:
            values = [params.get("conversation_id"), params.get("recipient") or params.get("recipient_identifier"),
                params.get("message_body") or params.get("content")]
            if any(not isinstance(value, str) or not value.strip() for value in values):
                status, message = "INVALID_INPUT", "An explicit conversation, recipient and reviewed message are required."
        elif action_type in {NextBestActionType.SCHEDULE_APPOINTMENT, NextBestActionType.CONFIRM_APPOINTMENT}:
            try:
                value = params.get("start_time") or params.get("preferred_date")
                if not params.get("lead_id") or not isinstance(value, str) or len(value) > 128:
                    raise ValueError()
                start = datetime.fromisoformat(value.replace("Z", "+00:00"))
                duration = params.get("duration_minutes", 45)
                if start.tzinfo is None or start.utcoffset() is None or start <= datetime.now(timezone.utc) or \
                    type(duration) is not int or not 15 <= duration <= 180:
                    raise ValueError()
            except (ValueError, TypeError, OverflowError):
                status, message = "INVALID_INPUT", "An explicit future time with timezone and a 15 through 180 minute duration are required."
        elif action_type == NextBestActionType.HANDOFF_HUMAN:
            if not isinstance(params.get("conversation_id"), str) or not params["conversation_id"].strip():
                status, message = "INVALID_INPUT", "An explicit conversation is required for human handoff."
        else:
            status, message = "NOT_IMPLEMENTED", "No execution contract exists for this action."
        if status is None:
            return None
        return ActionResultDTO(action_type=action_type, success=status == "NOOP", status=status,
            execution_id=exec_id, authorization_id=auth_id,
            error_message=None if status == "NOOP" else message,
            details={"effect_performed": False, "message": message})

    async def _dispatch(self, *, org: str, actor_id: str, action_type: NextBestActionType,
        params: Dict[str, Any], exec_id: str, auth_id: Optional[str], idempotency_key: Optional[str]) -> ActionResultDTO:
        """Report the subsystem's actual observation, never infer a completed effect."""
        no_effect = self._non_execution_result(action_type, params, exec_id, auth_id)
        if no_effect is not None:
            return no_effect
        # Exact consumed approval, rather than a freely chosen caller key, identifies
        # this legacy dispatch. It is not a durable pre-transport claim by itself.
        operation_key = f"ai-action:{auth_id}" if auth_id else None
        if action_type in {NextBestActionType.ASK_QUALIFICATION, NextBestActionType.SEND_PROPERTY, NextBestActionType.FOLLOW_UP}:
            from app.modules.communication.canonical_service import canonical_communication_service, CanonicalSenderType
            channel = params.get("channel", "whatsapp")
            msg = await canonical_communication_service.send_outbound_message(
                db=self.db, organization_id=org, conversation_id=params["conversation_id"],
                content=params.get("message_body") or params["content"], channel=channel,
                recipient_identifier=params.get("recipient") or params["recipient_identifier"],
                sender_type=CanonicalSenderType.AI_AGENT, sender_agent_id=actor_id,
                has_human_approval=auth_id is not None, idempotency_key=operation_key)
            observed = str(msg.delivery_status).lower()
            identifier = str(msg.id) if msg.id else None
            success = identifier is not None and observed in {"sent", "delivered", "read", "queued"}
            status = observed.upper() if success else "UNKNOWN"
            return ActionResultDTO(action_type=action_type, success=success, status=status,
                execution_id=exec_id, authorization_id=auth_id, side_effect_id=identifier,
                error_message=None if success else "Message outcome requires reconciliation before retry.",
                details={"delivery_status": observed, "channel": channel, "retryable": False})

        if action_type in {NextBestActionType.SCHEDULE_APPOINTMENT, NextBestActionType.CONFIRM_APPOINTMENT}:
            from app.modules.calendar.service import SchedulingOrchestratorService
            from app.modules.calendar.dto.calendar_schemas import BookingRequestDTO
            start = params.get("start_time") or params["preferred_date"]
            booking = await SchedulingOrchestratorService(self.db).book_meeting(
                dto=BookingRequestDTO(lead_id=str(params["lead_id"]), broker_id=actor_id,
                    property_id=params.get("property_id"), slot_start_utc=datetime.fromisoformat(start.replace("Z", "+00:00")),
                    duration_minutes=params.get("duration_minutes", 45),
                    notes=params.get("notes", "Scheduled via reviewed AI action"), idempotency_key=operation_key),
                organization_id=org, broker_id=actor_id)
            identifier = str(booking.id) if booking.id else None
            sync_status = booking.calendar_sync_status
            status = sync_status if identifier and sync_status in {"SIMULATED", "PROVIDER_ACKNOWLEDGED"} else "UNKNOWN"
            return ActionResultDTO(action_type=action_type, success=status != "UNKNOWN", status=status,
                execution_id=exec_id, authorization_id=auth_id, side_effect_id=identifier,
                details={"booking": booking.model_dump(mode="json"), "retryable": False})

        from app.modules.communication.canonical_service import canonical_communication_service
        handoff = await canonical_communication_service.request_human_handoff(db=self.db,
            organization_id=org, conversation_id=params["conversation_id"],
            reason=params.get("reason", "Customer requested human assistance."), actor_id=actor_id)
        success = handoff.get("status") == "handoff_activated" and handoff.get("control_mode") == "human" and \
            str(handoff.get("conversation_id")) == params["conversation_id"]
        return ActionResultDTO(action_type=action_type, success=success,
            status="HANDOFF_ACTIVATED" if success else "UNKNOWN", execution_id=exec_id,
            authorization_id=auth_id, side_effect_id=params["conversation_id"] if success else None,
            details=handoff)
