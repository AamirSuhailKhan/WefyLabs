"""
Stage 5 Security and Multi-Tenant Isolation Test Runner
Executes comprehensive security, tenancy, RBAC, and revocation suites.
"""
import subprocess
import os
import json
import time

env = os.environ.copy()
env["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"
env["DATABASE_SYNC_URL"] = "postgresql://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"
env["SECRET_KEY"] = "test-secret-audit-key-32chars-min"
env["ENVIRONMENT"] = "development"
env["ENV"] = "development"

SECURITY_TESTS = [
    {
        "suite": "Tenant Isolation Security",
        "file": "apps/api/tests/test_tenant_isolation_security.py",
        "checks": "Cross-tenant data leakage, IDOR rejection, token validation"
    },
    {
        "suite": "RBAC & Role Dependencies",
        "file": "apps/api/tests/test_rbac_dependency.py",
        "checks": "Hierarchical role enforcement, unauthorized privilege escalation"
    },
    {
        "suite": "Logout Token Revocation",
        "file": "apps/api/tests/test_logout_token_revocation.py",
        "checks": "Redis token denylist, immediate revocation on logout"
    },
    {
        "suite": "Webhook Security & HMAC Verification",
        "file": "apps/api/tests/test_webhook_security.py",
        "checks": "HMAC-SHA256 signature verification, replay protection"
    },
    {
        "suite": "Auth & JWT Security",
        "file": "apps/api/tests/test_auth.py",
        "checks": "Password hashing, JWT generation, expired token rejection"
    }
]

def main():
    print("=== EXECUTING STAGE 5 SECURITY AUDIT TEST SUITES ===")
    results = []

    for item in SECURITY_TESTS:
        t_file = item["file"]
        print(f"\nRunning {item['suite']} ({t_file})...")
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
        
        summary_line = ""
        for line in reversed(res.stdout.splitlines()):
            if "passed" in line or "failed" in line or "error" in line:
                summary_line = line.strip()
                break

        print(f"  Result: {'PASS' if passed else 'FAIL'} ({duration}s) -> {summary_line}")
        results.append({
            "suite": item["suite"],
            "file": t_file,
            "checks": item["checks"],
            "passed": passed,
            "duration_s": duration,
            "summary": summary_line,
            "stdout_tail": "\n".join(res.stdout.splitlines()[-10:]),
            "stderr": res.stderr[:500] if res.stderr else ""
        })

    with open("scripts/audit/stage5_security_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("\nStage 5 Security Test Run complete. Saved to scripts/audit/stage5_security_results.json")

if __name__ == "__main__":
    main()

