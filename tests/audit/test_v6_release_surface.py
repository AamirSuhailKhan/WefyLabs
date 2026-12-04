"""Synthetic ASGI routing proof only; no actual-product route is accepted here."""
import unittest

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.routing import APIRoute
from starlette.responses import JSONResponse

from app.infrastructure.security.release_surface import ReleaseSurfaceGate, SurfaceConfigurationError, SurfaceOperation


def operation(path,endpoint,method='GET'):
    return SurfaceOperation(method,path,endpoint.__module__+'.'+endpoint.__qualname__)


class ReleaseSurfaceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app=FastAPI();self.calls=[]
        @self.app.get('/reviewed/{record_id}')
        async def reviewed(record_id:str):
            self.calls.append('reviewed');return {'record_id':record_id}
        @self.app.post('/outside')
        async def outside():
            self.calls.append('outside');return {'private':'SYNTHETIC_OUTSIDE_CONTENT'}
        self.reviewed=reviewed
        self.gate=ReleaseSurfaceGate(self.app,registry=self.app,operations=[operation('/reviewed/{record_id}',reviewed)])
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=self.gate),base_url='http://surface.invalid')
        self.addAsyncCleanup(self.client.aclose)

    async def test_only_selected_method_and_binding_reach_downstream(self):
        response=await self.client.get('/reviewed/synthetic?untrusted_profile=legacy')
        self.assertEqual(response.status_code,200);self.assertEqual(self.calls,['reviewed'])
        response=await self.client.post('/reviewed/synthetic')
        self.assertEqual(response.status_code,503);self.assertEqual(self.calls,['reviewed'])

    async def test_unknown_route_alias_docs_and_override_headers_deny(self):
        for method,path in [('POST','/outside'),('GET','/unknown'),('GET','/docs'),('GET','/openapi.json'),
            ('GET','/api/v1/reviewed/synthetic'),('GET','/reviewed/synthetic/extra')]:
            with self.subTest(method=method,path=path):
                response=await self.client.request(method,path,headers={'X-Profile':'legacy','X-HTTP-Method-Override':'GET'})
                self.assertEqual(response.status_code,503);self.assertEqual(response.headers['cache-control'],'no-store')
                self.assertNotIn('SYNTHETIC_OUTSIDE_CONTENT',response.text)
        self.assertEqual(self.calls,[])

    async def test_denial_does_not_consume_body_or_run_downstream(self):
        received=[];sent=[]
        async def receive():received.append(True);raise AssertionError('Body must not be read')
        async def send(value):sent.append(value)
        await self.gate({'type':'http','method':'POST','path':'/outside','headers':[]},receive,send)
        self.assertEqual(received,[]);self.assertEqual(self.calls,[])
        self.assertEqual(sent[0]['status'],503)

    async def test_empty_missing_misnamed_duplicate_and_invalid_profiles_reject(self):
        good=operation('/reviewed/{record_id}',self.reviewed)
        for values in [[],[operation('/absent',self.reviewed)],
            [SurfaceOperation('GET',good.path,'unreviewed.endpoint')],[good,good],
            [SurfaceOperation('OPTIONS',good.path,good.endpoint)],[SurfaceOperation('GET','/reviewed?q=x',good.endpoint)]]:
            with self.subTest(operations=len(values)):
                with self.assertRaises(SurfaceConfigurationError):ReleaseSurfaceGate(self.app,registry=self.app,operations=values)

    async def test_exact_duplicate_registry_binding_rejects(self):
        self.app.add_api_route('/reviewed/{record_id}',self.reviewed,methods=['GET'])
        with self.assertRaises(SurfaceConfigurationError):
            ReleaseSurfaceGate(self.app,registry=self.app,operations=[operation('/reviewed/{record_id}',self.reviewed)])

    async def test_prior_parameter_route_does_not_activate_reviewed_static_path(self):
        app=FastAPI();calls=[]
        @app.get('/items/{item_id}')
        async def dynamic(item_id:str):calls.append('dynamic');return {'item':item_id}
        @app.get('/items/configuration')
        async def static():calls.append('static');return {'recorded':True}
        gate=ReleaseSurfaceGate(app,registry=app,operations=[operation('/items/configuration',static)])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=gate),base_url='http://surface.invalid') as client:
            response=await client.get('/items/configuration')
        self.assertEqual(response.status_code,503);self.assertEqual(calls,[])

    async def test_later_inserted_copied_name_cannot_inherit_permission(self):
        async def substitute(record_id:str):self.calls.append('substitute');return {'record_id':record_id}
        substitute.__module__=self.reviewed.__module__;substitute.__qualname__=self.reviewed.__qualname__
        self.app.router.routes.insert(0,APIRoute('/reviewed/{record_id}',substitute,methods=['GET']))
        response=await self.client.get('/reviewed/synthetic')
        self.assertEqual(response.status_code,503);self.assertEqual(self.calls,[])

    async def test_selected_route_keeps_its_own_authorization(self):
        app=FastAPI();calls=[]
        async def principal():raise HTTPException(403,'Synthetic current-principal denial')
        @app.get('/private',dependencies=[Depends(principal)])
        async def private():calls.append(True);return {'private':True}
        gate=ReleaseSurfaceGate(app,registry=app,operations=[operation('/private',private)])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=gate),base_url='http://surface.invalid') as client:
            response=await client.get('/private')
        self.assertEqual(response.status_code,403);self.assertEqual(calls,[])
        self.assertEqual(response.headers.get('cache-control'),'no-store')

    async def test_mounted_router_binding_uses_complete_prefix(self):
        app=FastAPI();router=APIRouter()
        @router.get('/record')
        async def record():return {'recorded':True}
        app.include_router(router,prefix='/api/v1/recovery')
        gate=ReleaseSurfaceGate(app,registry=app,operations=[operation('/api/v1/recovery/record',record)])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=gate),base_url='http://surface.invalid') as client:
            self.assertEqual((await client.get('/api/v1/recovery/record')).status_code,200)
            self.assertEqual((await client.get('/record')).status_code,503)

    async def test_selected_private_response_cannot_opt_into_public_caching(self):
        app=FastAPI()
        @app.get('/private')
        async def private():return JSONResponse({'synthetic':'recorded'},headers={'Cache-Control':'public, max-age=3600'})
        gate=ReleaseSurfaceGate(app,registry=app,operations=[operation('/private',private)])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=gate),base_url='http://surface.invalid') as client:
            response=await client.get('/private')
        self.assertEqual(response.status_code,200);self.assertEqual(response.headers['cache-control'],'no-store')
        self.assertEqual(response.json(),{'synthetic':'recorded'})

    async def test_configured_proxy_root_is_normalized_as_the_router_normalizes_it(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.gate,root_path='/proxy'),base_url='http://surface.invalid') as client:
            response=await client.get('/proxy/reviewed/synthetic')
        self.assertEqual(response.status_code,200);self.assertEqual(self.calls,['reviewed'])

    async def test_websocket_cannot_reuse_http_permission(self):
        sent=[]
        async def receive():raise AssertionError('No websocket body should be consumed')
        async def send(value):sent.append(value)
        await self.gate({'type':'websocket','path':'/reviewed/synthetic'},receive,send)
        self.assertEqual(sent,[{'type':'websocket.close','code':1008,'reason':'Feature unavailable'}])
        self.assertEqual(self.calls,[])

    async def test_lifespan_passthrough_does_not_claim_worker_or_startup_isolation(self):
        calls=[]
        async def downstream(scope,receive,send):calls.append(scope['type'])
        gate=ReleaseSurfaceGate(downstream,registry=self.app,operations=[operation('/reviewed/{record_id}',self.reviewed)])
        await gate({'type':'lifespan'},None,None)
        self.assertEqual(calls,['lifespan'])
