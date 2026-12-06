"""
FastAPI Router for Calendar, Meeting, Viewing & Scheduling Intelligence Engine
================================================================================
Exposes production REST APIs for finding available slots, booking appointments,
rescheduling, cancellations, multi-property itineraries, AI briefs, outcomes, and conflicts.
"""

import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.dependencies import TenantContext, get_current_tenant, get_db, get_current_broker
from app.models.broker import Broker
from app.models.calendar_models import Meeting
from app.config import settings
from app.modules.calendar.service import SchedulingOrchestratorService
from app.modules.calendar.dto.calendar_schemas import (
    SlotSearchRequestDTO, SlotSearchResponseDTO, BookingRequestDTO, BookingResponseDTO,
    RescheduleRequestDTO, CancellationRequestDTO, ItineraryRequestDTO, ItineraryResponseDTO,
    RecordOutcomeRequestDTO, MeetingOutcomeDTO, MeetingPreparationBriefDTO,
    NoShowPredictionDTO, CalendarConflictDTO
)

router = APIRouter(prefix="/calendar", tags=["Calendar, Meeting & Scheduling Intelligence Engine"])
logger = logging.getLogger(__name__)


async def _get_tenant_meeting(
    db: AsyncSession, meeting_id: str, tenant: TenantContext
) -> Meeting:
    """Load a meeting only when it belongs to the authenticated tenant.

    Returning 404 for a foreign record prevents ID enumeration and ensures every
    meeting operation applies an object-level tenant boundary before invoking
    the scheduling service.
    """
    result = await db.execute(
        select(Meeting).where(
            Meeting.id == meeting_id,
            Meeting.organization_id == tenant.organization_id,
        )
    )
    meeting = result.scalar_one_or_none()
    if meeting is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found.")
    return meeting


