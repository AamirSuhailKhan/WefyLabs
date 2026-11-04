"""Stage input validation without altering the running workflow candidate."""
import ast
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
out = root / 'scratch/intake-validation-draft'
out.mkdir(exist_ok=True)
paths = {
    'dto.py': 'apps/api/app/modules/lead_acquisition/dto/acquisition_dto.py',
    'intake.py': 'apps/api/app/modules/lead_acquisition/services/universal_intake_service.py',
    'public.py': 'apps/api/app/modules/lead_acquisition/controller/public_capture_controller.py',
}
mixin = '''class _BudgetInputModel(BaseModel):
    @field_validator("budget", "budget_min", "budget_max", mode="before", check_fields=False)
    @classmethod
    def validate_budget_input(cls, value):
        value = value.strip() or None if isinstance(value, str) else value
        _strict_budget(value)
        return value

    @field_validator("currency", mode="before", check_fields=False)
    @classmethod
    def normalize_budget_currency(cls, value):
        return value.strip().upper() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_budget_profile(self):
        values = [self.budget, self.budget_min, self.budget_max]
        explicit_currency = self.currency if "currency" in self.model_fields_set else None
        resolved = _resolve_budget_currency(values, explicit_currency)
        if resolved:
            self.currency = resolved
        overall, minimum, maximum = [_strict_budget(value) for value in values]
        minimum = overall if minimum is None else minimum
        maximum = overall if maximum is None else maximum
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError("Minimum budget cannot exceed maximum budget.")
        return self


'''
manifest = {}
for target, relative in paths.items():
    original = (root / relative).read_bytes()
    data = original.decode('utf-8').replace('\r\n', '\n')
    node = next(node for node in ast.parse(data).body if isinstance(node, ast.FunctionDef) and node.name == '_parse_flexible_budget')
    segment = ast.get_source_segment(data, node)
    signature = segment.splitlines()[0]
    body = '    parsed = _strict_budget(val)\n    return int(parsed) if parsed is not None else None' if target == 'intake.py' else '    return _strict_budget(val)'
    data = data.replace(segment, signature + '\n' + body, 1)
    marker = 'from decimal import Decimal'
    assert marker in data
    # Draft import is deliberately standalone; change to the application module
    # only when applying against the recorded base hashes after verification.
    data = data.replace(marker, 'from master_strict_budget_draft import parse_budget as _strict_budget, resolve_budget_currency as _resolve_budget_currency\n' + marker, 1)
    if target == 'dto.py':
        data = data.replace('from pydantic import BaseModel, Field, EmailStr, field_validator', 'from pydantic import BaseModel, Field, EmailStr, field_validator, model_validator', 1)
        data = data.replace('class PublicLeadCaptureDTO(BaseModel):', mixin + 'class PublicLeadCaptureDTO(_BudgetInputModel):', 1)
        data = data.replace('class CanonicalLeadIntakeDTO(BaseModel):', 'class CanonicalLeadIntakeDTO(_BudgetInputModel):', 1)
    if target == 'intake.py':
        data = data.replace('if not dto.budget_min and req_dict.get("budget_min") is not None:', 'if dto.budget_min is None and req_dict.get("budget_min") is not None:', 1)
        data = data.replace('if not dto.budget_max and req_dict.get("budget_max") is not None:', 'if dto.budget_max is None and req_dict.get("budget_max") is not None:', 1)
        old = '''        parsed_b_min = _parse_flexible_budget(dto.budget_min) or parsed_budget
        parsed_b_max = _parse_flexible_budget(dto.budget_max) or parsed_budget
        currency_norm = normalize_currency(dto.currency)'''
        new = '''        parsed_b_min = _parse_flexible_budget(dto.budget_min)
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
        currency_norm = normalize_currency(resolved_currency or dto.currency)'''
        assert old in data
        data = data.replace(old, new, 1)
        data = data.replace('        authenticated_actor = bool(actor_role)', '        authenticated_actor = bool(actor_role)\n        await self._validate_intake_parents(org_uuid, dto)', 1)
        helper = '''    async def _validate_intake_parents(self, organization_id, dto):
        from app.infrastructure.tenancy.scope import TenantIsolationError
        from app.models.property_models import PropertyListing

        normalized = {}
        for field in ("source_id", "campaign_id", "property_id"):
            value = getattr(dto, field)
            if value is None:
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

'''
        anchor = '    async def _authenticated_actor_role(self, organization_id, actor_id):'
        assert anchor in data
        data = data.replace(anchor, helper + anchor, 1)
    ast.parse(data, filename=relative)
    (out / target).write_text(data, encoding='utf-8')
    manifest[relative] = {'base_sha256': hashlib.sha256(original).hexdigest(), 'draft': target,
                          'draft_sha256': hashlib.sha256(data.encode()).hexdigest()}
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
print(json.dumps({'staged_files': len(manifest), 'production_applied': False}))
