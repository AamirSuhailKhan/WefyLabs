"""Synthetic JWT/PG proof: prediction records are not global write authority."""
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import func, select

from v6_fixtures import TenantFixture
from app.config import settings
from app.main import app
from app.models.lead import Lead
from app.models.broker import Broker
from app.models.organization import OrganizationMember
from app.models.predictive_models import (PredictionInferenceRecord, PredictionModelEntity,
    PredictionModelVersionEntity, PredictionOutcomeRecord)
from app.modules.predictive.model_registry.model_registry_service import ModelRegistryService
from app.modules.predictive.outcomes.outcome_tracker import OutcomeTrackerService


class PredictiveGovernanceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown)
        await self.f.setup()
        self.leads=[uuid.uuid4(),uuid.uuid4()]
        self.predictions=[str(uuid.uuid4()),str(uuid.uuid4())]
        now=datetime.now(UTC)
        for lead_id,pred_id,org,actor in zip(self.leads,self.predictions,
                [self.f.org_a,self.f.org_b],[self.f.a,self.f.b]):
            self.f.db.add(Lead(id=lead_id,organization_id=org,broker_id=actor,
                name='Synthetic governance fixture',phone='+12025550181' if org==self.f.org_a else '+12025550182'))
            self.f.db.add(PredictionInferenceRecord(id=pred_id,organization_id=str(org),entity_id=str(lead_id),
                entity_type='LEAD',prediction_type='CONVERSION',raw_score=.42,calibrated_probability=.42,
                confidence_score=.5,confidence_level='LOW',model_version_tag='synthetic-unverified',
                feature_schema_version='synthetic',features_snapshot={},positive_drivers=[],negative_drivers=[],
                explanation_text='SYNTHETIC_UNVALIDATED_PREDICTION',generated_at=now,valid_until=now+timedelta(hours=1)))
        self.model_id,self.version_id=str(uuid.uuid4()),str(uuid.uuid4())
        model=PredictionModelEntity(id=self.model_id,model_key='synthetic-'+uuid.uuid4().hex,
            display_name='GLOBAL_PLATFORM_REGISTRY_SENTINEL',domain_type='CLASSIFICATION',versions=[])
        version=PredictionModelVersionEntity(id=self.version_id,version_tag='synthetic',algorithm_type='UNVALIDATED',
            lifecycle_state='EVALUATED',traffic_allocation_pct=0,roc_auc_score=.9,pr_auc_score=.8,brier_score=.1,
            calibration_method='NONE',model_weights_json={})
        model.versions.append(version)
        self.f.db.add(model);await self.f.db.commit()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}
        self.paths={}
        for path,item in app.openapi()['paths'].items():
            if not path.startswith('/api/v1/predictions/'):continue
            for method,operation in item.items():
                if isinstance(operation,dict):
                    for name in ['list_models','approve_model_version','deploy_model_version','record_outcome']:
                        if operation.get('operationId','').startswith(name+'_'):self.paths[name]=(method,path)
        self.assertEqual(len(self.paths),4)

    async def request(self,name,body=None,prediction=None):
        method,path=self.paths[name]
        path=path.replace('{version_id}',self.version_id).replace('{prediction_id}',prediction or self.predictions[0])
        return await self.f.client.request(method,path,headers=self.headers,**({'json':body} if body is not None else {}))

    async def test_tenant_owner_cannot_read_global_model_registry(self):
        response=await self.request('list_models')
        with self.subTest('status'):self.assertEqual(response.status_code,403,response.text)
        with self.subTest('content'):self.assertNotIn('GLOBAL_PLATFORM_REGISTRY_SENTINEL',response.text)

    async def test_tenant_owner_cannot_forge_model_approval(self):
        response=await self.request('approve_model_version',{'approved_by':'FORGED_PLATFORM_APPROVER','approval_notes':'synthetic'})
        with self.subTest('status'):self.assertEqual(response.status_code,403,response.text)
        await self.f.db.refresh(await self.f.db.get(PredictionModelVersionEntity,self.version_id))
        version=await self.f.db.get(PredictionModelVersionEntity,self.version_id)
        with self.subTest('state'):self.assertEqual(version.lifecycle_state,'EVALUATED')
        with self.subTest('approver'):self.assertIsNone(version.approved_by)

    async def test_tenant_owner_cannot_deploy_global_model(self):
        version=await self.f.db.get(PredictionModelVersionEntity,self.version_id);version.lifecycle_state='APPROVED'
        await self.f.db.commit()
        response=await self.request('deploy_model_version',{'deployment_mode':'PRODUCTION','traffic_pct':100})
        with self.subTest('status'):self.assertEqual(response.status_code,403,response.text)
        await self.f.db.refresh(version)
        with self.subTest('state'):self.assertEqual(version.lifecycle_state,'APPROVED')
        with self.subTest('traffic'):self.assertEqual(version.traffic_allocation_pct,0)

    async def test_foreign_prediction_cannot_receive_an_outcome(self):
        response=await self.request('record_outcome',{'actual_outcome':'ATTENDED'},self.predictions[1])
        with self.subTest('status'):self.assertEqual(response.status_code,404,response.text)
        with self.subTest('effects'):self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(
            PredictionOutcomeRecord).where(PredictionOutcomeRecord.prediction_id==self.predictions[1])),0)

    async def test_owned_unverified_outcome_stays_unavailable_without_effects(self):
        response=await self.request('record_outcome',{'actual_outcome':'ATTENDED'})
        with self.subTest('status'):self.assertEqual(response.status_code,503,response.text)
        with self.subTest('effects'):self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(
            PredictionOutcomeRecord).where(PredictionOutcomeRecord.prediction_id==self.predictions[0])),0)

    async def test_direct_outcome_requires_current_actor_and_workspace(self):
        with self.assertRaises(HTTPException) as error:
            await OutcomeTrackerService(self.f.db).record_prediction_outcome(self.predictions[1],'WON')
        self.assertEqual(error.exception.status_code,403)

    async def test_direct_model_approval_requires_platform_actor(self):
        with self.assertRaises(HTTPException) as error:
            await ModelRegistryService(self.f.db).approve_model_version(self.version_id,'FORGED_PLATFORM_APPROVER')
        self.assertEqual(error.exception.status_code,403)

    async def test_platform_allowlist_does_not_validate_model_evidence(self):
        broker_email='a-'+str(self.f.a)+'@example.invalid'
        # Test-only synthetic allowlist; real JWT, membership and DB actor checks stay active.
        with patch.object(settings,'SUPER_ADMIN_EMAILS',[broker_email]):
            for name,body in [('list_models',None),('approve_model_version',{'approved_by':'FORGED'}),
                    ('deploy_model_version',{'deployment_mode':'CANARY','traffic_pct':15})]:
                response=await self.request(name,body)
                with self.subTest(operation=name):self.assertEqual(response.status_code,503,response.text)
        version=await self.f.db.get(PredictionModelVersionEntity,self.version_id);await self.f.db.refresh(version)
        self.assertEqual(version.lifecycle_state,'EVALUATED')
        self.assertIsNone(version.approved_by)

    async def test_explicit_direct_service_context_cannot_write_foreign_outcome(self):
        with self.assertRaises(HTTPException) as error:
            await OutcomeTrackerService(self.f.db).record_prediction_outcome(
                self.predictions[1],'WON',organization_id=self.f.org_a,actor_id=self.f.a)
        self.assertEqual(error.exception.status_code,404)

    async def test_unassigned_agent_cannot_record_owned_workspace_outcome(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        lead=await self.f.db.get(Lead,self.leads[0]);lead.broker_id=self.f.b
        await self.f.db.commit()
        response=await self.request('record_outcome',{'actual_outcome':'WON'})
        self.assertEqual(response.status_code,403,response.text)

    async def test_suspended_platform_actor_cannot_use_direct_registry_service(self):
        broker=await self.f.db.get(Broker,self.f.a);broker.onboarding_status='SUSPENDED'
        await self.f.db.commit()
        with patch.object(settings,'SUPER_ADMIN_EMAILS',[broker.email]):
            with self.assertRaises(HTTPException) as error:
                await ModelRegistryService(self.f.db).list_models(actor_id=self.f.a)
        self.assertEqual(error.exception.status_code,403)

    async def test_platform_registration_cannot_invent_metrics_or_create_rows(self):
        before=await self.f.db.scalar(select(func.count()).select_from(PredictionModelEntity))
        broker=await self.f.db.get(Broker,self.f.a)
        with patch.object(settings,'SUPER_ADMIN_EMAILS',[broker.email]):
            with self.assertRaises(HTTPException) as error:
                await ModelRegistryService(self.f.db).register_model_version(
                    'synthetic-new-'+uuid.uuid4().hex,'new','UNVALIDATED',{},actor_id=self.f.a)
        self.assertEqual(error.exception.status_code,503)
        self.assertEqual(await self.f.db.scalar(select(func.count()).select_from(PredictionModelEntity)),before)
