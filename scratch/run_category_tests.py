import os
import sys
import subprocess
import glob

# Ensure database URL is pointing to local isolated test PostgreSQL
os.environ["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"

def run_tests_in_group(name, pattern_or_list):
    print(f"=== Category: {name} ===")
    test_files = []
    if isinstance(pattern_or_list, list):
        for item in pattern_or_list:
            if os.path.exists(os.path.join("apps", "api", "tests", item)):
                test_files.append(os.path.join("tests", item))
            elif os.path.exists(item):
                test_files.append(item)
    else:
        matched = glob.glob(os.path.join("apps", "api", "tests", pattern_or_list))
        test_files = [os.path.relpath(p, os.path.join("apps", "api")) for p in matched]

    print(f"Found {len(test_files)} files.")
    passed_files = 0
    failed_files = 0
    total_passed = 0
    total_failed = 0
    total_skipped = 0

    for tf in sorted(test_files):
        cmd = [sys.executable, "-m", "pytest", tf, "-q", "--tb=line"]
        res = subprocess.run(cmd, cwd=os.path.join("apps", "api"), capture_output=True, text=True, timeout=90)
        output_line = res.stdout.strip().split("\n")[-1] if res.stdout.strip() else res.stderr.strip().split("\n")[-1] if res.stderr.strip() else "No output"
        if res.returncode == 0:
            print(f"  [PASS] {os.path.basename(tf):<45} -> {output_line}")
            passed_files += 1
        else:
            print(f"  [FAIL] {os.path.basename(tf):<45} -> {output_line}")
            failed_files += 1

    print(f"Summary for {name}: {passed_files} passed files, {failed_files} failed files\n")

if __name__ == "__main__":
    db_concurrency_files = [
        "test_connection_pool_budget.py",
        "test_true_pg_concurrency_race.py",
        "test_exhaustive_domain_multitenancy.py",
        "test_alembic_0049_dry_run.py",
        "test_alembic_0050_migration.py",
        "test_alembic_0051_migration.py",
        "test_db_migration.py",
        "test_db_pool.py",
        "test_database_connection.py",
        "test_database_resilience.py",
        "test_concurrency_control.py",
        "test_concurrency_race.py",
        "test_concurrency_reservation.py"
    ]
    run_tests_in_group("Database, Concurrency & Pool", db_concurrency_files)

