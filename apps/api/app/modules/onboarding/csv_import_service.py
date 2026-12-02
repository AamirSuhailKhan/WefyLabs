"""
PART 31 — Sanitized Onboarding CSV Import Service
=================================================
Enterprise ingestion for leads and properties with:
- Formula Injection (CWE-1236) sanitization (=, +, -, @, \t, \r neutralization)
- Strict batch limits (<= 250 rows, <= 2MB)
- Tenant-scoped duplicate detection (phone/email for leads, title/project for properties)
- Transactional atomic commit with rollback safety
- Audit logging for SOC2 compliance
"""
import io
import csv
import re
import uuid
import logging
import math
from typing import Optional, List, Dict, Any
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.broker import Broker
from app.models.lead import Lead
from app.models.property_models import PropertyListing
from app.modules.onboarding.dto import (
    CsvImportPreviewDTO,
    CsvImportCommitDTO,
    CsvImportResultDTO,
)
from app.services.audit_service import AuditLogService
from app.infrastructure.tenancy.scope import resolve_organization_id_for_broker, tenant_lead_filter
from app.models.organization import Organization
from app.modules.lead_acquisition.services.normalization_service import normalize_email

logger = logging.getLogger("beetlelabs.onboarding.csv_import")

MAX_IMPORT_ROWS = 250
DANGEROUS_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> str:
    """
    Neutralizes CSV formula injection attempts (CWE-1236).
    Prepends a single quote if the cell begins with dangerous calculation symbols.
    """
    if value is None:
        return ""
    val_str = str(value)
    if val_str.startswith(DANGEROUS_FORMULA_PREFIXES):
        return f"'{val_str}"
    stripped = val_str.strip()
    if stripped.startswith(DANGEROUS_FORMULA_PREFIXES):
        return f"'{stripped}"
    return stripped


