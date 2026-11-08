"""
Microsoft Graph / Outlook Calendar API Provider Integration
===========================================================
Implements CalendarProvider for Microsoft 360 / Microsoft Graph API.
Supports Microsoft Teams virtual meeting URL generation, FreeBusy schedule queries,
event creation, updates, and cancellations.
"""

import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
import httpx

from app.modules.calendar.providers.provider_interface import CalendarProvider, require_calendar_write_enabled
from app.modules.calendar.exceptions import CalendarNotConnected, CalendarAPIError

logger = logging.getLogger(__name__)

class MicrosoftGraphCalendarProvider(CalendarProvider):
    """
    Credential-required adapter. Missing or failed results never imply success.
    """

    def __init__(self, client_id: Optional[str] = None, client_secret: Optional[str] = None, tenant_id: Optional[str] = None):
        self.client_id = client_id
        self.client_secret = client_secret
        self.tenant_id = tenant_id or "common"
        self.base_url = "https://graph.microsoft.com/v1.0"

    async def get_availability(
        self,
        account_email: str,
        start_utc: datetime,
        end_utc: datetime,
        access_token: Optional[str] = None
    ) -> List[Dict[str, datetime]]:
        """
        Queries Microsoft Graph getSchedule API for busy time slots.
        """
        if not access_token:
            raise CalendarNotConnected("Microsoft Calendar is not connected")

        url = f"{self.base_url}/me/calendar/getSchedule"
        headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
        payload = {
            "schedules": [account_email],
            "startTime": {"dateTime": start_utc.isoformat(), "timeZone": "UTC"},
            "endTime": {"dateTime": end_utc.isoformat(), "timeZone": "UTC"},
            "availabilityViewInterval": 30
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    value_list = data.get("value", [])
                    if value_list and not value_list[0].get("error") and "scheduleItems" in value_list[0]:
                        schedule_items = value_list[0].get("scheduleItems", [])
                        return [
                            {
                                "start": datetime.fromisoformat(item["start"]["dateTime"].replace("Z", "+00:00")),
                                "end": datetime.fromisoformat(item["end"]["dateTime"].replace("Z", "+00:00"))
                            }
                            for item in schedule_items
                            if item.get("status") in ("busy", "tentative", "oof")
                        ]
        except Exception as e:
            logger.error(f"[MicrosoftGraph] Error querying schedule: {e}")

        raise CalendarAPIError("Microsoft Calendar availability could not be verified", status_code=502)

    async def create_event(
        self,
        account_email: str,
        title: str,
        start_utc: datetime,
        end_utc: datetime,
        description: Optional[str] = None,
        location: Optional[str] = None,
        attendee_emails: Optional[List[str]] = None,
        virtual_provider: str = "NONE",
        access_token: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Creates an event in Outlook with optional Microsoft Teams meeting link.
        """
        if not access_token:
            raise CalendarNotConnected("Microsoft Calendar is not connected")

        require_calendar_write_enabled()
        url = f"{self.base_url}/me/events"
        headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}

        event_body: Dict[str, Any] = {
            "subject": title,
            "body": {"contentType": "HTML", "content": description or ""},
            "start": {"dateTime": start_utc.isoformat(), "timeZone": "UTC"},
            "end": {"dateTime": end_utc.isoformat(), "timeZone": "UTC"},
            "location": {"displayName": location or "Online / Site Visit"},
            "attendees": [
                {"emailAddress": {"address": e}, "type": "required"}
                for e in (attendee_emails or [])
            ]
        }

        if virtual_provider == "MICROSOFT_TEAMS":
            event_body["isOnlineMeeting"] = True
            event_body["onlineMeetingProvider"] = "teamsForBusiness"

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=event_body, headers=headers)
                if resp.status_code in (200, 201):
                    data = resp.json()
                    if not isinstance(data.get("id"), str) or not data["id"]:
                        raise CalendarAPIError("Microsoft event response has no event ID", status_code=502)
                    online_info = data.get("onlineMeeting") or {}
                    join_url = online_info.get("joinUrl") or data.get("webLink")
                    return {
                        "external_event_id": data["id"],
                        "meeting_url": join_url,
                        "status": "confirmed"
                    }
        except Exception as e:
            logger.error(f"[MicrosoftGraph] Error creating event: {e}")

        raise CalendarAPIError("Microsoft Calendar event creation was not confirmed", status_code=502)

    async def update_event(
        self,
        account_email: str,
        external_event_id: str,
        start_utc: datetime,
        end_utc: datetime,
        access_token: Optional[str] = None
    ) -> bool:
        """
        Updates start and end times of an existing Microsoft Graph event.
        """
        if not access_token:
            raise CalendarNotConnected("Microsoft Calendar is not connected")

        require_calendar_write_enabled()
        url = f"{self.base_url}/me/events/{external_event_id}"
        headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
        patch_body = {
            "start": {"dateTime": start_utc.isoformat(), "timeZone": "UTC"},
            "end": {"dateTime": end_utc.isoformat(), "timeZone": "UTC"}
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.patch(url, json=patch_body, headers=headers)
                if resp.status_code == 200:
                    return True
        except Exception as e:
            logger.error(f"[MicrosoftGraph] Error patching event: {e}")
        raise CalendarAPIError("Microsoft Calendar update was not confirmed", status_code=502)

    async def cancel_event(
        self,
        account_email: str,
        external_event_id: str,
        access_token: Optional[str] = None
    ) -> bool:
        """
        Deletes/cancels an event from Microsoft Calendar.
        """
        if not access_token:
            raise CalendarNotConnected("Microsoft Calendar is not connected")

        require_calendar_write_enabled()

        url = f"{self.base_url}/me/events/{external_event_id}"
        headers = {"Authorization": f"Bearer {access_token}"}

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.delete(url, headers=headers)
                if resp.status_code in (200, 204):
                    return True
        except Exception as e:
            logger.error(f"[MicrosoftGraph] Error deleting event: {e}")
        raise CalendarAPIError("Microsoft Calendar cancellation was not confirmed", status_code=502)
