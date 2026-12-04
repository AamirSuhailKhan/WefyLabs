"""Explicit HTTP bindings for a restricted application profile.

This primitive does not activate a profile, change authentication or certify a
route. Callers must separately review each binding before installing the gate.
"""
from dataclasses import dataclass

from fastapi.routing import iter_route_contexts
from starlette._utils import get_route_path
from starlette.responses import JSONResponse
from starlette.routing import compile_path


@dataclass(frozen=True)
class SurfaceOperation:
    method: str
    path: str
    endpoint: str


class SurfaceConfigurationError(ValueError):
    pass


def _name(endpoint):
    return endpoint.__module__+'.'+endpoint.__qualname__


class ReleaseSurfaceGate:
    """Deny unknown bindings before downstream code or request body consumption."""

    def __init__(self,app,*,registry,operations):
        self.app=app
        self.registry=registry
        self.bindings=[]
        seen=set()
        for operation in tuple(operations):
            if (operation.method not in {'GET','POST','PUT','PATCH','DELETE','HEAD'}
                or not operation.path.startswith('/') or '?' in operation.path or '#' in operation.path):
                raise SurfaceConfigurationError('Invalid surface operation')
            key=(operation.method,operation.path)
            if key in seen:raise SurfaceConfigurationError('Duplicate surface operation')
            seen.add(key)
            matches=[route for route in iter_route_contexts(registry.routes)
                if operation.method in (route.methods or ()) and route.path==operation.path]
            if len(matches)!=1 or _name(matches[0].endpoint)!=operation.endpoint:
                raise SurfaceConfigurationError('Reviewed route binding is absent or ambiguous')
            self.bindings.append((operation,compile_path(operation.path)[0],matches[0].endpoint))
        if not self.bindings:raise SurfaceConfigurationError('An explicit nonempty surface is required')
        self.bindings=tuple(self.bindings)

    async def __call__(self,scope,receive,send):
        if scope['type']=='lifespan':
            await self.app(scope,receive,send)
            return
        if scope['type']=='websocket':
            await send({'type':'websocket.close','code':1008,'reason':'Feature unavailable'})
            return
        if scope['type']!='http':return
        path=get_route_path(scope)
        method=scope['method']
        eligible=[binding for binding in self.bindings
            if binding[0].method==method and binding[1].fullmatch(path)]
        if eligible:
            # Re-read the registry: a later router insertion must not inherit an
            # accepted path or a copied module/qualname. Check function identity.
            actual=next((route for route in iter_route_contexts(self.registry.routes)
                if method in (route.methods or ()) and compile_path(route.path)[0].fullmatch(path)),None)
            if actual is not None and any(actual.path==item.path and actual.endpoint is endpoint
                for item,_,endpoint in eligible):
                async def private_send(message):
                    if message['type']=='http.response.start':
                        headers=[(key,value) for key,value in message.get('headers',[])
                            if key.lower()!=b'cache-control']
                        message={**message,'headers':[*headers,(b'cache-control',b'no-store')]}
                    await send(message)
                await self.app(scope,receive,private_send)
                return
        response=JSONResponse({'detail':{'code':'FEATURE_OUTSIDE_ACTIVE_SURFACE',
            'message':'This feature is unavailable in the active application profile.','status':'UNAVAILABLE'}},
            status_code=503,headers={'Cache-Control':'no-store'})
        await response(scope,receive,send)
