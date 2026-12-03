"""Deterministic profile-only draft formatting, with no provider or database I/O.

Callers own current resource authority. Recorded profile text is neither verified
inventory nor source/contact permission; a draft establishes no sending authority.
"""
import re
from typing import Any, Dict, Optional

from app.models.lead import Lead


class ReengagementService:
    @staticmethod
    def _sanitize_untrusted_text(text: Optional[str]) -> str:
        if not isinstance(text,str):
            return ''
        cleaned=re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]",'',text)
        cleaned=' '.join(cleaned.split())
        cleaned=re.sub(r"(?i)(ignore\s+previous\s+instructions|system\s+prompt|send\s+secret)",'[filtered]',cleaned)
        return cleaned[:500].strip()

    @classmethod
    async def generate_reengagement_draft(
        cls,
        lead: Lead,
        days_inactive: Optional[int] = None,
        broker_name: str = "your advisor",
    ) -> Dict[str, Any]:
        """Format stored requirements as a question, without inventory/cost claims.

        broker_name remains a compatibility input; no advisor relationship is
        inferred or interpolated. Caller-supplied inactivity is not verified here.
        """
        name=cls._sanitize_untrusted_text(lead.name)
        property_type=cls._sanitize_untrusted_text(lead.property_type)
        locations=lead.preferred_locations
        location=next((value for item in locations[:10]
            if (value:=cls._sanitize_untrusted_text(item))), '') if isinstance(locations,list) else ''
        interest=property_type or 'a property'
        if location:
            interest+=' in '+location
        message=(f"Hi {name or 'there'}. Are you still looking for {interest}? "
                 "Let us know if your requirements or timeline have changed.")
        facts=[{'fact':key,'value':value,'basis':'RECORDED_PROFILE'} for key,value in
            [('lead_name',name),('property_type',property_type),('preferred_location',location)] if value]
        inactivity=days_inactive if type(days_inactive) is int and days_inactive>=0 else None
        return {'lead_id':str(lead.id),'lead_name':name or 'there','days_inactive':inactivity,
            'inactivity_basis':'UNVERIFIED_CALLER_VALUE' if inactivity is not None else 'UNKNOWN',
            'message_subject':'Checking your property requirements','message_body':message,
            'ai_generated':False,'grounded_facts':facts,'draft_basis':'RECORDED_PROFILE_ONLY',
            'budget_reference_status':'NOT_QUOTED','send_permission':'NOT_ESTABLISHED_BY_DRAFT',
            'recommended_action':'Review this draft and confirm current contact permission before any outreach.'}
