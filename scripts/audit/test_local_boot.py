import os
import sys
import subprocess
import time

def test_boots():
    print("=== TESTING LOCAL BOOT CAPABILITIES ===")
    
    # 1. Database & Redis config
    db_url = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"
    redis_url = "redis://127.0.0.1:6379/0"
    os.environ["DATABASE_URL"] = db_url
    os.environ["REDIS_URL"] = redis_url
    os.environ["ENV"] = "testing"
    
    sys.path.insert(0, os.path.abspath("apps/api"))
    
    results = {}
    
    # Test Backend Import
    try:
        t0 = time.time()
        from app.main import app
        import_time = time.time() - t0
        results["backend_import"] = {
            "status": "SUCCESS",
            "title": app.title,
            "version": app.version,
            "import_time_sec": round(import_time, 2)
        }
    except Exception as e:
        results["backend_import"] = {
            "status": "FAILED",
            "error": str(e),
            "type": type(e).__name__
        }
        
    # Test Celery App Import
    try:
        t0 = time.time()
        from app.celery_app import celery_app
        tasks_count = len(celery_app.tasks)
        results["celery_import"] = {
            "status": "SUCCESS",
            "registered_tasks_count": tasks_count,
            "import_time_sec": round(time.time() - t0, 2)
        }
    except Exception as e:
        results["celery_import"] = {
            "status": "FAILED",
            "error": str(e),
            "type": type(e).__name__
        }
        
    # Test DB Connection via SQLAlchemy
    try:
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine
        import asyncio
        
        async def check_db():
            engine = create_async_engine(db_url, echo=False)
            async with engine.connect() as conn:
                res = await conn.execute(text("SELECT current_database(), version();"))
                row = res.fetchone()
                return {"database": row[0], "version": row[1]}
                
        db_res = asyncio.run(check_db())
        results["db_connection"] = {
            "status": "SUCCESS",
            "details": db_res
        }
    except Exception as e:
        results["db_connection"] = {
            "status": "FAILED",
            "error": str(e),
            "type": type(e).__name__
        }
        
    # Test Frontend Typecheck
    try:
        t0 = time.time()
        p = subprocess.run(["npm", "run", "typecheck", "--prefix", "apps/web"], capture_output=True, text=True, timeout=60)
        results["frontend_typecheck"] = {
            "status": "SUCCESS" if p.returncode == 0 else "FAILED",
            "exit_code": p.returncode,
            "stdout": p.stdout.strip()[:200],
            "stderr": p.stderr.strip()[:200],
            "duration_sec": round(time.time() - t0, 2)
        }
    except Exception as e:
        results["frontend_typecheck"] = {
            "status": "ERROR",
            "error": str(e)
        }

    # Test Frontend Specs (Vitest equivalent run-specs.mjs)
    try:
        t0 = time.time()
        p = subprocess.run(["npm", "test", "--prefix", "apps/web"], capture_output=True, text=True, timeout=60)
        results["frontend_specs"] = {
            "status": "SUCCESS" if p.returncode == 0 else "FAILED",
            "exit_code": p.returncode,
            "summary": [line for line in p.stdout.splitlines() if "Passed" in line or "Suites" in line or "Failed" in line],
            "duration_sec": round(time.time() - t0, 2)
        }
    except Exception as e:
        results["frontend_specs"] = {
            "status": "ERROR",
            "error": str(e)
        }
        
    import json
    with open("scripts/audit/boot_test_results.json", "w", encoding="utf-8") as fp:
        json.dump(results, fp, indent=2)
        
    print("Boot check complete. Output:")
    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    test_boots()

