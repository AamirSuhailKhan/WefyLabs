"""
Part 11 — Revenue Intelligence DTOs
=====================================
Pydantic v2 request/response shapes for all Revenue Intelligence endpoints.

DESIGN PRINCIPLES:
- All numeric fields that could be zero-divided are Optional[float] — never
  defaulting to 100% or 0% when data is absent.
- All "estimate" fields carry a suffix `_estimate` in their name so callers
  cannot mistake them for transactional facts.
- No fabricated values: if the DB has no rows, counts are 0 and rates are None.
"""
from __future__ import annotations

from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field, ConfigDict


# ──────────────────────────────────────────────────────────────────────────────
# Shared sub-DTOs
# ──────────────────────────────────────────────────────────────────────────────

class FunnelStageDTO(BaseModel):
    """Current recorded status count, without a validated transition cohort."""
    stage: str
    count: int
    conversion_rate_pct: None = Field(None, deprecated=True)


class FunnelSummaryDTO(BaseModel):
    """Scoped current record observations; financial and conversion evidence unavailable."""
    organization_id: str
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    total_leads: int
    stages: List[FunnelStageDTO]
    active_opportunities: int
    evidence_status: Literal["RECORDED_UNVERIFIED"] = "RECORDED_UNVERIFIED"
    financial_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    conversion_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    overall_conversion_rate_pct: None = Field(None, deprecated=True)
    estimated_pipeline_value_estimate: None = Field(None, deprecated=True)
    confirmed_revenue: None = Field(None, deprecated=True)


# ──────────────────────────────────────────────────────────────────────────────
# Leakage
# ──────────────────────────────────────────────────────────────────────────────

class LeakageByStageDTO(BaseModel):
    stage: str
    recorded_candidate_contacts: int
    recorded_lost_status_count: int
    recorded_old_update_count: int
    lost_count: None = Field(None, deprecated=True)
    total_estimated_value_lost_estimate: None = Field(None, deprecated=True)
    avg_days_in_stage: None = Field(None, deprecated=True)
    top_reason: None = Field(None, deprecated=True)


class LeakageReportDTO(BaseModel):
    organization_id: str
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    staleness_threshold_days: int = 14
    recorded_candidate_contacts: int
    total_leakage_events: None = Field(None, deprecated=True)
    total_estimated_value_at_risk_estimate: None = Field(None, deprecated=True)
    evidence_status: Literal["RECORDED_UNVERIFIED"] = "RECORDED_UNVERIFIED"
    financial_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    loss_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    by_stage: List[LeakageByStageDTO]


class OutcomeDistributionItemDTO(BaseModel):
    outcome: str
    count: int
    pct: None = Field(None, deprecated=True)
    recorded_label_share_pct: Optional[float] = Field(None, description="Share of scoped feedback row labels, not verified outcomes.")


class OutcomeSummaryDTO(BaseModel):
    organization_id: str
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    total_feedback_records: int
    recorded_commission_stage_deals: int
    win_rate_pct: None = Field(None, deprecated=True)
    positive_feedback_count: None = Field(None, deprecated=True)
    negative_feedback_count: None = Field(None, deprecated=True)
    completed_deals: None = Field(None, deprecated=True)
    avg_opportunity_score_at_win: None = Field(None, deprecated=True)
    outcome_distribution: List[OutcomeDistributionItemDTO]
    evidence_status: Literal["RECORDED_UNVERIFIED"] = "RECORDED_UNVERIFIED"
    outcome_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"


class SourceAttributionItemDTO(BaseModel):
    source: str
    lead_count: int
    recorded_converted_status_count: int
    converted_count: None = Field(None, deprecated=True)
    conversion_rate_pct: None = Field(None, deprecated=True)
    estimated_revenue_estimate: None = Field(None, deprecated=True)


class AttributionReportDTO(BaseModel):
    organization_id: str
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    total_sources: int
    by_source: List[SourceAttributionItemDTO]
    top_source_by_leads: Optional[str] = None
    top_source_by_conversion: None = Field(None, deprecated=True)
    evidence_status: Literal["RECORDED_UNVERIFIED"] = "RECORDED_UNVERIFIED"
    financial_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    conversion_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"