@router.post("/slots/search", response_model=SlotSearchResponseDTO)
async def search_available_slots_endpoint(
    req: SlotSearchRequestDTO,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    tenant: TenantContext = Depends(get_current_tenant),
):
    """
    Finds verified common meeting and viewing slots across broker working hours and property access windows.
    """
    try:
        service = SchedulingOrchestratorService(db)
        return await service.search_available_slots(req, tenant.organization_id)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception:
        logger.exception("Calendar slot search failed for broker=%s", current_broker.id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Calendar slot search failed. Please retry.")


@router.post("/book", response_model=BookingResponseDTO)
async def book_appointment_endpoint(
    dto: BookingRequestDTO,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    tenant: TenantContext = Depends(get_current_tenant),
):
    """
    Acquires 5-minute collision hold, creates external calendar event, and confirms appointment.
    """
    from app.infrastructure.security.recovery_profile import RECOVERY_PREVIEW, resolve_application_profile
    if resolve_application_profile(settings.ENV, settings.APPLICATION_PROFILE,
            live_external_actions=settings.LIVE_EXTERNAL_ACTIONS_ENABLED) == RECOVERY_PREVIEW:
        from app.infrastructure.security.lead_read_access import require_lead
        await require_lead(db, dto.lead_id, tenant.organization_id, tenant.broker_id)
        raise HTTPException(503, detail={
            'code': 'RECOVERY_BOOKING_UNAVAILABLE',
            'message': 'Appointment booking is unavailable in Recovery preview. '
                       'No calendar invitation or appointment has been created.',
        }, headers={'Cache-Control': 'no-store'})
    try:
        service = SchedulingOrchestratorService(db)
        broker_id = str(current_broker.id)
        return await service.book_meeting(dto, tenant.organization_id, broker_id)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception:
        logger.exception("Calendar booking failed for broker=%s", current_broker.id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Calendar booking failed. Please retry.")


@router.get("/bookings", response_model=List[BookingResponseDTO])
async def list_tenant_bookings_endpoint(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    tenant: TenantContext = Depends(get_current_tenant),
):
    """
    List all meetings and site visits belonging to the authenticated tenant.
    Guarantees strict tenant isolation by organization_id.
    """
    stmt = (
        select(Meeting)
        .where(Meeting.organization_id == tenant.organization_id)
        .order_by(Meeting.start_utc.asc())
    )
    result = await db.execute(stmt)
    meetings = result.scalars().all()
    return [BookingResponseDTO.model_validate(m) for m in meetings]


@router.get("/bookings/{meeting_id}", response_model=BookingResponseDTO)
async def get_booking_details_endpoint(
    meeting_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    tenant: TenantContext = Depends(get_current_tenant),
):
    """
    Retrieves appointment details, status, virtual link, and location.
    """
    meeting = await _get_tenant_meeting(db, meeting_id, tenant)
    return BookingResponseDTO.model_validate(meeting)


@router.post("/bookings/{meeting_id}/reschedule", response_model=BookingResponseDTO)
async def reschedule_booking_endpoint(
    meeting_id: str,
    dto: RescheduleRequestDTO,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    tenant: TenantContext = Depends(get_current_tenant),
):
    """
    Atomically reschedules appointment and updates external calendar events.
    """
    try:
        await _get_tenant_meeting(db, meeting_id, tenant)
        service = SchedulingOrchestratorService(db)
        return await service.reschedule_meeting(meeting_id, dto)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception:
        logger.exception("Calendar reschedule failed for broker=%s meeting=%s", current_broker.id, meeting_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Calendar reschedule failed. Please retry.")


@router.post("/bookings/{meeting_id}/cancel")
async def cancel_booking_endpoint(
    meeting_id: str,
    dto: CancellationRequestDTO,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    tenant: TenantContext = Depends(get_current_tenant),
):
    """
    Cancels appointment and removes external calendar events.
    """
    try:
        await _get_tenant_meeting(db, meeting_id, tenant)
        service = SchedulingOrchestratorService(db)
        await service.cancel_meeting(meeting_id, dto)
        return {"status": "cancelled", "meeting_id": meeting_id}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception:
        logger.exception("Calendar cancellation failed for broker=%s meeting=%s", current_broker.id, meeting_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Calendar cancellation failed. Please retry.")


@router.post("/itineraries", response_model=ItineraryResponseDTO)
async def calculate_viewing_itinerary_endpoint(
    dto: ItineraryRequestDTO,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    tenant: TenantContext = Depends(get_current_tenant),
):
    """
    Optimizes multi-property viewing itinerary and calculates transit travel windows.
    """
    service = SchedulingOrchestratorService(db)
    return await service.calculate_viewing_itinerary(dto, tenant.organization_id)


@router.get("/bookings/{meeting_id}/brief", response_model=MeetingPreparationBriefDTO)
async def get_meeting_brief_endpoint(
    meeting_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    tenant: TenantContext = Depends(get_current_tenant),
):
    """
    Retrieves or generates the pre-meeting AI preparation brief for the sales agent.
    """
    try:
        await _get_tenant_meeting(db, meeting_id, tenant)
        service = SchedulingOrchestratorService(db)
        return await service.get_or_generate_brief(meeting_id)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception:
        logger.exception("Calendar meeting brief failed for broker=%s meeting=%s", current_broker.id, meeting_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Calendar meeting brief failed. Please retry.")


@router.get("/bookings/{meeting_id}/no-show", response_model=NoShowPredictionDTO)
async def get_no_show_prediction_endpoint(
    meeting_id: str,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    tenant: TenantContext = Depends(get_current_tenant),
):
    """
    Evaluates no-show propensity and returns preventative confirmation recommendations.
    """
    try:
        await _get_tenant_meeting(db, meeting_id, tenant)
        if not settings.ENABLE_UNCALIBRATED_NO_SHOW:
            raise HTTPException(status_code=503, detail={"code": "UNVALIDATED_PREDICTION_DISABLED",
                                                       "message": "No calibrated no-show probability is available."})
        service = SchedulingOrchestratorService(db)
        return await service.predict_no_show(meeting_id)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception:
        logger.exception("No-show prediction failed for broker=%s meeting=%s", current_broker.id, meeting_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="No-show prediction failed. Please retry.")


@router.post("/bookings/{meeting_id}/outcome", response_model=MeetingOutcomeDTO)
async def record_meeting_outcome_endpoint(
    meeting_id: str,
    dto: RecordOutcomeRequestDTO,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    tenant: TenantContext = Depends(get_current_tenant),
):
    """
    Records post-meeting outcome, feedback, and updates CRM pipeline stage.
    """
    try:
        await _get_tenant_meeting(db, meeting_id, tenant)
        service = SchedulingOrchestratorService(db)
        return await service.record_meeting_outcome(meeting_id, dto)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception:
        logger.exception("Meeting outcome failed for broker=%s meeting=%s", current_broker.id, meeting_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Meeting outcome failed. Please retry.")


@router.get("/conflicts", response_model=List[CalendarConflictDTO])
async def list_calendar_conflicts_endpoint(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker),
    tenant: TenantContext = Depends(get_current_tenant),
):
    """
    Lists external calendar synchronization conflicts for review.
    """
    service = SchedulingOrchestratorService(db)
    return await service.list_conflicts(tenant.organization_id)


# ─── Google Calendar OAuth & Token Management Endpoints ─────────────────────────

from pydantic import BaseModel

class GoogleCalendarConnectResponse(BaseModel):
    auth_url: str
    state: str

class GoogleCalendarCallbackRequest(BaseModel):
    code: str
    state: str
    redirect_uri: Optional[str] = None

class GoogleCalendarStatusResponse(BaseModel):
    is_connected: bool
    provider: str = "GOOGLE"
    account_email: Optional[str] = None
    status: str
    connected_at: Optional[str] = None
    last_sync_at: Optional[str] = None


@router.get("/google/connect", response_model=GoogleCalendarConnectResponse)
async def get_google_calendar_connect_url(
    redirect_uri: Optional[str] = None,
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Generates a secure OAuth 2.0 authorization URL for connecting Google Calendar.
    Requires broker authentication and generates a CSRF-signed state token.
    """
    from app.modules.calendar.auth.calendar_oauth_service import CalendarOAuthService
    try:
        auth_url, state = CalendarOAuthService.generate_calendar_auth_url(current_broker, redirect_uri)
        return GoogleCalendarConnectResponse(auth_url=auth_url, state=state)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post("/google/callback")
async def exchange_google_calendar_callback(
    req: GoogleCalendarCallbackRequest,
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Validates CSRF state, exchanges authorization code for tokens, encrypts credentials,
    and establishes the broker's active Google Calendar connection.
    """
    from app.modules.calendar.auth.calendar_oauth_service import CalendarOAuthService
    try:
        cal_account = await CalendarOAuthService.exchange_calendar_oauth_code(
            db=db,
            broker=current_broker,
            code=req.code,
            state=req.state,
            redirect_uri=req.redirect_uri
        )
        return {
            "success": True,
            "provider": "GOOGLE",
            "account_email": cal_account.account_email,
            "is_connected": True,
            "message": f"Successfully connected Google Calendar for {cal_account.account_email}."
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/google/status", response_model=GoogleCalendarStatusResponse)
async def get_google_calendar_status(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Returns connection status and connected Google Calendar account email for authenticated broker.
    """
    from app.modules.calendar.auth.calendar_oauth_service import CalendarOAuthService
    status_data = await CalendarOAuthService.get_calendar_status(db, current_broker)
    return GoogleCalendarStatusResponse(**status_data)


@router.post("/google/disconnect")
async def disconnect_google_calendar(
    db: AsyncSession = Depends(get_db),
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Disconnects Google Calendar and purges stored encrypted tokens while preserving historical meeting records.
    """
    from app.modules.calendar.auth.calendar_oauth_service import CalendarOAuthService
    await CalendarOAuthService.disconnect_calendar(db, current_broker)
    return {
        "success": True,
        "is_connected": False,
        "message": "Google Calendar integration successfully disconnected."
    }


@router.post("/google/reauthorize", response_model=GoogleCalendarConnectResponse)
async def reauthorize_google_calendar(
    redirect_uri: Optional[str] = None,
    current_broker: Broker = Depends(get_current_broker)
):
    """
    Generates a new OAuth consent URL to re-authorize an expired or revoked connection.
    """
    from app.modules.calendar.auth.calendar_oauth_service import CalendarOAuthService
    try:
        auth_url, state = CalendarOAuthService.generate_calendar_auth_url(current_broker, redirect_uri)
        return GoogleCalendarConnectResponse(auth_url=auth_url, state=state)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))
