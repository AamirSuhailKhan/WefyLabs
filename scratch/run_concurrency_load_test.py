import asyncio
import json
import os
import sys
import time
import uuid
import httpx

os.environ["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"
os.environ["REDIS_URL"] = "redis://127.0.0.1:6379/0"
sys.path.insert(0, os.path.abspath("apps/api"))

from app.config import settings
settings.REDIS_URL = "redis://127.0.0.1:6379/0"
settings.DATABASE_URL = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"

from app.database import AsyncSessionLocal
from app.models.broker import Broker
from app.models.lead import Lead
from app.modules.auth.service import create_access_token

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

async def setup_test_data():
    broker_id = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        async with session.begin():
            broker = Broker(
                id=broker_id,
                name="Load Test Broker",
                email=f"loadtest.{uuid.uuid4().hex[:6]}@wefylabs.com",
                phone=f"+9198765{uuid.uuid4().int % 100000:05d}"
            )
            session.add(broker)
            for i in range(25):
                lead = Lead(
                    id=uuid.uuid4(),
                    broker_id=broker_id,
                    name=f"Load Lead {i}",
                    email=f"load.lead{i}@example.com",
                    phone=f"+9198333222{i:02d}",
                    source="portal",
                    score="hot" if i % 2 == 0 else "warm",
                    score_confidence=0.90,
                    preferred_locations=["Downtown"],
                    status="active",
                    pipeline_stage="QUALIFIED",
                    country_confidence=1.0,
                    notes=[]
                )
                session.add(lead)
    token = create_access_token(data={"sub": str(broker_id), "role": "broker"})
    return broker_id, token

async def test_endpoint_concurrency(client, method, url, headers, concurrency, num_requests):
    semaphore = asyncio.Semaphore(concurrency)
    latencies = []
    errors = 0

    async def worker():
        nonlocal errors
        async with semaphore:
            t0 = time.time()
            try:
                resp = await client.request(method, url, headers=headers, timeout=10.0)
                dt = (time.time() - t0) * 1000
                if resp.status_code < 400:
                    latencies.append(dt)
                else:
                    errors += 1
            except Exception:
                errors += 1

    # Warmup request
    try:
        await client.request(method, url, headers=headers, timeout=10.0)
    except Exception:
        pass

    wall_start = time.time()
    tasks = [asyncio.create_task(worker()) for _ in range(num_requests)]
    await asyncio.gather(*tasks)
    total_time = time.time() - wall_start

    p50 = calc_percentile(latencies, 50)
    p95 = calc_percentile(latencies, 95)
    p99 = calc_percentile(latencies, 99)
    rps = len(latencies) / total_time if total_time > 0 else 0
    err_rate = (errors / num_requests) * 100.0 if num_requests > 0 else 0

    return {
        "concurrency": concurrency,
        "total_requests": num_requests,
        "completed": len(latencies),
        "errors": errors,
        "error_rate_pct": round(err_rate, 2),
        "total_time_sec": round(total_time, 3),
        "rps": round(rps, 2),
        "p50_ms": round(p50, 2),
        "p95_ms": round(p95, 2),
        "p99_ms": round(p99, 2),
    }

async def main():
    print("=" * 90)
    print("WEFYLABS CONTROLLED LOAD TEST & CONCURRENCY SCALING BENCHMARK")
    print("Base URL: http://127.0.0.1:8000 | Concurrency: [5, 10, 25, 50]")
    print("=" * 90)

    broker_id, token = await setup_test_data()
    auth_headers = {"Authorization": f"Bearer {token}"}
    base_url = "http://127.0.0.1:8000"

    # Step 1: Single-shot individual health probes (Baseline)
    print("\n--- 1. SINGLE-SHOT INDIVIDUAL HEALTH PROBES (ZERO-LOAD BASELINE) ---")
    async with httpx.AsyncClient(base_url=base_url) as client:
        probes = [
            ("Liveness Probe", "/health/live", {}),
            ("Readiness Probe (DB + Redis)", "/health/readiness", {}),
            ("Deep Health Diagnostic", "/health/deep", {}),
            ("Authenticated Lead Read", "/api/v1/leads", auth_headers),
        ]
        baseline_results = {}
        for name, path, hdrs in probes:
            t0 = time.time()
            resp = await client.get(path, headers=hdrs)
            ms = (time.time() - t0) * 1000
            baseline_results[name] = {"status": resp.status_code, "latency_ms": round(ms, 2)}
            print(f"  {name:30} -> HTTP {resp.status_code} | Latency: {ms:6.2f} ms")

    # Step 2: Concurrency Tiers (5, 10, 25, 50)
    print("\n--- 2. CONCURRENCY LOAD TEST DISTRIBUTIONS ---")
    concurrency_tiers = [
        (5, 50),
        (10, 100),
        (25, 150),
        (50, 200),
    ]

    target_endpoints = [
        ("Readiness Probe (/health/readiness)", "GET", "/health/readiness", {}),
        ("Deep Diagnostics (/health/deep)", "GET", "/health/deep", {}),
        ("Authenticated Leads Query (/api/v1/leads)", "GET", "/api/v1/leads", auth_headers),
    ]

    benchmark_matrix = {}

    limits = httpx.Limits(max_keepalive_connections=60, max_connections=100)
    async with httpx.AsyncClient(base_url=base_url, limits=limits) as client:
        for ep_name, method, path, hdrs in target_endpoints:
            print(f"\n[Benchmarking: {ep_name}]")
            benchmark_matrix[ep_name] = []
            for conc, reqs in concurrency_tiers:
                res = await test_endpoint_concurrency(client, method, path, hdrs, conc, reqs)
                benchmark_matrix[ep_name].append(res)
                print(f"  Concurrency {res['concurrency']:2d} ({res['total_requests']} reqs) -> "
                      f"RPS: {res['rps']:6.1f} | p50: {res['p50_ms']:5.1f}ms | "
                      f"p95: {res['p95_ms']:5.1f}ms | p99: {res['p99_ms']:5.1f}ms | "
                      f"Errors: {res['error_rate_pct']}%")

    # Save results to json
    final_output = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "baseline_single_shot": baseline_results,
        "concurrency_matrix": benchmark_matrix,
    }
    with open("scratch/load_test_distributions.json", "w") as f:
        json.dump(final_output, f, indent=2)

    print("\n" + "=" * 90)
    print(">>> CONTROLLED LOAD TEST COMPLETE. Results written to scratch/load_test_distributions.json")
    print("=" * 90)

if __name__ == "__main__":
    asyncio.run(main())

