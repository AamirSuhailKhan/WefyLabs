"""Effective mounted route contracts, including lazy FastAPI router contexts."""
import collections
import unittest

from v6_fixtures import TenantFixture,app
try:
    from fastapi.routing import iter_route_contexts
except ImportError:
    def iter_route_contexts(routes):return iter(routes)


class RouteOwnershipTests(unittest.IsolatedAsyncioTestCase):
    def mounted(self):
        rows=collections.defaultdict(list)
        for route in iter_route_contexts(app.routes):
            for method in getattr(route,'methods',None) or []:
                rows[(method,route.path)].append(route.endpoint.__module__+'.'+route.endpoint.__qualname__)
        return rows

    async def test_each_mounted_method_path_has_one_explicit_handler(self):
        duplicates={str(key):values for key,values in self.mounted().items() if len(values)>1}
        self.assertEqual(duplicates,{})

    async def test_canonical_handlers_and_deliberate_health_alias_remain(self):
        routes=self.mounted()
        owners={('POST','/api/v1/recommendations/compare'):'app.modules.recommendation.router.compare_properties_endpoint',
            ('POST','/api/v1/recommendations/simulate'):'app.modules.recommendation.router.simulate_recommendation_endpoint',
            ('GET','/api/v1/recommendations/configuration'):'app.modules.recommendation.router.get_recommendation_config_endpoint',
            ('GET','/api/v1/integrations/providers'):'app.modules.integrations.controller.integration_controller.list_providers',
            ('GET','/api/v1/health/ready'):'app.presentation.api.health.readiness_check',
            ('GET','/api/v1/v1/health/ready'):'app.modules.system_health.controller.health_controller.health_readiness'}
        for key,owner in owners.items():
            with self.subTest(path=key):self.assertEqual(routes[key],[owner])

    async def test_effective_provider_catalog_requires_actual_auth_and_liveness_remains_public(self):
        fixture=TenantFixture();self.addAsyncCleanup(fixture.teardown);await fixture.setup()
        denied=await fixture.client.get('/api/v1/integrations/providers',headers={'Authorization':''})
        self.assertEqual(denied.status_code,401,denied.text)
        permitted=await fixture.client.get('/api/v1/integrations/providers')
        self.assertEqual(permitted.status_code,200,permitted.text)
        self.assertIn('data',permitted.json())
        liveness=await fixture.client.get('/api/v1/health/live',headers={'Authorization':''})
        self.assertEqual(liveness.status_code,200,liveness.text)
        self.assertEqual(liveness.json()['status'],'alive')