class RecordedOpportunityTypeDTO(BaseModel):
    opportunity_type: str
    total_count: int
    recorded_status_counts: Dict[str, int]


class LearningLoopSummaryDTO(BaseModel):
    organization_id: str
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    computation_method: Literal["RECORDED_LABEL_COUNTS"] = "RECORDED_LABEL_COUNTS"
    recorded_opportunities: int
    recorded_opportunity_types: List[RecordedOpportunityTypeDTO]
    top_opportunity_types: None = Field(None, deprecated=True)
    top_source_by_conversion: None = Field(None, deprecated=True)
    total_opportunities_evaluated: None = Field(None, deprecated=True)
    total_positive_signals: None = Field(None, deprecated=True)
    evidence_status: Literal["RECORDED_UNVERIFIED"] = "RECORDED_UNVERIFIED"
    learning_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"


class SnapshotCaptureRequestDTO(BaseModel):
    period_type: str = Field("DAILY", description="DAILY | WEEKLY | MONTHLY")


class FunnelSnapshotDTO(BaseModel):
    id: str
    organization_id: str
    period_type: str
    snapshot_date: str
    total_leads: int
    leads_new: int
    leads_contacted: int
    leads_qualified: int
    leads_site_visit: int
    leads_negotiation: int
    leads_converted: int
    leads_lost: int
    active_opportunities: int
    estimated_pipeline_value_estimate: Optional[float]
    confirmed_revenue: Optional[float]
    metrics: Dict[str, Any]
    created_at: str
    updated_at: str

    model_config = ConfigDict(from_attributes=True)


class SnapshotListDTO(BaseModel):
    organization_id: str
    total: int
    snapshots: List[FunnelSnapshotDTO]


# ──────────────────────────────────────────────────────────────────────────────
# Overview & Forecast Foundation
# ──────────────────────────────────────────────────────────────────────────────

class RevenueOverviewDTO(BaseModel):
    organization_id: str
    currency: None = Field(None, deprecated=True)
    realized_revenue: None = Field(None, deprecated=True)
    current_pipeline_estimate: None = Field(None, deprecated=True)
    revenue_at_risk_estimate: None = Field(None, deprecated=True)
    active_opportunities: int
    total_leads: int
    attributed_revenue: None = Field(None, deprecated=True)
    unattributed_revenue: None = Field(None, deprecated=True)
    attribution_coverage_pct: None = Field(None, deprecated=True)
    recorded_source_field_coverage_pct: Optional[float] = None
    evidence_status: Literal["RECORDED_UNVERIFIED"] = "RECORDED_UNVERIFIED"
    financial_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    forecast_status: Literal["FORECAST_NOT_AVAILABLE"] = "FORECAST_NOT_AVAILABLE"
    forecast_disclaimer: str = "Revenue valuation, attribution and forecasts are unavailable until currency, provenance and outcome evidence are validated."


class ExtendedLeakageItemDTO(BaseModel):
    leakage_type: str = Field(..., description="One of 15 canonical leakage categories.")
    severity: str = Field(..., description="CRITICAL | HIGH | MEDIUM | LOW")
    entity_type: str = Field(..., description="lead | opportunity | appointment | site_visit | match")
    entity_id: str
    organization_id: str
    detected_at: str
    age_days: Optional[int] = None
    evidence: Dict[str, Any]
    estimated_impact_estimate: Optional[float] = None
    recommended_next_action: str
    source_channel: Optional[str] = None
    status: str = "ACTIVE"


# ──────────────────────────────────────────────────────────────────────────────
# Data Quality Panel
# ──────────────────────────────────────────────────────────────────────────────

class DataQualityItemDTO(BaseModel):
    metric: str
    missing_count: int
    total_count: int
    coverage_pct: Optional[float]
    severity: None = Field(None, deprecated=True)
    description: str


class DataQualityReportDTO(BaseModel):
    organization_id: str
    data_health_score_pct: None = Field(None, deprecated=True)
    evidence_status: Literal["RECORDED_UNVERIFIED"] = "RECORDED_UNVERIFIED"
    quality_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    total_records_audited: int
    issues: List[DataQualityItemDTO]
    audited_at: str


