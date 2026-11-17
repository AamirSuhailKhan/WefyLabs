"""Bounded, unverified brochure observations; never synthesize inventory facts."""
from __future__ import annotations

import base64
import binascii
import hashlib
import math
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, select

from app.models.inventory_models import RealEstateDeveloper, RealEstateProject
from app.modules.knowledge.extraction.fact_extraction_service import FactExtractionService

MAX_TEXT_BYTES = 65536
MAX_PDF_BYTES = 8 * 1024 * 1024


class BrochureCandidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str | None = Field(default=None, max_length=MAX_TEXT_BYTES)
    content: str | None = Field(default=None, max_length=MAX_TEXT_BYTES)
    file_base64: str | None = Field(default=None, max_length=4 * ((MAX_PDF_BYTES + 2) // 3))
    file_name: str | None = Field(default=None, min_length=1, max_length=255)
    project_name: str | None = Field(default=None, min_length=1, max_length=255)
    city: str | None = Field(default=None, min_length=1, max_length=255)
    locality: str | None = Field(default=None, min_length=1, max_length=255)
    developer_id: uuid.UUID | None = None

    @field_validator("file_name")
    @classmethod
    def safe_label(cls, value):
        if value is not None and any(character in value for character in "/\\\x00\r\n"):
            raise ValueError("A filename label without a path is required.")
        return value

    @field_validator("project_name", "city", "locality")
    @classmethod
    def supplied_label(cls, value):
        if value is not None:
            value = value.strip()
            if not value:
                raise ValueError("A supplied label must contain text.")
        return value

    @model_validator(mode="after")
    def one_source(self):
        if sum(value is not None for value in (self.text, self.content, self.file_base64)) != 1:
            raise ValueError("Supply exactly one brochure text source or file.")
        return self


async def brochure_candidates(db, org, request: BrochureCandidateRequest):
    if request.file_base64 is not None:
        try:
            content = base64.b64decode(request.file_base64, validate=True)
        except (ValueError, binascii.Error):
            raise HTTPException(400, "Invalid brochure base64 content.") from None
        if len(content) > MAX_PDF_BYTES:
            raise HTTPException(413, "Brochure file exceeds the local byte limit.")
        if not content.startswith(b"%PDF-"):
            raise HTTPException(400, "A PDF file is required.")
        # The shared PDF parser is synchronous and has no isolated CPU/memory
        # deadline. Do not pretend that a byte limit makes it a bounded job.
        raise HTTPException(501, "PDF candidate extraction is unavailable until isolated parser limits are configured. Supply bounded extracted text for review.")

    raw_text = request.text if request.text is not None else request.content
    if not raw_text or not raw_text.strip():
        raise HTTPException(400, "No extractable brochure text was supplied.")
    try:
        source_bytes = raw_text.encode("utf-8")
    except UnicodeError:
        raise HTTPException(400, "Brochure text must be valid UTF-8.") from None
    if len(source_bytes) > MAX_TEXT_BYTES:
        raise HTTPException(413, "Brochure text exceeds the 64 KiB review limit.")

    facts, injection = FactExtractionService().extract_from_text(text=raw_text,
        document_id=str(uuid.uuid4()), organization_id=str(org), knowledge_type="brochure")
    if len(facts) > 256:
        raise HTTPException(413, "Too many candidate observations. Split the source for review.")
    result = dict(status="candidate_extracted", requires_human_confirmation=True,
        is_verified=False, is_duplicate=None, duplicate_check_status="NOT_RUN", existing_project_id=None,
        prompt_injection_detected=injection, candidate_project=None, candidate_units=[], source_facts=[],
        evidence_status="UNVERIFIED_SOURCE_OBSERVATIONS", warnings=[],
        provenance=dict(source_file=request.file_name, source_kind="SUPPLIED_TEXT",
            source_sha256=hashlib.sha256(source_bytes).hexdigest(),
            extracted_at=datetime.now(UTC).isoformat(), extraction_method="LOCAL_REGEX",
            source_offset_unit="UNICODE_CODE_POINTS", model_attempted=False))
    if injection:
        result.update(status="REVIEW_REQUIRED", warnings=["Instruction-like source content was quarantined for manual review."])
        return result

    if request.developer_id is not None:
        developer = await db.scalar(select(RealEstateDeveloper.id).where(
            RealEstateDeveloper.id == request.developer_id, RealEstateDeveloper.organization_id == org,
            RealEstateDeveloper.deleted_at.is_(None)))
        if developer is None:
            raise HTTPException(404, "Developer is unavailable.")

    seen_bedrooms = set()
    for fact in facts:
        # Preserve exact matched text instead of promoting the legacy float
        # parser's estimates/rounded strings to authoritative money or area.
        if fact.fact_type not in {"PRICE", "AREA", "BEDROOMS"} or fact.source_match is None:
            continue
        if raw_text[fact.source_start:fact.source_end] != fact.source_match:
            raise HTTPException(503, "Candidate source evidence is unavailable.")
        currency = fact.currency if fact.currency and len(fact.currency) == 3 and fact.currency.isalpha() else None
        observation = dict(fact_type=fact.fact_type, raw_value=fact.source_match,
            source_start=fact.source_start, source_end=fact.source_end,
            currency=currency, source_currency_label=fact.currency, unit=fact.unit,
            value_numeric=None, confidence=None, verification_status="UNVERIFIED")
        result["source_facts"].append(observation)
        if fact.fact_type != "BEDROOMS":
            continue
        numeric = fact.value_numeric
        studio = fact.source_match.strip().lower() == "studio"
        if studio:
            bedrooms, label = 0, "Studio"
        elif (type(numeric) in {int, float} and math.isfinite(numeric)
              and 1 <= numeric <= 10 and int(numeric) == numeric):
            bedrooms = int(numeric)
            label = f"{bedrooms} BHK" if "bhk" in fact.source_match.lower() else f"{bedrooms} bedrooms"
        else:
            continue
        if bedrooms in seen_bedrooms:
            continue
        seen_bedrooms.add(bedrooms)
        result["candidate_units"].append(dict(unit_type=label, bedrooms=bedrooms,
            super_builtup_area=None, carpet_area=None, base_price=None, currency_code=None,
            availability=None, is_verified=False, confidence=None, association_status="NOT_ESTABLISHED",
            source_fact_index=len(result["source_facts"]) - 1))

    name = request.project_name or next(line.strip()[:80] for line in raw_text.splitlines() if line.strip())
    existing = await db.scalar(select(RealEstateProject.id).where(
        RealEstateProject.organization_id == org, RealEstateProject.deleted_at.is_(None),
        func.lower(RealEstateProject.project_name) == name.lower()).order_by(RealEstateProject.id).limit(1))
    result.update(is_duplicate=existing is not None, duplicate_check_status="RECORDED_NAME_MATCH_ONLY",
        existing_project_id=str(existing) if existing else None)
    result["candidate_project"] = dict(project_name=name, locality=request.locality, city=request.city,
        developer_id=str(request.developer_id) if request.developer_id else None,
        min_price=None, max_price=None, currency_code=None, min_area_sqft=None, max_area_sqft=None,
        extracted_amenities=[], confidence_score=None,
        provenance=dict(project_name_source="USER_SUPPLIED_UNVERIFIED" if request.project_name else "DOCUMENT_FIRST_LINE_UNVERIFIED",
            city_source="USER_SUPPLIED_UNVERIFIED" if request.city else "UNKNOWN",
            locality_source="USER_SUPPLIED_UNVERIFIED" if request.locality else "UNKNOWN",
            extracted_facts_count=len(result["source_facts"])))
    result["warnings"] = ["Price and area observations are not associated with a unit or verified project range.",
        "Regex observations have no calibrated confidence and require human validation."]
    return result
