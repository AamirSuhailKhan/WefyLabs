"""Record counts and synthetic proxy labels cannot validate a predictive model."""
import unittest
from datetime import UTC,datetime

from fastapi import HTTPException

from v6_fixtures import TenantFixture
from app.main import app
from app.modules.predictive.targets.data_sufficiency_auditor import DataSufficiencyAuditor
from app.modules.predictive.targets.target_definitions import LEAD_RESPONSE_PROPENSITY_V1


class PredictiveAuditTruthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        self.headers={'X-WefyLabs-Organization-Id':str(self.f.org_a)}

    async def request(self,name):
        paths=[p for p,item in app.openapi()['paths'].items() if any(
            isinstance(op,dict) and op.get('operationId','').startswith(name+'_') for op in item.values())]
        self.assertEqual(len(paths),1)
        return await self.f.client.get(paths[0],headers=self.headers)

    async def test_audit_cannot_publish_global_counts_or_invented_labels(self):
        response=await self.request('get_data_sufficiency_audit')
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual(response.json()['detail']['code'],'PREDICTIVE_VALIDATION_EVIDENCE_REQUIRED')

    async def test_target_catalog_cannot_imply_an_available_predictive_model(self):
        response=await self.request('get_prediction_target_catalog')
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual(response.headers.get('cache-control'),'no-store')

    async def test_direct_audit_requires_current_actor_before_any_count(self):
        with self.assertRaises(HTTPException) as error:
            await DataSufficiencyAuditor(self.f.db).audit_all_targets(str(self.f.org_a))
        self.assertEqual(error.exception.status_code,403)

    async def test_large_counts_do_not_establish_trained_or_validated_ml(self):
        result=DataSufficiencyAuditor._apply_gate(LEAD_RESPONSE_PROPENSITY_V1,10000,5000,5000,datetime.now(UTC))
        with self.subTest('model'):self.assertEqual(result.resolved_method.value,'UNAVAILABLE')
        with self.subTest('gate'):self.assertFalse(result.gate_passed)
