"""Draft public recommendation composition, preserving unique legacy routes."""
from copy import copy

from fastapi import APIRouter
from fastapi.routing import APIRoute


def compose_recommendation_routes(canonical: APIRouter, legacy: APIRouter, legacy_prefix: str = '/api') -> APIRouter:
    occupied = {(route.path, method) for route in canonical.routes if isinstance(route, APIRoute) for method in route.methods}
    compatibility = copy(legacy)
    compatibility.routes = []
    for route in legacy.routes:
        if not isinstance(route, APIRoute):
            raise TypeError('Recommendation composition supports HTTP API routes only.')
        methods = set(route.methods)
        duplicates = {method for method in methods if (legacy_prefix + route.path, method) in occupied}
        if duplicates:
            if duplicates != methods:
                raise ValueError('A partially overlapping multi-method route must be split explicitly.')
            continue
        compatibility.routes.append(route)
    combined = APIRouter()
    # Recent FastAPI versions retain lazy included-router entries. Order copied
    # source routes before inclusion rather than sorting those internal entries.
    for dynamic in (False, True):
        for source, prefix in ((canonical, ''), (compatibility, legacy_prefix)):
            selected = [route for route in source.routes if bool(route.path.count('{')) == dynamic]
            if not selected:
                continue
            selected.sort(key=lambda route: (route.path.count('{'), -len(route.path.split('/'))))
            group = copy(source)
            group.routes = selected
            combined.include_router(group, prefix=prefix)
    return combined
