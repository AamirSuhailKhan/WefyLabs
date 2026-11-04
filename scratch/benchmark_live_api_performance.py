import asyncio
import os
import sys
import time
import uuid
import statistics

def calc_percentile(arr, pct):
    if not arr:
        return 0.0
    sorted_arr = sorted(arr)
    k = (len(sorted_arr) - 1) * (pct / 100.0)
    f = int(k)
    c = f + 1
    if c < len(sorted_arr):
        return sorted_arr[f] + (k - f) * (sorted_arr[c] - sorted_arr[f])
    return sorted_arr[f]
from decimal import Decimal

sys.path.insert(0, os.path.abspath("apps/api"))

from app.config import settings
settings.REDIS_URL = "redis://127.0.0.1:6379/0"
settings.DATABASE_URL = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"

from httpx import AsyncClient, ASGITransport
from app.main import app

from app.database import AsyncSessionLocal
from app.models.broker import Broker
from app.models.lead import Lead
from app.modules.auth.service import create_access_token

async def run_performance_benchmarks():
    print("=" * 80)
    print("WEFYLABS LIVE RUNTIME PERFORMANCE & LATENCY BENCHMARK (PHASE 11)")
    print("=" * 80)

    # Setup a seeded test broker and leads in the isolated test DB
    broker_id = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        async with session.begin():
            broker = Broker(
                id=broker_id,
                name="Performance Test Broker",
                email=f"perf.{uuid.uuid4().hex[:6]}@wefylabs.com",
                phone=f"+9198765{uuid.uuid4().int % 100000:05d}"
            )
            session.add(broker)

            for i in range(15):
                lead = Lead(
                    id=uuid.uuid4(),
                    broker_id=broker_id,
                    name=f"Perf Lead {i}",
                    email=f"perf.lead{i}@example.com",
                    phone=f"+9198111222{i:02d}",
                    source="portal",
                    score="hot" if i % 2 == 0 else "warm",
                    score_confidence=0.88,
                    preferred_locations=["Whitefield"],
                    status="active",
                    pipeline_stage="QUALIFIED",
                    country_confidence=1.0,
                    notes=[]
                )
                session.add(lead)

    # Generate JWT token for broker
    token = create_access_token(data={"sub": str(broker_id), "role": "broker"})
    auth_headers = {"Authorization": f"Bearer {token}"}

    transport = ASGITransport(app=app)
    results = {}

    benchmarks = [
        ("GET /health/live", "GET", "/health/live", {}),
        ("GET /health/readiness", "GET", "/health/readiness", {}),
        ("GET /health/deep", "GET", "/health/deep", {}),
        ("GET /api/v1/leads", "GET", "/api/v1/leads", auth_headers),
        ("GET /api/v1/crm/leads", "GET", "/api/v1/crm/leads", auth_headers),
    ]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        for label, method, path, headers in benchmarks:
            latencies = []
            errors = 0
            iterations = 50

            # Warmup
            await client.request(method, path, headers=headers)

            t_start = time.time()
            for _ in range(iterations):
                t0 = time.time()
                try:
                    resp = await client.request(method, path, headers=headers)
                    dt = (time.time() - t0) * 1000
                    if resp.status_code < 400:
                        latencies.append(dt)
                    else:
                        errors += 1
                except Exception:
                    errors += 1
            total_duration = time.time() - t_start
            throughput = iterations / total_duration

            p50 = float(calc_percentile(latencies, 50))
            p95 = float(calc_percentile(latencies, 95))
            p99 = float(calc_percentile(latencies, 99))

            results[label] = {
                "iterations": iterations,
                "p50_ms": round(p50, 2),
                "p95_ms": round(p95, 2),
                "p99_ms": round(p99, 2),
                "throughput_rps": round(throughput, 1),
                "error_rate_pct": round((errors / iterations) * 100, 2)
            }
            print(f"[{label}] -> p50: {p50:.2f}ms | p95: {p95:.2f}ms | p99: {p99:.2f}ms | Throughput: {throughput:.1f} rps | Errors: {errors}")

    print("\n" + "=" * 80)
    print("BENCHMARK SUMMARY TABLE:")
    print(f"{'Endpoint':<30} | {'p50 (ms)':<10} | {'p95 (ms)':<10} | {'p99 (ms)':<10} | {'RPS':<8} | {'Errors'}")
    print("-" * 80)
    for endpoint, data in results.items():
        print(f"{endpoint:<30} | {data['p50_ms']:<10} | {data['p95_ms']:<10} | {data['p99_ms']:<10} | {data['throughput_rps']:<8} | {data['error_rate_pct']}%")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(run_performance_benchmarks())
