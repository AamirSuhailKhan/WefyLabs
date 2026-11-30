"""Actual cached prediction reads must recheck the current lead access boundary."""
import unittest
import uuid
from datetime import UTC,datetime,timedelta

from fastapi import HTTPException

from v6_fixtures import TenantFixture
from app.main import app
from app.models.broker import Broker
from app.models.lead import Lead
from app.models.organization import OrganizationMember
from app.models.predictive_models import PredictionInferenceRecord
from app.modules.predictive.conversion.conversion_service import ConversionPredictionService
from app.modules.predictive.crm_intelligence.crm_prediction_service import CRMPredictionIntelligenceService
from app.modules.predictive.features.predictive_feature_store import PredictiveFeatureStore
from app.models.conversation import Conversation


class PredictiveBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.colleague=uuid.uuid4()
        self.f.db.add(Broker(id=self.colleague,name='Synthetic colleague',email=self.colleague.hex+'@example.invalid'))
        await self.f.db.flush()
        self.f.db.add(OrganizationMember(organization_id=self.f.org_a,broker_id=self.colleague,role='agent'))
        self.own,self.foreign,self.unassigned=uuid.uuid4(),uuid.uuid4(),uuid.uuid4()
        now=datetime.now(UTC)
        for index,(lead_id,org_id,actor,marker) in enumerate([
            (self.own,self.f.org_a,self.f.a,'OWN_SYNTHETIC_PREDICTION'),
            (self.foreign,self.f.org_b,self.f.b,'FOREIGN_PRIVATE_PREDICTION_SENTINEL'),
            (self.unassigned,self.f.org_a,self.colleague,'UNASSIGNED_PRIVATE_PREDICTION_SENTINEL'),
        ]):
            self.f.db.add(Lead(id=lead_id,organization_id=org_id,broker_id=actor,
                name='Synthetic prediction fixture',phone='+1202555017'+str(index),created_at=now-timedelta(days=1)))
            self.f.db.add(PredictionInferenceRecord(id=str(uuid.uuid4()),organization_id=str(org_id),entity_id=str(lead_id),
                entity_type='LEAD',prediction_type='CONVERSION',raw_score=.42,calibrated_probability=.42,
                confidence_score=.5,confidence_level='LOW',model_version_tag='synthetic-unverified',
                feature_schema_version='synthetic',features_snapshot={},positive_drivers=[],negative_drivers=[],
                explanation_text=marker,generated_at=now,valid_until=now+timedelta(hours=1)))
        await self.f.db.commit()
        paths=[path for path,item in app.openapi()['paths'].items()
            if item.get('get',{}).get('operationId','').startswith('get_lead_conversion_prediction_')]
        self.assertEqual(len(paths),1,'One actually mounted conversion route required')
        self.route=paths[0];self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}

    async def read(self,lead_id):
        return await self.f.client.get(self.route.replace('{lead_id}',str(lead_id)),headers=self.headers)

    async def test_owned_cached_record_is_withheld_until_validated(self):
        response=await self.read(self.own)
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual(response.json()['detail']['code'],'PREDICTIVE_VALIDATION_EVIDENCE_REQUIRED')
        self.assertNotIn('OWN_SYNTHETIC_PREDICTION',response.text)

    async def test_foreign_cached_record_is_not_returned_to_another_workspace(self):
        response=await self.read(self.foreign)
        with self.subTest('status'):self.assertIn(response.status_code,[403,404],response.text)
        with self.subTest('content'):self.assertNotIn('FOREIGN_PRIVATE_PREDICTION_SENTINEL',response.text)

    async def test_deleted_lead_cannot_be_read_through_its_cached_prediction(self):
        lead=await self.f.db.get(Lead,self.own);lead.deleted_at=datetime.now(UTC)
        await self.f.db.commit()
        response=await self.read(self.own)
        self.assertEqual(response.status_code,404,response.text)

    async def test_agent_cannot_read_a_colleagues_cached_prediction(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        await self.f.db.commit()
        response=await self.read(self.unassigned)
        with self.subTest('status'):self.assertIn(response.status_code,[403,404],response.text)
        with self.subTest('content'):self.assertNotIn('UNASSIGNED_PRIVATE_PREDICTION_SENTINEL',response.text)

    async def test_revoked_member_cannot_read_cached_predictions(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a))
        await self.f.db.delete(member);await self.f.db.commit()
        self.assertIn((await self.read(self.own)).status_code,[403,404])

    async def test_direct_conversion_service_does_not_return_a_foreign_cache(self):
        with self.assertRaises(HTTPException) as error:
            await ConversionPredictionService(self.f.db).predict_lead_conversion(
                str(self.foreign),str(self.f.org_a),actor_id=self.f.a)
        self.assertIn(error.exception.status_code,[403,404])

    async def test_direct_cache_read_requires_an_explicit_actor(self):
        with self.assertRaises(HTTPException) as error:
            await ConversionPredictionService(self.f.db).predict_lead_conversion(str(self.own),str(self.f.org_a))
        self.assertEqual(error.exception.status_code,403)

    async def test_authorized_direct_estimate_remains_unavailable(self):
        with self.assertRaises(HTTPException) as error:
            await ConversionPredictionService(self.f.db).predict_lead_conversion(
                str(self.own),str(self.f.org_a),actor_id=self.f.a)
        self.assertEqual(error.exception.status_code,503)

    async def test_assigned_agent_reaches_unavailable_estimate_gate(self):
        member=await self.f.db.get(OrganizationMember,(self.f.org_a,self.f.a));member.role='agent'
        await self.f.db.commit()
        response=await self.read(self.own)
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')

    async def test_foreign_workspace_header_does_not_grant_access(self):
        self.headers['X-WefyLabs-Organization-Id']=str(self.f.org_b)
        response=await self.read(self.foreign)
        self.assertEqual(response.status_code,403,response.text)
        self.assertNotIn('FOREIGN_PRIVATE_PREDICTION_SENTINEL',response.text)

    async def test_all_five_lead_routes_deny_foreign_contacts(self):
        operations={'get_lead_conversion_prediction','get_sales_cycle_prediction',
            'get_lead_intelligence_surface','get_lead_propensity','get_lead_next_best_actions'}
        seen=set()
        for path,item in app.openapi()['paths'].items():
            if not path.startswith(self.route.split('/leads/')[0]+'/'):continue
            operation=item.get('get',{}).get('operationId','')
            matches=[name for name in operations if operation.startswith(name+'_')]
            if not matches:continue
            seen.add(matches[0])
            url=path.replace('{lead_id}',str(self.foreign)).replace('{target_id}','LEAD_RESPONSE_PROPENSITY_V1')
            response=await self.f.client.get(url,headers=self.headers)
            with self.subTest(operation=matches[0]):
                self.assertEqual(response.status_code,404,response.text)
                self.assertNotIn('FOREIGN_PRIVATE_PREDICTION_SENTINEL',response.text)
                self.assertEqual(response.headers.get('cache-control'),'no-store')
        self.assertEqual(seen,operations)

    async def test_all_five_owned_routes_report_unavailable_estimates(self):
        count=0
        for path,item in app.openapi()['paths'].items():
            if not path.startswith(self.route.split('/leads/')[0]+'/') or '{lead_id}' not in path:continue
            operation=item.get('get',{}).get('operationId','')
            if not operation:continue
            count+=1
            url=path.replace('{lead_id}',str(self.own)).replace('{target_id}','LEAD_RESPONSE_PROPENSITY_V1')
            response=await self.f.client.get(url,headers=self.headers)
            with self.subTest(operation=operation):
                self.assertEqual(response.status_code,503,response.text)
                self.assertEqual(response.headers.get('cache-control'),'no-store')
        self.assertEqual(count,5)

    async def test_explicit_selection_among_real_memberships_uses_selected_workspace(self):
        self.f.db.add(OrganizationMember(organization_id=self.f.org_b,broker_id=self.f.a,role='manager'))
        await self.f.db.commit()
        self.headers['X-WefyLabs-Organization-Id']=str(self.f.org_b)
        response=await self.read(self.foreign)
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual(response.json()['detail']['code'],'PREDICTIVE_VALIDATION_EVIDENCE_REQUIRED')

    async def test_actorless_scheduled_refresh_is_unavailable(self):
        from app.modules.predictive.workers.predictive_tasks import refresh_active_lead_predictions
        result=refresh_active_lead_predictions.run()
        self.assertEqual(result,{'status':'UNAVAILABLE','refreshed_count':0,
            'reason':'PREDICTIVE_REFRESH_ACTOR_CONTEXT_REQUIRED'})

    async def test_workflow_context_never_turns_unvalidated_prediction_into_success(self):
        from app.modules.workflow.actions.action_registry import ActionRegistry
        registry=ActionRegistry(self.f.db)
        with self.assertRaises(HTTPException) as error:
            await registry._handle_predictive_predict_conversion(
                {'lead_id':str(self.own)},{'broker_id':str(self.f.a)},str(self.f.org_a))
        self.assertEqual(error.exception.status_code,503)
        with self.assertRaises(HTTPException) as error:
            await registry._handle_predictive_predict_conversion({'lead_id':str(self.own)},{},str(self.f.org_a))
        self.assertEqual(error.exception.status_code,403)

    async def test_current_suspension_blocks_direct_cached_read(self):
        broker=await self.f.db.get(Broker,self.f.a);broker.onboarding_status='SUSPENDED'
        await self.f.db.commit()
        with self.assertRaises(HTTPException) as error:
            await ConversionPredictionService(self.f.db).predict_lead_conversion(
                str(self.own),str(self.f.org_a),actor_id=self.f.a)
        self.assertEqual(error.exception.status_code,403)

    async def test_deleted_workspace_blocks_cached_read(self):
        from app.models.organization import Organization
        organization=await self.f.db.get(Organization,self.f.org_a);organization.deleted_at=datetime.now(UTC)
        await self.f.db.commit()
        response=await self.read(self.own)
        self.assertEqual(response.status_code,403,response.text)

    async def test_crm_service_does_not_degrade_an_authorization_denial(self):
        with self.assertRaises(HTTPException) as error:
            await CRMPredictionIntelligenceService(self.f.db).get_lead_intelligence(
                str(self.foreign),str(self.f.org_a),force_refresh=True,actor_id=self.f.a)
        self.assertEqual(error.exception.status_code,404)

    async def test_feature_store_excludes_foreign_workspace_child_rows(self):
        now=datetime.now(UTC)-timedelta(minutes=1)
        for org_id,direction in [(self.f.org_a,'inbound'),(self.f.org_b,'outbound')]:
            self.f.db.add(Conversation(id=uuid.uuid4(),lead_id=self.own,organization_id=org_id,
                direction=direction,sender_type='lead',message='Synthetic scope fixture',created_at=now))
        await self.f.db.commit()
        features=await PredictiveFeatureStore(self.f.db).get_lead_features(
            str(self.own),organization_id=self.f.org_a,actor_id=self.f.a)
        self.assertEqual(features['inbound_message_count'],1)
        self.assertEqual(features['outbound_message_count'],0)

    async def test_wrong_workspace_cache_tag_cannot_override_owned_prediction(self):
        self.f.db.add(PredictionInferenceRecord(id=str(uuid.uuid4()),organization_id=str(self.f.org_b),
            entity_id=str(self.own),entity_type='LEAD',prediction_type='CONVERSION',raw_score=.9,
            calibrated_probability=.9,confidence_score=.9,confidence_level='HIGH',
            model_version_tag='synthetic-unverified',feature_schema_version='synthetic',features_snapshot={},
            positive_drivers=[],negative_drivers=[],explanation_text='WRONG_WORKSPACE_CACHE_SENTINEL',
            generated_at=datetime.now(UTC),valid_until=datetime.now(UTC)+timedelta(hours=1)))
        await self.f.db.commit()
        response=await self.read(self.own)
        self.assertEqual(response.status_code,503,response.text)
        self.assertNotIn('WRONG_WORKSPACE_CACHE_SENTINEL',response.text)
        self.assertNotIn('OWN_SYNTHETIC_PREDICTION',response.text)
