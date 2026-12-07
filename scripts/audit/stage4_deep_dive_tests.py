"""
Stage 4 Deep-Dive Test Runner
Executes selected representative tests across the 8 functional areas
against local container leadscore_isolated_test and records outcomes.
"""
import subprocess
import os
import sys
import json
import time

env = os.environ.copy()
env["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"
env["DATABASE_SYNC_URL"] = "postgresql://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"
env["SECRET_KEY"] = "test-secret-audit-key-32chars-min"
env["ENVIRONMENT"] = "development"
env["ENV"] = "development"

TEST_AREAS = [
    {
        "area_id": 1,
        "name": "Lead Ingestion & Ingress Hub",
        "test_file": "apps/api/tests/test_volume2_part1_ingestion.py",
        "focus": "Webhook ingestion, validation, transactional outbox dispatch"
    },
    {
        "area_id": 2,
        "name": "AI Sales Agent & LLM Orchestration",
        "test_file": "apps/api/tests/test_part5_ai_agent.py",
        "focus": "Autonomous conversation turn, memory retrieval, human escalation"
    },
    {
        "area_id": 3,
        "name": "Omnichannel Communication & Delivery",
        "test_file": "apps/api/tests/test_part21_6_communication_providers.py",
        "focus": "ChannelManager multi-channel dispatch, SMS/Email fallbacks"
    },
    {
        "area_id": 4,
        "name": "Property Intelligence & Inventory OS",
        "test_file": "apps/api/tests/test_part19_inventory.py",
        "focus": "Unit inventory state machine, status transitions"
    },
    {
        "area_id": 5,
        "name": "Sales Pipeline & Opportunities",
        "test_file": "apps/api/tests/test_master_build_08_sales_pipeline.py",
        "focus": "Pipeline stage transitions, validation rules"
    },
    {
        "area_id": 6,
        "name": "Site Visits & Calendar OS",
        "test_file": "apps/api/tests/test_tasks_and_reminders.py",
        "focus": "Site visit scheduling, reminders, conflict checks"
    },
    {
        "area_id": 7,
        "name": "Customer Portal & Deal Room",
        "test_file": "apps/api/tests/test_part21_customer_security.py",
        "focus": "Magic link authentication, tenant isolation in portal"
    },
    {
        "area_id": 8,
        "name": "Revenue Autopilot & Learning",
        "test_file": "apps/api/tests/test_part35_celery.py",
        "focus": "Opportunity scanning, periodic Celery tasks"
    }
]

def main():
    print("=== EXECUTING STAGE 4 DEEP-DIVE TEST SUITES ===")
    results = []

    for item in TEST_AREAS:
        t_file = item["test_file"]
        print(f"\n[{item['area_id']}/8] Running {item['name']} ({t_file})...")
        t0 = time.time()
        res = subprocess.run(
            ["python", "-m", "pytest", t_file, "-v", "--tb=short"],
            cwd=".",
            env=env,
            capture_output=True,
            text=True
        )
        duration = round(time.time() - t0, 2)
        passed = "PASSED" in res.stdout and res.returncode == 0
        
        # Extract summary line
        summary_line = ""
        for line in reversed(res.stdout.splitlines()):
            if "passed" in line or "failed" in line or "error" in line:
                summary_line = line.strip()
                break

        print(f"  Result: {'PASS' if passed else 'FAIL'} ({duration}s) -> {summary_line}")
        results.append({
            "area_id": item["area_id"],
            "name": item["name"],
            "test_file": t_file,
            "focus": item["focus"],
            "passed": passed,
            "duration_s": duration,
            "summary": summary_line,
            "stdout_tail": "\n".join(res.stdout.splitlines()[-10:]),
            "stderr": res.stderr[:500] if res.stderr else ""
        })

    with open("scripts/audit/stage4_test_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("\nStage 4 Deep-Dive Test Run complete. Saved to scripts/audit/stage4_test_results.json")

if __name__ == "__main__":
    main()

