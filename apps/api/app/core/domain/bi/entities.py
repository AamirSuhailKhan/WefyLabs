from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

@dataclass
class AnomalyAlertEntity:
    id: str
    severity: str # critical | warning | info
    metric_name: str
    anomaly_description: str
    root_cause_explanation: Optional[str]
    recommended_action: str

@dataclass
class NaturalLanguageQueryEntity:
    query: str
    chart_type: str # line | bar | funnel | heatmap
    explanation_markdown: str
    data_points: List[Dict[str, Any]] = field(default_factory=list)
    organization_id: str = ''
    statistics_scope: str = ''
    statistics_basis: str = 'CURRENT_RECORDED_CRM_STATUS'
    analysis_status: str = 'NOT_GENERATED'

@dataclass
class ExecutiveAnalyticsEntity:
    """Pure Domain Entity for C-Suite Tableau-grade BI metrics."""
    revenue_ytd: Optional[float]
    pipeline_total_value: Optional[float]
    avg_customer_acquisition_cost: Optional[float]
    marketing_campaign_roi_pct: Optional[float]
    conversion_rate_overall_pct: Optional[float]
    anomalies: List[AnomalyAlertEntity] = field(default_factory=list)
    organization_id: str = ''
    statistics_scope: str = ''
    statistics_basis: str = 'CURRENT_RECORDED_CRM_STATUS'
    lead_counts: Dict[str,int] = field(default_factory=dict)
    qualification_rate_pct: Optional[float] = None
    as_of: str = ''
