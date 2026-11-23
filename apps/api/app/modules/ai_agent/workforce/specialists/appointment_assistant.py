"""
WefyLabs AI Workforce — Appointment Assistant Specialist
Part 10 Canonical Appointment & Scheduling Role
"""
from __future__ import annotations

import time
from typing import Any, Dict, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ai_agent.workforce.enums import WorkforceRole, HandoffStatus
from app.modules.ai_agent.workforce.protocols import AgentHandoffDTO, AgentResultDTO
from app.modules.ai_agent.workforce.specialists.base import BaseWorkforceSpecialist
from app.modules.ai_agent.tool_executor.executor import ToolExecutor
from app.modules.ai_agent.workforce.policy import WorkforcePolicyEngine


class AppointmentAssistantSpecialist(BaseWorkforceSpecialist):
    @property
    def role(self) -> WorkforceRole:
        return WorkforceRole.APPOINTMENT_ASSISTANT

    def __init__(self, tool_executor: Optional[ToolExecutor] = None):
        self.tool_executor = tool_executor or ToolExecutor()

    async def execute(
        self,
        db: AsyncSession,
        context: Dict[str, Any],
        handoff: Optional[AgentHandoffDTO] = None,
    ) -> AgentResultDTO:
        t0 = time.monotonic()
        org_id = context.get("organization_id", "")
        lead_id = context.get("lead_id", "")
        session_id = context.get("session_id", "session-default")
        confirmed = bool(context.get("confirmed_action") is True)
        prop_id = context.get("property_id")
        preferred_date = context.get("preferred_date")

        # This legacy context flag has no actor-bound approval provenance.
        # Do not invoke a write adapter or manufacture an execution receipt.
        if confirmed:
            return AgentResultDTO(
                agent_id=self.role,
                status=HandoffStatus.FAILED,
                summary="Booking is unavailable through the legacy appointment assistant.",
                data={"status": "NOT_IMPLEMENTED", "records_changed": False,
                      "provider_attempted": False, "buyer_confirmation_status": "NOT_RECORDED"},
                recommended_next_action="use_reviewed_calendar_workflow",
                duration_ms=int((time.monotonic() - t0) * 1000),
            )

        tool_results = []
        # 1. Fetch verified available slots from calendar service
        WorkforcePolicyEngine.validate_tool_call(
            self.role, "get_available_slots", {"days_ahead": 7}, {"organization_id": org_id}
        )
        slots_res = await self.tool_executor.run(
            db=db,
            session_id=session_id,
            turn_index=1,
            tool_name="get_available_slots",
            arguments={"days_ahead": 7, **({"property_id": prop_id} if prop_id else {})},
            context={"organization_id": org_id, "lead_id": lead_id},
        )
        tool_results.append({"tool": "get_available_slots", "result": slots_res.result, "success": slots_res.success})

        # Slot suggestions are not a provider acknowledgement or a buyer response.
        data = slots_res.result if isinstance(slots_res.result, dict) else {}
        available = (slots_res.success and isinstance(data.get("slots"), list)
                     and not data.get("error"))
        return AgentResultDTO(
            agent_id=self.role,
            status=HandoffStatus.CONFIRMATION_REQUIRED if available else HandoffStatus.FAILED,
            summary=("Viewing slot suggestions retrieved for human review. No booking was made."
                     if available else "Viewing slot suggestions are unavailable. No booking was made."),
            data={"available_slots": data.get("slots", []) if available else [],
                  "property_id": prop_id, "proposed_date": preferred_date,
                  "availability_status": "SUGGESTED_UNVERIFIED" if available else "UNAVAILABLE",
                  "booking_status": "NOT_IMPLEMENTED", "booking_records_changed": False,
                  "buyer_confirmation_status": "NOT_RECORDED"},
            tool_results=tool_results,
            confirmation_required=available,
            recommended_next_action="use_reviewed_calendar_workflow",
            duration_ms=int((time.monotonic() - t0) * 1000),
        )