# ──────────────────────────────────────────────────────────────────────────────
# Journeys (Lead & Property)
# ──────────────────────────────────────────────────────────────────────────────

class JourneyEventDTO(BaseModel):
    event_id: str
    occurred_at: str
    stage: str
    title: str
    description: Optional[str] = None
    actor_type: str = "SYSTEM"  # SYSTEM | USER | AI_AGENT | AUTOMATION
    channel: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class LeadRevenueJourneyDTO(BaseModel):
    lead_id: str
    organization_id: str
    lead_name: Optional[str] = None
    source: Optional[str] = None
    pipeline_stage: str
    score: Optional[str] = None
    budget_max: Optional[float] = Field(None, description="Unavailable pending exact currency/evidence projection", deprecated=True)
    financial_evidence_status: str = "UNAVAILABLE"
    total_events: int
    journey: List[JourneyEventDTO]


class PropertyRevenueJourneyDTO(BaseModel):
    property_id: str
    organization_id: str
    property_title: Optional[str] = None
    evidence_status: Literal["RECORDED_UNVERIFIED"] = "RECORDED_UNVERIFIED"
    financial_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    recorded_meetings: int = Field(description="Scoped meeting records with an explicit viewing link; not booking/attendance certification.")
    recorded_site_visit_meetings: int = Field(description="Scoped meeting records tagged SITE_VISIT; not independent physical attendance.")
    recorded_commission_stage_deals: int = Field(description="Eligible transaction records marked commission_received; not reconciled payment evidence.")
    price: None = Field(None, deprecated=True, description="Unavailable pending exact price/currency evidence.")
    total_matches: None = Field(None, deprecated=True, description="Meetings do not establish validated property matches.")
    qualified_leads_count: None = Field(None, deprecated=True, description="Meetings do not establish qualification.")
    appointments_count: None = Field(None, deprecated=True, description="Use recorded_meetings; booking evidence unavailable.")
    site_visits_count: None = Field(None, deprecated=True, description="Use recorded_site_visit_meetings; attendance evidence unavailable.")
    deals_closed: None = Field(None, deprecated=True, description="Recorded stages do not establish verified closure.")
    confirmed_revenue: None = Field(None, deprecated=True, description="No reconciled financial evidence contract.")
    conversion_rate_pct: None = Field(None, deprecated=True, description="No validated cohort/denominator contract.")

# ──────────────────────────────────────────────────────────────────────────────
# Team / Agent Operational Intelligence
# ──────────────────────────────────────────────────────────────────────────────

class AgentOperationalMetricsDTO(BaseModel):
    broker_id: str
    name: str
    email: Optional[str] = None
    assigned_leads: int
    recorded_stage_counts: Dict[str, int]
    recorded_meetings: int
    recorded_site_visit_meetings: int
    recorded_opportunities: int
    recorded_commission_stage_deals: int
    contacted_leads: None = Field(None, deprecated=True)
    qualified_leads: None = Field(None, deprecated=True)
    scheduled_appointments: None = Field(None, deprecated=True)
    completed_site_visits: None = Field(None, deprecated=True)
    active_opportunities: None = Field(None, deprecated=True)
    closed_deals: None = Field(None, deprecated=True)


class TeamIntelligenceDTO(BaseModel):
    organization_id: str
    total_agents: int
    agents: List[AgentOperationalMetricsDTO]
    evidence_status: Literal["RECORDED_UNVERIFIED"] = "RECORDED_UNVERIFIED"
    physical_outcome_evidence_status: Literal["UNAVAILABLE"] = "UNAVAILABLE"


class UnavailableEvidenceDTO(BaseModel):
    detail: str


class PropensityScoreDTO(BaseModel):
    lead_id: str
    organization_id: str
    score: float = Field(..., description="Deterministic heuristic propensity score 0.0 - 100.0")
    method: str = "DETERMINISTIC_HEURISTIC"
    version: str = "heuristic_v1"
    features_used: Dict[str, Any]
    calculation_breakdown: List[str]
    generated_at: str
    data_window_days: int = 30


# ── Canonical Domain Consolidation: Re-export Build 09 DTOs ───────────────────
from app.modules.revenue_intelligence.dto_b09 import *  # noqa: F401, F403
