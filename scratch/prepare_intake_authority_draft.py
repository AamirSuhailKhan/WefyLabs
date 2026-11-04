import hashlib,json,re
from pathlib import Path
base=Path('apps/api/app/modules')
out=Path('scratch/intake-authority-draft'); out.mkdir(exist_ok=True)
paths={'intake':base/'lead_acquisition/services/universal_intake_service.py','customer':base/'customer_intelligence/service.py'}
manifest={k:{'path':str(v),'sha256':hashlib.sha256(v.read_bytes()).hexdigest()} for k,v in paths.items()}
s=paths['intake'].read_text(encoding='utf-8')
s=s.replace('from app.models.organization import OrganizationMember','from app.models.organization import Organization, OrganizationMember',1)
anchor='        if not dto.validate_contact_present():'
s=s.replace(anchor,'        actor_role = await self._authenticated_actor_role(org_uuid, actor_id)\n        authenticated_actor = bool(actor_role)\n        can_update_existing = False\n\n'+anchor,1)
a=s.index('            # 1. Update mutable fields')
b=s.index('            # 2. Source Attribution',a)
s=s[:a]+'''            can_update_existing = authenticated_actor and (
                actor_role in {"owner", "admin", "manager"}
                or uuid.UUID(str(actor_id)) == lead.broker_id
            )
            if can_update_existing:
                if name_norm and (not lead.name or lead.name == "Unnamed Lead"):
                    lead.name = name_norm
                if email_norm and not lead.email:
                    lead.email = email_norm
                lead.last_message_at = datetime.now(timezone.utc)
                lead.updated_at = datetime.now(timezone.utc)
            else:
                identity_outcome = "UNVERIFIED_CONTACT_MATCH"

'''+s[b:]
a=s.index('            if dto.property_type:',s.index('            # 3. Owner Preservation'))
b=s.index('            # 4. Update Requirements',a)
s=s[:a]+s[b:]
a=s.index('            await self._apply_requirement_updates(',s.index('            # 4. Update Requirements'))
b=s.index('\n            # 5. Conversation Linking',a)
call=s[a:b].rstrip()
call=call.replace('                city_norm=city_norm','                city_norm=city_norm,\n                authenticated_actor=True,')
s=s[:a]+'            if can_update_existing:\n'+''.join('    '+line+'\n' for line in call.splitlines())+s[b:]
s=s.replace('            if dto.conversation_id:\n                await self._link_conversation', '            if dto.conversation_id and can_update_existing:\n                await self._link_conversation',1)
s=s.replace('activity_type="lead_reengaged",\n                    title="Lead Re-engaged",','activity_type="lead_reengaged" if can_update_existing else "unverified_inquiry",\n                    title="Lead Re-engaged" if can_update_existing else "Unverified inquiry received",',1)
a=s.index('            # 6. Apply Initial Requirements Memory')
b=s.index('            # 7. Conversation Linking',a)
section=s[a:b].replace('                city_norm=city_norm','                city_norm=city_norm,\n                authenticated_actor=authenticated_actor,')
s=s[:a]+section+s[b:]
s=s.replace('        if sanitized_msg:\n            try:', '        if sanitized_msg and (is_new_lead or can_update_existing):\n            try:',1)
a=s.index('        # B. Qualification Activation')
b=s.index('        # Mark event processed',a)
block=s[a:b].rstrip()
s=s[:a]+'        if is_new_lead or can_update_existing:\n'+''.join('    '+line+'\n' for line in block.splitlines())+'''        else:
            activations_report.update({
                key: "not_started_unverified_contact_match"
                for key in ("qualification", "matching", "follow_up", "revenue_autopilot")
            })

'''+s[b:]
s=s.replace('"lead.ingested" if is_new_lead else "lead.reengaged"','"lead.ingested" if is_new_lead else ("lead.reengaged" if can_update_existing else "lead.unverified_inquiry_received")')
s=s.replace('StandardDomainEvents.LEAD_CREATED if is_new_lead else StandardDomainEvents.LEAD_UPDATED','StandardDomainEvents.LEAD_CREATED if is_new_lead else (StandardDomainEvents.LEAD_UPDATED if can_update_existing else "lead.unverified_inquiry_received")')
a=s.index('    async def _apply_requirement_updates(')
section=s[a:]
section=section.replace('        city_norm: Optional[str],\n','        city_norm: Optional[str],\n        authenticated_actor: bool = False,\n',1)
section=section.replace('source="IMPORTED" if dto.source_type == UniversalSourceType.CSV else "CUSTOMER_STATED",','source=("IMPORTED" if dto.source_type == UniversalSourceType.CSV else "AGENT_CONFIRMED") if authenticated_actor else "UNVERIFIED",\n                confidence=None if authenticated_actor else 0.0,',1)
s=s[:a]+section
helper='''    async def _authenticated_actor_role(self, organization_id, actor_id):
        if not actor_id or actor_id == "system":
            return ""
        try:
            actor_uuid = uuid.UUID(str(actor_id))
        except (ValueError, TypeError) as error:
            raise ValueError("Invalid authenticated intake actor") from error
        available = await self.db.scalar(select(Broker.id).where(
            Broker.id == actor_uuid, Broker.onboarding_status != "SUSPENDED",
        ))
        if available is None:
            raise ValueError("Authenticated intake actor is unavailable")
        role = await self.db.scalar(select(OrganizationMember.role).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.broker_id == actor_uuid,
        ))
        if role is not None:
            return role
        # Preserve only an actual, owner-keyed legacy workspace. Public callers
        # cannot provide actor_id through the intake DTO.
        if actor_uuid == organization_id and await self.db.get(Organization, organization_id) is None:
            return "owner"
        raise ValueError("Authenticated intake actor is not a member of the organization")

'''
s=s.replace('    async def _get_lead(',helper+'    async def _get_lead(',1)
compile(s,'draft_intake.py','exec')
(out/'universal_intake_service.py').write_text(s,encoding='utf-8')
s=paths['customer'].read_text(encoding='utf-8')
a=s.index('    async def update_requirements(')
b=s.index('\n    async def ',a+1)
part=s[a:b]
part=part.replace('        # Helper to update or reject a key based on provenance','''        accepted_keys = set()
        canonical = {
            "budget_max": lead.budget_max, "budget_min": lead.budget_min,
            "preferred_locations": list(lead.preferred_locations or []),
            "property_types": [lead.property_type] if lead.property_type else [],
            "timeline": lead.timeline, "financing_required": lead.loan_status,
        }

        # Helper to update or reject a key based on provenance''',1)