class OnboardingCsvImportService:
    """
    Parses, validates, and persists initial tenant CSV data without security risks.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def _existing_contact_keys(self, org_id, broker_id):
        """Use the same canonical email normalization as intake, within its CSV scope."""
        rows = (await self.db.execute(select(Lead.phone, Lead.email).where(
            tenant_lead_filter(org_id, broker_id), Lead.deleted_at.is_(None)))).all()
        phones = {re.sub(r"[^\d+]", "", row.phone or "") for row in rows}
        emails = {email for row in rows if (email := normalize_email(row.email)[0])}
        return phones, emails

    async def preview_csv(
        self,
        broker: Broker,
        raw_csv_text: str,
        entity_type: str = "leads",
        filename: str = "import.csv",
        include_all_valid: bool = False,
    ) -> CsvImportPreviewDTO:
        """
        Parses CSV, checks for formula injection, validates schema, and detects duplicates.
        Does not write to database.
        """
        if entity_type not in ("leads", "properties"):
            raise ValueError("entity_type must be leads or properties")
        if len(raw_csv_text.encode("utf-8")) > 2 * 1024 * 1024:
            raise ValueError("CSV exceeds the 2 MB limit")
        org_id = await self._organization(broker)
        clean_text = raw_csv_text.strip()
        if not clean_text:
            return CsvImportPreviewDTO(
                entity_type=entity_type,
                filename=filename,
                total_rows=0,
                valid_rows_count=0,
                duplicate_rows_count=0,
                invalid_rows_count=0,
                preview_items=[],
                validation_errors=["CSV content is empty."]
            )

        reader = csv.DictReader(io.StringIO(clean_text))
        rows = list(reader)

        if len(rows) > MAX_IMPORT_ROWS:
            return CsvImportPreviewDTO(
                entity_type=entity_type,
                filename=filename,
                total_rows=len(rows),
                valid_rows_count=0,
                duplicate_rows_count=0,
                invalid_rows_count=len(rows),
                preview_items=[],
                validation_errors=[f"CSV exceeds maximum allowable batch size of {MAX_IMPORT_ROWS} rows."]
            )

        # Pre-fetch existing records for duplicate check
        existing_phones = set()
        existing_emails = set()
        existing_titles = set()

        if entity_type == "leads":
            existing_phones, existing_emails = await self._existing_contact_keys(org_id, broker.id)
        else:
            stmt = select(PropertyListing.title).where(
                and_(or_(PropertyListing.organization_id == org_id, and_(PropertyListing.organization_id.is_(None), PropertyListing.broker_id == broker.id)), PropertyListing.deleted_at.is_(None))
            )
            res = await self.db.execute(stmt)
            existing_titles = set(res.scalars().all())

        valid_items: List[Dict[str, Any]] = []
        errors: List[str] = []
        duplicate_count = 0
        invalid_count = 0

        for idx, row in enumerate(rows, start=1):
            sanitized_row = {
                k.strip().lower(): sanitize_csv_cell(v) for k, v in row.items() if k
            }

            if entity_type == "leads":
                raw_phone = str(row.get("phone") or row.get("Phone") or "")
                phone = re.sub(r"[^\d+]", "", raw_phone)
                name = sanitized_row.get("name", "").strip()

                if not phone or len(phone) < 8:
                    errors.append(f"Row {idx}: Missing or invalid phone number.")
                    invalid_count += 1
                    continue

                email = normalize_email((row.get('email') or '').strip())[0]
                if phone in existing_phones or (email and email in existing_emails):
                    duplicate_count += 1
                    continue

                # Parse optional budget
                budget_min = self._safe_int(sanitized_row.get("budget_min"))
                budget_max = self._safe_int(sanitized_row.get("budget_max"))
                prop_type = sanitized_row.get("property_type") or None
                locations = [
                    loc.strip() for loc in sanitized_row.get("locations", "").split(";") if loc.strip()
                ]

                valid_items.append({
                    "name": name or None,
                    "phone": phone,
                    "email": (row.get('email') or '').strip() or None,
                    "currency": (row.get('currency') or row.get('budget_currency') or '').strip().upper() or None,
                    "budget_min": budget_min,
                    "budget_max": budget_max,
                    "property_type": prop_type,
                    "preferred_locations": locations,
                    "source": "csv_import",
                    "consent": str(row.get("consent", "")).strip().lower() == "true"
                })
                existing_phones.add(phone)  # prevent intra-file duplicates
                if email:
                    existing_emails.add(email)

            elif entity_type == "properties":
                title = sanitized_row.get("title", "").strip()
                price = self._safe_float(sanitized_row.get("price"))
                bedrooms = self._safe_int(sanitized_row.get("bedrooms"))
                bathrooms = self._safe_int(sanitized_row.get("bathrooms"))
                area_value = self._safe_float(sanitized_row.get("area") or sanitized_row.get("area_value"))
                if bedrooms is None or bathrooms is None or area_value is None or area_value <= 0:
                    errors.append(f"Row {idx}: Area, bedrooms and bathrooms must be explicitly recorded.")
                    invalid_count += 1
                    continue

                if not title or len(title) < 3:
                    errors.append(f"Row {idx}: Missing or invalid property title.")
                    invalid_count += 1
                    continue

                if price is None or price <= 0:
                    errors.append(f"Row {idx}: Missing or invalid price.")
                    invalid_count += 1
                    continue

                if title in existing_titles:
                    duplicate_count += 1
                    continue

                valid_items.append({
                    "title": title,
                    "price": price,
                    "bedrooms": bedrooms,
                    "bathrooms": bathrooms,
                    "area_value": area_value,
                    "city": sanitized_row.get("city") or None,
                    "locality": sanitized_row.get("locality") or None,
                    "property_type": sanitized_row.get("property_type") or "unspecified",
                    "description": sanitized_row.get("description", title)
                })
                existing_titles.add(title)

        return CsvImportPreviewDTO(
            entity_type=entity_type,
            filename=filename,
            total_rows=len(rows),
            valid_rows_count=len(valid_items),
            duplicate_rows_count=duplicate_count,
            invalid_rows_count=invalid_count,
            preview_items=valid_items if include_all_valid else valid_items[:10],
            validation_errors=errors[:10]
        )

    async def commit_import(
        self,
        broker: Broker,
        dto: CsvImportCommitDTO,
    ) -> CsvImportResultDTO:
        """Stage one atomic batch; only the caller commits the parent transaction.

        Legacy intake helpers commit internally. A connection-bound session in
        rollback_only mode flushes those writes without committing our caller's
        transaction. Any row failure rolls back the complete batch.
        """
        try:
            await self.db.flush()
            connection = await self.db.connection()
            async with AsyncSession(
                bind=connection, join_transaction_mode="rollback_only",
                expire_on_commit=False,
            ) as batch_db:
                scoped_broker = await batch_db.get(Broker, broker.id)
                if scoped_broker is None:
                    raise ValueError("Import broker is unavailable")
                result = await OnboardingCsvImportService(batch_db)._write_import(scoped_broker, dto)
                await batch_db.flush()
                return result
        except Exception:
            await self.db.rollback()
            raise

    async def _write_import(
        self,
        broker: Broker,
        dto: CsvImportCommitDTO
    ) -> CsvImportResultDTO:
        """
        Commits validated and sanitized items to the database inside an isolated transaction.
        """
        if len(dto.items) > MAX_IMPORT_ROWS:
            raise ValueError(f"Batch size exceeds limit of {MAX_IMPORT_ROWS} items.")

        org_id = await self._organization(broker)
        organization = await self.db.scalar(select(Organization).where(
            Organization.id == org_id, Organization.deleted_at.is_(None),
        ).with_for_update())
        if not organization:
            raise ValueError("Organization not found")
        from app.infrastructure.tenancy.scope import TenantIsolationError
        from app.services.rbac_service import RBACPermissionEvaluator

        permission = "lead.write" if dto.entity_type == "leads" else "property.write"
        permissions = await RBACPermissionEvaluator.get_user_permissions(self.db, broker.id, org_id)
        if broker.onboarding_status == "SUSPENDED" or not RBACPermissionEvaluator.matches_permission(permissions, permission):
            raise TenantIsolationError("IMPORT_WRITE_FORBIDDEN", "Your role cannot import these records.")
        if dto.entity_type == "properties":
            for item in dto.items:
                if not str(item.get("title", "")).strip():
                    raise ValueError("Every property requires a title")
                for key in ("price", "area_value", "bedrooms", "bathrooms"):
                    value = item.get(key)
                    try:
                        numeric = float(value)
                    except (ValueError, TypeError):
                        raise ValueError(f"Every property requires a numeric {key}")
                    if not math.isfinite(numeric) or numeric < 0 or (key in ("price", "area_value") and numeric == 0) or (key in ("bedrooms", "bathrooms") and not numeric.is_integer()):
                        raise ValueError(f"Invalid property {key}")

        imported_ids: List[str] = []
        skipped_count = 0

        if dto.entity_type == "leads":
            from app.modules.lead_acquisition.dto.acquisition_dto import (
                CanonicalLeadIntakeDTO,
                UniversalSourceType,
            )
            from app.modules.lead_acquisition.services.universal_intake_service import (
                UniversalIntakeService,
            )

            from app.infrastructure.outbox.domain_events import TransactionalEventPublisher

            intake_service = UniversalIntakeService(
                self.db, domain_publisher=TransactionalEventPublisher(self.db, str(org_id)),
            )
            existing_phones, existing_emails = await self._existing_contact_keys(org_id, broker.id)
            for item in dto.items:
                name = sanitize_csv_cell(item.get("name") or "") or None
                phone = item.get("phone")
                email = item.get("email")
                intake_dto = CanonicalLeadIntakeDTO(
                    source_type=UniversalSourceType.CSV,
                    external_source="csv_import",
                    external_lead_id=item.get("external_id"),
                    name=name,
                    phone=phone,
                    email=email,
                    property_type=item.get('property_type'),
                    preferred_locations=item.get('preferred_locations') or [],
                    budget_min=item.get('budget_min'),
                    budget_max=item.get('budget_max'),
                    currency=item.get('currency') or item.get('budget_currency'),
                    requirements={
                        "property_type": sanitize_csv_cell(item.get("property_type") or "") or None,
                        "preferred_locations": item.get("preferred_locations") or [],
                        "budget_min": item.get("budget_min"),
                        "budget_max": item.get("budget_max"),
                    },
                    landing_page="csv_bulk_import",
                    consent=item.get("consent") is True,
                )
                phone_key = re.sub(r"[^\d+]", "", intake_dto.phone or "")
                email_key = normalize_email(intake_dto.email)[0]
                if phone_key in existing_phones or (email_key and email_key in existing_emails):
                    skipped_count += 1
                    continue
                res = await intake_service.ingest_lead(
                    organization_id=str(org_id),
                    dto=intake_dto,
                    actor_id=str(broker.id),
                )
                if not res.lead_id:
                    raise ValueError("Lead import did not produce an accepted record")
                if res.is_duplicate:
                    # A resolver/alias/concurrent match can stage changes before
                    # returning duplicate. Never certify those as skipped writes.
                    raise ValueError("Contact matching changed after duplicate review. No batch rows were imported; review the source records.")
                accepted = await self.db.get(Lead, uuid.UUID(str(res.lead_id)))
                if accepted is None or accepted.organization_id != org_id or accepted.deleted_at is not None:
                    raise ValueError("Imported contact could not be reconciled to the selected workspace")
                imported_ids.append(str(res.lead_id))
                existing_phones.add(re.sub(r"[^\d+]", "", accepted.phone))
                accepted_email = normalize_email(accepted.email)[0]
                if accepted_email:
                    existing_emails.add(accepted_email)

        elif dto.entity_type == "properties":
            for item in dto.items:
                title = sanitize_csv_cell(item.get("title", ""))
                prop = PropertyListing(
                    broker_id=broker.id,
                    organization_id=org_id,
                    title=title,
                    description=sanitize_csv_cell(item.get("description", title)),
                    price=float(item["price"]),
                    currency_code=item.get("currency_code") or organization.currency_code,
                    area_value=float(item["area_value"]),
                    area_unit="sqft",
                    bedrooms=int(item["bedrooms"]),
                    bathrooms=int(item["bathrooms"]),
                    city=sanitize_csv_cell(item.get("city") or "") or None,
                    locality=sanitize_csv_cell(item.get("locality") or "") or None,
                    property_type=sanitize_csv_cell(item.get("property_type") or "unspecified"),
                    status="available"
                )
                existing = await self.db.scalar(select(PropertyListing.id).where(
                    PropertyListing.organization_id == org_id,
                    PropertyListing.title == title, PropertyListing.deleted_at.is_(None),
                ))
                if existing:
                    skipped_count += 1
                    continue
                self.db.add(prop)
                await self.db.flush()
                imported_ids.append(str(prop.id))

        await self.db.flush()

        await AuditLogService.record(
            db=self.db,
            action=f"onboarding.csv_imported_{dto.entity_type}",
            resource_type=dto.entity_type,
            actor_id=broker.id,
            organization_id=org_id,
            resource_id=f"batch_{len(imported_ids)}",
            changes={"imported_count": len(imported_ids), "entity_type": dto.entity_type}
        )

        return CsvImportResultDTO(
            status="partial" if skipped_count else "success",
            entity_type=dto.entity_type,
            imported_count=len(imported_ids),
            skipped_count=skipped_count,
            imported_ids=imported_ids,
            message=f"Successfully imported {len(imported_ids)} {dto.entity_type}."
        )

    async def _organization(self, broker: Broker):
        from app.dependencies import get_ambient_tenant
        tenant = get_ambient_tenant()
        requested = tenant.organization_id if tenant and tenant.broker_id == broker.id else None
        return await resolve_organization_id_for_broker(
            self.db, broker.id, requested_organization_id=requested,
            allow_fallback=False,
        )

    def _safe_int(self, val: Any) -> Optional[int]:
        try:
            if val is None:
                return None
            clean = re.sub(r"[,\s₹$€£]", "", str(val))
            if not re.fullmatch(r"\d+", clean):
                return None
            return int(clean) if clean else None
        except (ValueError, TypeError):
            return None

    def _safe_float(self, val: Any) -> Optional[float]:
        try:
            if val is None:
                return None
            clean = re.sub(r"[,\s₹$€£]", "", str(val))
            if not re.fullmatch(r"\d+(?:\.\d+)?", clean):
                return None
            return float(clean) if clean else None
        except (ValueError, TypeError):
            return None
