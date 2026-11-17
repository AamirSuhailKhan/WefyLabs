"""Current authorized CRM status counts; no inferred revenue or AI causation."""
import uuid
from datetime import UTC,datetime

from fastapi import HTTPException
from sqlalchemy import case,func,select

from app.models.lead import Lead
from app.models.broker import Broker
from app.models.organization import Organization,OrganizationMember
from app.infrastructure.tenancy.scope import resolve_organization_id_for_broker
from app.infrastructure.security.tenant_scope import tenant_owned
from app.core.domain.bi.entities import ExecutiveAnalyticsEntity,AnomalyAlertEntity,NaturalLanguageQueryEntity


class TableauBIService:
    @classmethod
    async def _counts(cls,db,broker,organization_id=None):
        if organization_id is None:
            organization_id=await resolve_organization_id_for_broker(db,broker.id)
        try:org=uuid.UUID(str(organization_id));actor=uuid.UUID(str(broker.id))
        except (ValueError,TypeError,AttributeError):raise HTTPException(403,'A current analytics workspace is required.') from None
        role=await db.scalar(select(OrganizationMember.role).join(Organization,
            Organization.id==OrganizationMember.organization_id).join(Broker,Broker.id==OrganizationMember.broker_id)
            .where(OrganizationMember.organization_id==org,OrganizationMember.broker_id==actor,
                Organization.deleted_at.is_(None),Broker.onboarding_status!='SUSPENDED')
            .with_for_update(read=True,of=(OrganizationMember,Organization,Broker)))
        if not role or role.upper() not in {'OWNER','ADMIN','MANAGER','AGENT'}:
            raise HTTPException(403,'Current analytics workspace membership is required.')
        scope=[tenant_owned(Lead,org,actor),Lead.deleted_at.is_(None)]
        if role.upper()=='AGENT':scope.append(Lead.broker_id==actor)
        def counted(condition):return func.sum(case((condition,1),else_=0))
        row=(await db.execute(select(func.count(Lead.id),counted(Lead.score=='hot'),counted(Lead.score=='warm'),
            counted(Lead.status=='qualified'),counted(Lead.status=='converted'),
            counted((Lead.score=='hot') & (Lead.pipeline_stage=='new'))).where(*scope))).one()
        counts=dict(zip(['total','hot','warm','qualified','converted','hot_at_new_stage'],[int(x or 0) for x in row]))
        return str(org),'ASSIGNED_CONTACTS' if role.upper()=='AGENT' else 'WORKSPACE_CONTACTS',counts

    @classmethod
    async def async_get_executive_summary(cls,db,broker,organization_id=None):
        org,scope,counts=await cls._counts(db,broker,organization_id)
        alerts=[]
        if counts['hot_at_new_stage']:
            alerts.append(AnomalyAlertEntity(id='recorded_hot_at_new_stage',severity='info',
                metric_name='Marked hot at new stage',
                anomaly_description=f"{counts['hot_at_new_stage']} current contacts are marked hot and at the new stage.",
                root_cause_explanation=None,
                recommended_action='Review contact history and current consent before deciding whether follow-up is appropriate.'))
        return ExecutiveAnalyticsEntity(revenue_ytd=None,pipeline_total_value=None,avg_customer_acquisition_cost=None,
            marketing_campaign_roi_pct=None,conversion_rate_overall_pct=None,anomalies=alerts,
            organization_id=org,statistics_scope=scope,statistics_basis='CURRENT_RECORDED_CRM_STATUS',lead_counts=counts,
            qualification_rate_pct=round(counts['qualified']/counts['total']*100,2) if counts['total'] else None,
            as_of=datetime.now(UTC).isoformat())

    @classmethod
    async def async_process_nl_analytics_query(cls,db,broker,query,organization_id=None):
        org,scope,counts=await cls._counts(db,broker,organization_id)
        return NaturalLanguageQueryEntity(query=query,chart_type='bar',
            explanation_markdown='Natural language analysis is unavailable. These are current recorded CRM status counts; they do not explain causes, forecast revenue or verify business outcomes.',
            organization_id=org,statistics_scope=scope,
            data_points=[{'category':'Hot Leads','count':counts['hot']},{'category':'Warm Leads','count':counts['warm']},
                {'category':'Total Leads','count':counts['total']}])
