"""Recorded agent statistics; absent observations do not establish cost or SLA results."""
from sqlalchemy import func,select

from app.models.agent_models import AgentSession,QualificationProfile,Escalation,LLMUsage


class AgentMonitoringTracker:
    async def get_summary_stats(self,db,organization_id):
        total=await db.scalar(select(func.count(AgentSession.id)).where(AgentSession.organization_id==organization_id)) or 0
        qualified=await db.scalar(select(func.count(QualificationProfile.id)).where(
            QualificationProfile.organization_id==organization_id,QualificationProfile.is_qualified.is_(True))) or 0
        escalated=await db.scalar(select(func.count(Escalation.id)).where(Escalation.organization_id==organization_id)) or 0
        scope=LLMUsage.organization_id==organization_id
        rows,tokens=(await db.execute(select(func.count(LLMUsage.id),func.sum(LLMUsage.total_tokens)).where(scope))).one()
        unknown_usage=await db.scalar(select(func.count(LLMUsage.id)).where(scope,
            (LLMUsage.usage_status!='PROVIDER_REPORTED') | LLMUsage.total_tokens.is_(None))) or 0
        latency_count,latency=(await db.execute(select(func.count(LLMUsage.id),func.avg(LLMUsage.latency_ms)).where(
            scope,LLMUsage.latency_ms>0,LLMUsage.usage_status!='LEGACY_UNVERIFIED'))).one()
        declared_count,declared=(await db.execute(select(func.count(LLMUsage.id),func.sum(LLMUsage.cost_usd)).where(
            scope,LLMUsage.cost_status.in_(['ESTIMATED','DECLARED_UNVERIFIED']),LLMUsage.cost_usd.is_not(None)))).one()
        return {'total_sessions':total,'qualified_count':qualified,
            'qualification_rate_pct':round(qualified/total*100,2) if total else None,
            'escalation_count':escalated,'escalation_rate_pct':round(escalated/total*100,2) if total else None,
            'total_tokens_used':int(tokens or 0) if rows and not unknown_usage else None,
            'recorded_usage_rows':rows,'unknown_usage_rows':unknown_usage,
            'total_cost_usd':None,'cost_evidence_status':'ACCOUNT_CHARGES_UNRECONCILED',
            'recorded_declared_cost_usd':float(declared) if declared_count else None,
            'avg_latency_ms':round(float(latency),1) if latency_count else None,
            'latency_sample_count':latency_count,
            'performance_target_met':float(latency)<3000 if latency_count else None,
            'statistics_basis':'Recorded rows and positive latency samples; not provider/account reconciliation or a platform SLA'}
