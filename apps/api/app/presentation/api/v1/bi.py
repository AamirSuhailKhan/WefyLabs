"""Authorized recorded analytics; unsupported model analysis stays explicit."""
from dataclasses import asdict
from fastapi import APIRouter,Depends,Response
from pydantic import BaseModel,Field,ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import get_db,get_current_broker,get_current_tenant,TenantContext
from app.models.broker import Broker
from app.services.tableau_bi_service import TableauBIService

router=APIRouter(prefix='/bi',tags=['Recorded analytics'])


class NLQueryRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    query:str=Field(min_length=1,max_length=1000)


@router.get('/executive-summary')
async def get_executive_summary_endpoint(response:Response,current_broker:Broker=Depends(get_current_broker),
        tenant:TenantContext=Depends(get_current_tenant),db:AsyncSession=Depends(get_db)):
    summary=await TableauBIService.async_get_executive_summary(db=db,broker=current_broker,
        organization_id=tenant.organization_id)
    response.headers['Cache-Control']='no-store'
    result=asdict(summary)
    result['anomalies']=[{'id':a.id,'severity':a.severity,'metric_name':a.metric_name,
        'description':a.anomaly_description,'root_cause':a.root_cause_explanation,'action':a.recommended_action}
        for a in summary.anomalies]
    return result


@router.post('/ask-nl-query')
async def ask_natural_language_analytics_endpoint(req:NLQueryRequest,response:Response,
        current_broker:Broker=Depends(get_current_broker),tenant:TenantContext=Depends(get_current_tenant),
        db:AsyncSession=Depends(get_db)):
    result=await TableauBIService.async_process_nl_analytics_query(db=db,broker=current_broker,
        query=req.query,organization_id=tenant.organization_id)
    response.headers['Cache-Control']='no-store'
    return asdict(result)