part=part.replace('            if existing:\n                existing_rank', '''            if existing is None and incoming_rank < 85:
                known = canonical.get(key)
                incoming = val_json.get("locations" if key == "preferred_locations" else key)
                equal = (set(known) == set(incoming)) if isinstance(known, list) and isinstance(incoming, list) else known == incoming
                if known not in (None, "", [], {}) and not equal:
                    return
            if existing:
                existing_rank''',1)
part=part.replace('                # Supersede and archive old version','''                if existing.value_json == val_json and existing.source_type == incoming_source and existing.confidence == calc_confidence:
                    return
                # Supersede and archive old version''',1)
part=part.replace('                self.db.add(new_rec)\n','                self.db.add(new_rec)\n            accepted_keys.add(key)\n',1)
keymap={'budget_max':'budget_max','budget_min':'budget_min','preferred_locations':'preferred_locations','property_type':'property_types','timeline':'timeline','loan_status':'financing_required'}
for attr,key in keymap.items():
    pattern=r'if incoming_rank >= 80( and dto\.property_types)?:\n(\s+lead\.'+attr+r' = )'
    part,count=re.subn(pattern,lambda m:'if incoming_rank >= 80 and "'+key+'" in accepted_keys'+(m[1] or '')+':\n'+m[2],part)
    assert count==1,(attr,count)
part=part.replace('''        if dto.currency:
            if incoming_rank >= 80:
                lead.budget_currency = dto.currency''','''        if dto.currency and dto.currency != lead.budget_currency:
            budget_requested = dto.budget_max is not None or dto.budget_min is not None
            budget_accepted = bool(accepted_keys & {"budget_max", "budget_min"})
            if incoming_rank >= 85 and (not budget_requested or budget_accepted):
                lead.budget_currency = dto.currency
                accepted_keys.add("currency")''',1)
part=part.replace('        lead.updated_at = now\n','''        if not accepted_keys:
            return await self.get_requirement_profile(organization_id, customer_id, expected_broker_id=expected_broker_id)
        lead.updated_at = now
''',1)
# Serialize conflicting requirement writers on the actual parent row.
part=part.replace('        lead = (await self.db.execute(stmt_lead)).scalar_one_or_none()','        lead = (await self.db.execute(stmt_lead.with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()',1)
s=s[:a]+part+s[b:]
compile(s,'draft_customer.py','exec')
(out/'customer_intelligence_service.py').write_text(s,encoding='utf-8')
(out/'base-source-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('Prepared two isolated draft modules; production source unchanged.')
