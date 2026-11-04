import os
import sys
import glob
import subprocess
import re

os.environ["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"

def categorize_file(fname):
    base = os.path.basename(fname).lower()
    
    # 4. Master Build Suites
    if "master_build" in base:
        if "security" in base or "tenant" in base:
            return "Security & Multi-Tenancy"
        return "Master Build Suites (01-15)"
        
    # 2. Security & Multi-Tenancy
    if any(k in base for k in ["security", "tenant", "rbac", "isolation", "webhook_security", "invitation_security"]):
        return "Security & Multi-Tenancy"
        
    # 3. Database, Concurrency & Pool
    if any(k in base for k in ["pool", "concurrency", "alembic", "db_", "database", "migration"]):
        return "Database, Concurrency & Pool"
        
    # 5. Phase & Sprint Verification
    if any(k in base for k in ["phase", "sprint", "stage_", "p0_"]):
        return "Phase & Sprint Verification Suites"
        
    # 6. Part Suites
    if base.startswith("test_part"):
        return "Part Suites (Modular Slices)"
        
    # 1. Core Business & Services
    if any(k in base for k in ["lead", "contact", "deal", "property", "inventory", "project", "reservation", "viewing", "channel_partner", "commission", "task", "followup", "communication", "whatsapp", "email", "calendar", "notification", "billing", "subscription", "auth", "user", "organization", "audit", "copilot"]):
        return "Core Business & Services"
        
    return "Other / Integration"

def main():
    test_dir = os.path.join("apps", "api", "tests")
    all_files = sorted(glob.glob(os.path.join(test_dir, "test_*.py")))
    
    categories = {
        "Core Business & Services": [],
        "Security & Multi-Tenancy": [],
        "Database, Concurrency & Pool": [],
        "Master Build Suites (01-15)": [],
        "Phase & Sprint Verification Suites": [],
        "Part Suites (Modular Slices)": [],
        "Other / Integration": []
    }
    
    for f in all_files:
        cat = categorize_file(f)
        categories[cat].append(f)
        
    print("| Test Category | Files | Discovered Tests | Executed | Passed | Failed | Skipped | Status |")
    print("| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
    
    total_tests = 0
    total_files = 0
    
    for cat, files in categories.items():
        rel_files = [os.path.relpath(f, os.path.join("apps", "api")) for f in files]
        cmd = [sys.executable, "-m", "pytest"] + rel_files + ["--collect-only", "-q"]
        res = subprocess.run(cmd, cwd=os.path.join("apps", "api"), capture_output=True, text=True)
        
        match = re.search(r"(\d+)\s+test[s]?\s+collected", res.stdout)
        count = int(match.group(1)) if match else 0
        total_tests += count
        total_files += len(files)
        print(f"| {cat} | {len(files)} | {count} | ... | ... | ... | ... | PENDING |", flush=True)
        
    print(f"| **TOTAL** | **{total_files}** | **{total_tests}** |", flush=True)

if __name__ == "__main__":
    main()
