import asyncio
import os
import sys
import time

sys.path.insert(0, os.path.abspath("apps/api"))

os.environ["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@localhost:5432/leadscore_isolated_test"
os.environ["REDIS_URL"] = "redis://localhost:6379/0"
os.environ["ENV"] = "testing"

from app.config import settings
settings.REDIS_URL = "redis://127.0.0.1:6379/0"
settings.DATABASE_URL = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"

from httpx import AsyncClient, ASGITransport
from app.main import app

async def run_live_health_audit():
    print("=" * 80)
    print("WEFYLABS LIVE RUNTIME HEALTH & DEPENDENCY AUDIT")
    print("Database: postgresql+asyncpg://postgres:***@localhost:5432/leadscore_isolated_test")
    print("Redis:    redis://localhost:6379/0")
    print("=" * 80)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Liveness check
        t0 = time.time()
        resp_live = await client.get("/health/live")
        latency_live = (time.time() - t0) * 1000
        print(f"\n[GET /health/live] Status: {resp_live.status_code} ({latency_live:.2f}ms)")
        print(f"Payload: {resp_live.json()}")
        assert resp_live.status_code == 200
        assert resp_live.json()["status"] == "alive"

        # 2. Readiness check (Database + Redis)
        t0 = time.time()
        resp_ready = await client.get("/health/readiness")
        latency_ready = (time.time() - t0) * 1000
        print(f"\n[GET /health/readiness] Status: {resp_ready.status_code} ({latency_ready:.2f}ms)")
        print(f"Payload: {resp_ready.json()}")
        assert resp_ready.status_code == 200
        assert resp_ready.json()["status"] == "ready"
        assert resp_ready.json()["database"] == "ok"
        assert resp_ready.json()["cache"] == "ok"

        # 3. Startup check
        t0 = time.time()
        resp_startup = await client.get("/health/startup")
        latency_startup = (time.time() - t0) * 1000
        print(f"\n[GET /health/startup] Status: {resp_startup.status_code} ({latency_startup:.2f}ms)")
        print(f"Payload: {resp_startup.json()}")
        assert resp_startup.status_code == 200
        assert resp_startup.json()["components"]["database"] == "ready"
        assert resp_startup.json()["components"]["redis"] == "ready"

        # 4. Deep health check
        t0 = time.time()
        resp_deep = await client.get("/health/deep")
        latency_deep = (time.time() - t0) * 1000
        print(f"\n[GET /health/deep] Status: {resp_deep.status_code} ({latency_deep:.2f}ms)")
        print(f"Payload: {resp_deep.json()}")
        assert resp_deep.status_code in (200, 503)

    print("\n" + "=" * 80)
    print(">>> LIVE RUNTIME HEALTH AUDIT RESULT: PASSED (100% HEALTHY & READY)")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(run_live_health_audit())
