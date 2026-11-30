"""Unvalidated prediction estimates must not be exposed as measured outcomes."""
import unittest
import uuid
from datetime import UTC,datetime,timedelta

from fastapi import HTTPException
from sqlalchemy import func,select

from v6_fixtures import TenantFixture
from app.main import app
from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.models.predictive_models import (PredictionInferenceRecord,SalesCyclePredictionSnapshot,
    ForecastSnapshotRecord,DemandPredictionSnapshot,ForecastScenarioRecord,PredictionDriftRecord)
from app.modules.predictive.conversion.conversion_service import ConversionPredictionService
from app.modules.predictive.crm_intelligence.crm_prediction_service import CRMPredictionIntelligenceService
from app.modules.predictive.close_date.close_date_service import CloseDatePredictionService


class PredictiveAvailabilityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.own,self.foreign=uuid.uuid4(),uuid.uuid4()
        for lead_id,org,actor in [(self.own,self.f.org_a,self.f.a),(self.foreign,self.f.org_b,self.f.b)]:
            self.f.db.add(Lead(id=lead_id,organization_id=org,broker_id=actor,name='Synthetic availability fixture',
                phone='+12025550183' if actor==self.f.a else '+12025550184',created_at=datetime.now(UTC)-timedelta(days=1)))
        await self.f.db.commit()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        self.paths=app.openapi()['paths']

    async def call(self,path,method='get',body=None,lead_id=None):
        path=path.replace('{lead_id}',str(lead_id or self.own)).replace('{target_id}','LEAD_RESPONSE_PROPENSITY_V1')
        return await self.f.client.request(method,path,headers=self.headers,**({'json':body} if body else {}))

    def route(self,name):
        paths=[path for path,item in self.paths.items() if any(
            isinstance(op,dict) and op.get('operationId','').startswith(name+'_') for op in item.values())]
        self.assertEqual(len(paths),1,name)
        return paths[0]

    async def assert_unavailable(self,response):
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual(response.json()['detail']['code'],'PREDICTIVE_VALIDATION_EVIDENCE_REQUIRED')
        self.assertEqual(response.headers.get('cache-control'),'no-store')

    async def record_counts(self):
        return [await self.f.db.scalar(select(func.count()).select_from(model)) for model in [
            PredictionInferenceRecord,SalesCyclePredictionSnapshot,ForecastSnapshotRecord,
            DemandPredictionSnapshot,ForecastScenarioRecord,PredictionDriftRecord]]

    async def test_five_advanced_lead_estimates_are_unavailable_without_new_records(self):
        before=await self.record_counts();seen=0
        for path,item in self.paths.items():
            if not path.startswith('/api/v1/predictions/') or '{lead_id}' not in path:continue
            seen+=1
            with self.subTest(path=path):await self.assert_unavailable(await self.call(path))
        self.assertEqual(seen,5)
        self.assertEqual(await self.record_counts(),before)

    async def test_aggregate_scenario_and_drift_estimates_are_unavailable_without_writes(self):
        before=await self.record_counts()
        for name in ['get_revenue_forecast','get_demand_forecast','simulate_what_if_scenario','get_drift_report']:
            path=self.route(name)
            with self.subTest(operation=name):
                await self.assert_unavailable(await self.call(path,'post',{'scenario_name':'Synthetic unvalidated'})
                    if name=='simulate_what_if_scenario' else await self.call(path))
        self.assertEqual(await self.record_counts(),before)

    async def test_legacy_lead_estimate_is_unavailable(self):
        await self.assert_unavailable(await self.call(self.route('get_lead_predictive_intelligence_endpoint')))

    async def test_legacy_foreign_lead_still_denied_before_availability(self):
        response=await self.call(self.route('get_lead_predictive_intelligence_endpoint'),lead_id=self.foreign)
        self.assertEqual(response.status_code,404,response.text)

    async def test_legacy_dashboard_does_not_publish_unvalidated_revenue(self):
        await self.assert_unavailable(await self.call(self.route('get_predictive_dashboard_endpoint')))

    async def test_revoked_legacy_member_cannot_access_estimates(self):
        await self.f.db.delete(await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a)))
        await self.f.db.commit()
        response=await self.call(self.route('get_lead_predictive_intelligence_endpoint'))
        self.assertEqual(response.status_code,403,response.text)

    async def test_direct_authorized_estimates_do_not_create_unvalidated_results(self):
        before=await self.record_counts()
        for method in [ConversionPredictionService(self.f.db).predict_lead_conversion,
                CRMPredictionIntelligenceService(self.f.db).get_lead_intelligence,
                CloseDatePredictionService(self.f.db).predict_close_date]:
            with self.subTest(service=method.__qualname__):
                with self.assertRaises(HTTPException) as error:
                    await method(str(self.own),str(self.f.org_a),actor_id=self.f.a)
                self.assertEqual(error.exception.status_code,503)
        self.assertEqual(await self.record_counts(),before)
