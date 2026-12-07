import sys
sys.path.insert(0, "apps/api")
import os
os.environ["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"
os.environ["SECRET_KEY"] = "test-secret"
os.environ["ENVIRONMENT"] = "development"

from app.main import app
from fastapi.routing import APIRoute

print("Total in app.routes:", len(app.routes))
api_routes = 0
for i, r in enumerate(app.routes):
    route_type = type(r).__name__
    path = getattr(r, "path", None)
    methods = getattr(r, "methods", None)
    if isinstance(r, APIRoute):
        api_routes += 1
    if i < 20 or i > len(app.routes) - 10:
        print(f"[{i}] {route_type} | Path: {path} | Methods: {methods}")

print("Total APIRoute instances:", api_routes)

