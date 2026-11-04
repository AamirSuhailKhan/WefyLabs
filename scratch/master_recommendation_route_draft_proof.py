"""Actual in-process ASGI proof of draft composition; no application or DB import."""
import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, FastAPI
import httpx

from master_recommendation_route_draft import compose_recommendation_routes


async def main():
    legacy = APIRouter(prefix='/v1/recommendations')
    canonical = APIRouter()

    @legacy.get('/{lead_id}')
    async def legacy_lead(lead_id: str):
        return {'handler': 'legacy-lead', 'lead_id': lead_id}

    @legacy.get('/configuration')
    async def legacy_config():
        return {'handler': 'legacy-config'}

    @legacy.get('/demand-intelligence')
    async def legacy_demand():
        return {'handler': 'legacy-demand'}

    @legacy.post('/compare')
    async def legacy_compare():
        return {'handler': 'legacy-compare'}

    @canonical.get('/api/v1/recommendations/configuration')
    async def current_config():
        return {'handler': 'current-config'}

    @canonical.post('/api/v1/recommendations/compare')
    async def current_compare():
        return {'handler': 'current-compare'}

    original = [(route.path, set(route.methods)) for route in legacy.routes]
    app = FastAPI()
    app.include_router(compose_recommendation_routes(canonical, legacy))
    assert original == [(route.path, set(route.methods)) for route in legacy.routes]
    actual = []
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://synthetic.local') as client:
        for method, path, handler in [
            ('GET', '/configuration', 'current-config'), ('POST', '/compare', 'current-compare'),
            ('GET', '/demand-intelligence', 'legacy-demand'), ('GET', '/synthetic-lead', 'legacy-lead'),
        ]:
            response = await client.request(method, '/api/v1/recommendations' + path)
            assert response.status_code == 200 and response.json()['handler'] == handler
            actual.append({'method': method, 'path': path, 'handler': handler})
    operations = [value['operationId'] for path in app.openapi()['paths'].values() for value in path.values() if isinstance(value, dict) and 'operationId' in value]
    assert len(operations) == len(set(operations)) == 4
    report = {'asgi_requests': actual, 'unique_operations': len(operations), 'original_legacy_routes_preserved': True}
    Path(__file__).with_name('master-recommendation-route-draft-proof.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))


asyncio.run(main())
