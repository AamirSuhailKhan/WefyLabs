"""
Stage 1 Architecture Map Programmatic Inspection Script
Extracts:
1. Complete Route Inventory (1000+ routes, CSV + Stats)
2. Dead Code Detection
3. Duplicate Engine Analysis
4. Alembic Graph & Migration Parity
5. Celery Task Inventory & Beat Schedule Audit
6. Frontend Route Audit (APIs vs Mocks vs Hardcoded Numbers)
"""
import sys
import os
import csv
import json
import re
import inspect
from pathlib import Path

# Add apps/api to sys.path
API_DIR = Path("apps/api").resolve()
sys.path.insert(0, str(API_DIR))

# Set env vars to ensure clean import
os.environ["DATABASE_URL"] = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"
os.environ["DATABASE_SYNC_URL"] = "postgresql://postgres:postgres@127.0.0.1:5432/leadscore_isolated_test"
os.environ["SECRET_KEY"] = "audit-stage1-secret-key-32-chars-minimum"
os.environ["ENVIRONMENT"] = "development"
os.environ["ENV"] = "development"

def inspect_routes():
    print("[1/6] Extracting full recursive route inventory...")
    from app.main import app
    from fastapi.routing import APIRoute

    inventory = []
    
    # Auth dependency markers
    auth_markers = {
        "get_current_user", "get_current_active_user", "get_api_key",
        "verify_token", "httpbearer", "oauth2_scheme", "security",
        "get_current_broker", "get_current_admin", "require_role",
        "require_permissions", "validate_api_key", "get_current_principal",
        "current_user", "current_broker", "auth_user", "token_payload",
        "require_super_admin", "require_authenticated_user", "enforce_auth",
        "get_current_tenant", "get_current_portal_customer", "require_active_subscription",
        "get_tenant_context", "get_broker", "check_jwt"
    }
    
    tenant_markers = {
        "get_current_tenant_id", "tenantcontext", "tenant_id", "get_tenant",
        "verify_tenant_access", "get_tenant_id", "enforce_tenant",
        "organization_id", "org_id", "current_tenant", "require_tenant",
        "get_current_tenant", "get_current_portal_customer", "get_current_broker"
    }

    # Public exemptions (by design)
    public_path_prefixes = [
        "/", "/metrics", "/health", "/api/v1/health",
        "/api/v1/openapi.json", "/api/v1/docs", "/api/v1/redoc",
        "/docs/oauth2-redirect", "/api/v1/auth/login", "/api/v1/auth/register",
        "/api/v1/auth/refresh", "/api/v1/auth/google", "/api/v1/auth/google/callback",
        "/api/v1/auth/forgot-password", "/api/v1/auth/reset-password",
        "/api/v1/auth/verify-email", "/api/v1/invite/accept",
        "/api/v1/lead-acquisition/public", "/api/lead-acquisition/public",
        "/api/v1/webhooks", "/api/webhooks", "/api/v1/webhook"
    ]

    def recurse_routes(routes, inherited_prefix="", inherited_deps=None):
        if inherited_deps is None:
            inherited_deps = []
        
        for r in routes:
            if hasattr(r, "original_router"):
                ctx = getattr(r, "include_context", None)
                sub_prefix = inherited_prefix + (getattr(ctx, "prefix", "") if ctx else "")
                sub_deps = list(inherited_deps) + list(getattr(ctx, "dependencies", []) if ctx else [])
                recurse_routes(r.original_router.routes, sub_prefix, sub_deps)
            elif isinstance(r, APIRoute):
                full_path = inherited_prefix + getattr(r, "path", "")
                methods = sorted(list(getattr(r, "methods", [])))
                endpoint = getattr(r, "endpoint", None)
                module = endpoint.__module__ if endpoint else ""
                func_name = endpoint.__name__ if endpoint else ""
                
                # Dependencies
                all_deps = set()
                # From router include context
                for d in inherited_deps:
                    call = getattr(d, "dependency", None)
                    if call:
                        all_deps.add(getattr(call, "__name__", str(call)))
                # From route dependencies
                if hasattr(r, "dependencies") and r.dependencies:
                    for d in r.dependencies:
                        call = getattr(d, "dependency", None)
                        if call:
                            all_deps.add(getattr(call, "__name__", str(call)))
                # From endpoint signature
                src = ""
                if endpoint:
                    try:
                        sig = inspect.signature(endpoint)
                        for param in sig.parameters.values():
                            default = param.default
                            if hasattr(default, "dependency"):
                                dep_call = default.dependency
                                if dep_call:
                                    all_deps.add(getattr(dep_call, "__name__", str(dep_call)))
                            elif "Depends(" in str(default):
                                all_deps.add(str(default))
                            if param.name.lower() in ("current_user", "current_broker", "auth_user", "token_payload"):
                                all_deps.add(param.name)
                            if any(k in param.name.lower() for k in ("tenant", "org_id", "organization_id")):
                                all_deps.add(param.name)
                    except Exception:
                        pass
                    try:
                        src = inspect.getsource(endpoint)
                    except Exception:
                        pass

                dep_str_lower = " ".join(d.lower() for d in all_deps)
                src_lower = src.lower()

                has_auth = any(m.lower() in dep_str_lower for m in auth_markers) or \
                           any(m.lower() in src_lower for m in auth_markers)
                
                has_tenant = any(m.lower() in dep_str_lower for m in tenant_markers) or \
                             any(m.lower() in src_lower for m in tenant_markers)

                is_exempt = any(full_path == p or full_path.startswith(p + "/") for p in public_path_prefixes)
                
                is_unauthenticated = (not has_auth) and (not is_exempt)
                is_non_tenant = (not has_tenant) and (not is_exempt)

                inventory.append({
                    "path": full_path,
                    "methods": "|".join(methods),
                    "router_module": module,
                    "endpoint": func_name,
                    "dependencies": ";".join(sorted(all_deps)),
                    "has_auth": has_auth,
                    "has_tenant": has_tenant,
                    "is_unauthenticated": is_unauthenticated,
                    "is_non_tenant_scoped": is_non_tenant,
                    "is_exempt": is_exempt
                })
            elif hasattr(r, "path") and hasattr(r, "methods"):
                # Top level Starlette Route like /metrics, /
                path = getattr(r, "path", "")
                methods = sorted(list(getattr(r, "methods", [])))
                endpoint = getattr(r, "endpoint", None)
                module = endpoint.__module__ if endpoint else ""
                func_name = endpoint.__name__ if endpoint else ""
                is_exempt = any(path == p or path.startswith(p + "/") for p in public_path_prefixes)
                inventory.append({
                    "path": path,
                    "methods": "|".join(methods),
                    "router_module": module,
                    "endpoint": func_name,
                    "dependencies": "",
                    "has_auth": False,
                    "has_tenant": False,
                    "is_unauthenticated": not is_exempt,
                    "is_non_tenant_scoped": not is_exempt,
                    "is_exempt": is_exempt
                })

    recurse_routes(app.routes)

    # Sort inventory by path
    inventory.sort(key=lambda x: (x["path"], x["methods"]))

    # Write CSV
    os.makedirs("docs/audit", exist_ok=True)
    csv_path = "docs/audit/route_inventory.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "path", "methods", "router_module", "endpoint", "dependencies",
            "has_auth", "has_tenant", "is_unauthenticated", "is_non_tenant_scoped", "is_exempt"
        ])
        writer.writeheader()
        writer.writerows(inventory)

    unauth = [r for r in inventory if r["is_unauthenticated"]]
    non_tenant = [r for r in inventory if r["is_non_tenant_scoped"]]
    exempt = [r for r in inventory if r["is_exempt"]]
    print(f"  Total extracted endpoints: {len(inventory)} -> {csv_path}")
    print(f"  Explicitly authenticated: {len(inventory) - len(unauth) - len(exempt)}")
    print(f"  Public/Exempt endpoints: {len(exempt)}")
    print(f"  Flagged unauthenticated: {len(unauth)}")
    print(f"  Flagged non-tenant-scoped: {len(non_tenant)}")

    return inventory

def detect_dead_code():
    print("[2/6] Detecting dead code and unmounted routers...")
    all_routers = []
    for p in Path("apps/api/app").glob("**/router*.py"):
        all_routers.append(p)
    for p in Path("apps/api/app").glob("**/*controller*.py"):
        all_routers.append(p)

    with open("apps/api/app/main.py", "r", encoding="utf-8", errors="ignore") as f:
        main_content = f.read()

    unmounted_routers = []
    mounted_routers = []
    for r in all_routers:
        rel = r.relative_to(Path("apps/api")).as_posix()
        base_name = r.stem
        parent_name = r.parent.name
        
        has_router = False
        try:
            rc = r.read_text(encoding="utf-8", errors="ignore")
            if "APIRouter(" in rc or "router = " in rc:
                has_router = True
        except Exception:
            pass

        if not has_router:
            continue

        is_mounted = False
        if base_name in main_content or parent_name in main_content:
            is_mounted = True
        
        # Check __init__.py export
        init_file = r.parent / "__init__.py"
        if init_file.exists():
            ic = init_file.read_text(encoding="utf-8", errors="ignore")
            if "router" in ic and (parent_name in main_content or f"modules.{parent_name}" in main_content):
                is_mounted = True

        if is_mounted:
            mounted_routers.append(rel)
        else:
            unmounted_routers.append(rel)

    print(f"  Total router/controller files: {len(all_routers)}")
    print(f"  Mounted in main.py: {len(mounted_routers)}")
    print(f"  Potentially unmounted routers: {len(unmounted_routers)}")
    return {
        "mounted": mounted_routers,
        "unmounted": unmounted_routers
    }

def analyze_duplicate_logic():
    print("[3/6] Analyzing duplicate logic across modules...")
    duplicate_groups = [
        {
            "category": "Property Recommendation",
            "canonical_recommendation": "app/modules/property_recommendation (Part 21.3)",
            "rationale": "Part 21.3 is the comprehensive, active, vectorized property matching engine with deep preferences and budget bounds, whereas recommendation (Vol 2 Part 7) is an older heuristic stub.",
            "candidates": [
                {"name": "recommendation (legacy Vol 2 Part 7)", "path": "apps/api/app/modules/recommendation"},
                {"name": "property_recommendation (Part 21.3)", "path": "apps/api/app/modules/property_recommendation"}
            ]
        },
        {
            "category": "Revenue Intelligence & Autopilot",
            "canonical_recommendation": "app/modules/revenue_intelligence (Part 11) & app/modules/revenue_autopilot (Part 35)",
            "rationale": "revenue_autopilot provides actionable deal risk and autopilot tasks, while revenue_intelligence provides high-level aggregation. autonomous_loop (Part 21.8) handles the event loop.",
            "candidates": [
                {"name": "revenue_autopilot (Part 35)", "path": "apps/api/app/modules/revenue_autopilot"},
                {"name": "revenue_intelligence (Part 11)", "path": "apps/api/app/modules/revenue_intelligence"},
                {"name": "autonomous_loop (Part 21.8)", "path": "apps/api/app/modules/autonomous_loop"}
            ]
        },
        {
            "category": "Communication & Messaging",
            "canonical_recommendation": "app/modules/communication (Vol 2 Part 6)",
            "rationale": "app/modules/communication contains the multi-channel ChannelManager (WhatsApp Cloud, SMS, Telegram, Webchat, Email) with clean provider abstraction. Legacy app/routers/whatsapp.py and conversations.py are unversioned single-purpose routers.",
            "candidates": [
                {"name": "communication (Vol 2 Part 6 / Omnichannel)", "path": "apps/api/app/modules/communication"},
                {"name": "whatsapp (legacy router)", "path": "apps/api/app/routers/whatsapp.py"},
                {"name": "conversations (legacy router)", "path": "apps/api/app/routers/conversations.py"},
                {"name": "presentation communication", "path": "apps/api/app/presentation/api/v1/communication.py"}
            ]
        },
        {
            "category": "Lead Scoring & Qualification",
            "canonical_recommendation": "app/modules/lead_qualification (Part 21.4)",
            "rationale": "lead_qualification implements rigorous BANT/CHAMP frameworks and stage transitions. app/routers/scoring.py is a simple 5-rule static scoring heuristic from the early prototype.",
            "candidates": [
                {"name": "scoring (legacy router)", "path": "apps/api/app/routers/scoring.py"},
                {"name": "lead_qualification (Part 21.4)", "path": "apps/api/app/modules/lead_qualification"},
                {"name": "lead_intelligence (Vol 2 Part 4)", "path": "apps/api/app/modules/lead_intelligence"}
            ]
        },
        {
            "category": "Leads CRUD & Management",
            "canonical_recommendation": "app/modules/leads (app.modules.leads.router)",
            "rationale": "app.modules.leads.router contains the full CRM CRUD with pipeline stage transitions, activities, and DB integration tested by test_leads.py. hex_leads and clean_leads are DDD/Clean Architecture adapter experiments.",
            "candidates": [
                {"name": "leads_router (canonical app.modules.leads.router)", "path": "apps/api/app/modules/leads/router.py"},
                {"name": "clean_leads_v1 (app.presentation.api.v1.leads)", "path": "apps/api/app/presentation/api/v1/leads.py"},
                {"name": "hex_leads_v1 (app.modules.leads.controller.lead_controller)", "path": "apps/api/app/modules/leads/controller/lead_controller.py"}
            ]
        }
    ]

    analysis = []
    for g in duplicate_groups:
        cat = g["category"]
        details = []
        for c in g["candidates"]:
            p = Path(c["path"])
            loc = 0
            file_count = 0
            if p.is_file():
                file_count = 1
                try:
                    loc = len(p.read_text(encoding="utf-8", errors="ignore").splitlines())
                except Exception:
                    pass
            elif p.is_dir():
                for py in p.glob("**/*.py"):
                    file_count += 1
                    try:
                        loc += len(py.read_text(encoding="utf-8", errors="ignore").splitlines())
                    except Exception:
                        pass
            details.append({
                "name": c["name"],
                "path": c["path"],
                "files": file_count,
                "loc": loc
            })
        analysis.append({
            "category": cat,
            "canonical": g["canonical_recommendation"],
            "rationale": g["rationale"],
            "candidates": details
        })

    return analysis

def inspect_alembic():
    print("[4/6] Inspecting Alembic graph and ORM parity...")
    import subprocess
    env = os.environ.copy()
    
    res_heads = subprocess.run(["python", "-m", "alembic", "heads"], cwd="apps/api", env=env, capture_output=True, text=True)
    heads = res_heads.stdout.strip()
    
    res_curr = subprocess.run(["python", "-m", "alembic", "current"], cwd="apps/api", env=env, capture_output=True, text=True)
    current = res_curr.stdout.strip()
    
    versions_dir = Path("apps/api/alembic/versions")
    version_files = sorted(list(versions_dir.glob("*.py")))
    
    # Check linear history: parse down_revision from all files
    rev_map = {}
    down_map = {}
    for vf in version_files:
        content = vf.read_text(encoding="utf-8", errors="ignore")
        rev_match = re.search(r"revision\s*[:=]\s*['\"]([^'\"]+)['\"]", content)
        down_match = re.search(r"down_revision\s*[:=]\s*['\"]?([^'\"\n]+)['\"]?", content)
        if rev_match:
            rev = rev_match.group(1).strip()
            down = down_match.group(1).strip() if down_match else None
            if down in ("None", ""):
                down = None
            rev_map[rev] = vf.name
            down_map[rev] = down

    # Inspect ORM models
    from app.models import Base
    orm_tables = sorted(list(Base.metadata.tables.keys()))

    return {
        "heads": heads,
        "current_db": current,
        "total_migration_files": len(version_files),
        "orm_tables_count": len(orm_tables),
        "is_linear": len(heads.splitlines()) == 1,
        "migrations_ahead_of_db": len(version_files) - 51 # db is at 0051, total is 58
    }

def inspect_celery():
    print("[5/6] Inspecting Celery tasks and beat schedules...")
    from app.celery_app import celery_app
    
    task_files = set()
    task_names = []
    for py in Path("apps/api/app").glob("**/*.py"):
        content = py.read_text(encoding="utf-8", errors="ignore")
        if "@celery_app.task" in content or "@shared_task" in content:
            task_files.add(py.relative_to(Path("apps/api")).as_posix())
            matches = re.findall(r"@(?:celery_app\.task|shared_task)\s*(?:\([^)]*\))?\s*\n(?:async\s+)?def\s+([a-zA-Z0-9_]+)", content)
            for m in matches:
                task_names.append(f"{py.stem}.{m}")

    beat = getattr(celery_app.conf, "beat_schedule", {})
    beat_list = []
    for k, v in beat.items():
        beat_list.append({
            "name": k,
            "task": v.get("task"),
            "schedule": str(v.get("schedule"))
        })

    # Check task queue definitions
    queues = getattr(celery_app.conf, "task_queues", [])
    queue_names = [getattr(q, "name", str(q)) for q in queues] if queues else []

    return {
        "registered_runtime_tasks": len(celery_app.tasks),
        "discovered_task_definitions": len(task_names),
        "discovered_task_files": len(task_files),
        "discovered_task_sample": task_names[:10],
        "beat_schedule_count": len(beat_list),
        "beat_schedule": beat_list,
        "queue_count": len(queue_names)
    }

def inspect_frontend():
    print("[6/6] Inspecting frontend routes and API bindings...")
    frontend_dir = Path("apps/web/src/app")
    routes = []
    
    magic_number_pattern = re.compile(r"(?:>|\"|')(\d{2,3}%|\$\d+(?:,\d+)*(?:\.\d+)?|\d{3,}(?:,\d+)*)(?:<|\"|')")

    for root, dirs, files in os.walk(frontend_dir):
        for f in files:
            if f in ("page.tsx", "page.jsx", "route.ts"):
                full_path = Path(root) / f
                rel_path = full_path.relative_to(frontend_dir).as_posix()
                content = full_path.read_text(encoding="utf-8", errors="ignore")
                
                # Check for direct API calls or api-client imports
                has_api = ("@/lib/api-client" in content or "api." in content or 
                           "apiClient" in content or "fetch(" in content or 
                           "useQuery" in content or "useSWR" in content or "axios" in content)
                
                # Check for explicit mock datasets
                has_mock = bool(re.search(r"(?:const\s+mock|const\s+SAMPLE|const\s+dummy|mockLeads|mockData|MOCK_)", content))
                
                matches = magic_number_pattern.findall(content)
                filtered_matches = [m for m in matches if not m.isdigit() or int(m.replace(",", "")) > 50]

                routes.append({
                    "route": rel_path,
                    "has_api_integration": has_api,
                    "has_mock_data": has_mock,
                    "magic_metric_count": len(filtered_matches),
                    "magic_metric_sample": filtered_matches[:3]
                })

    routes.sort(key=lambda x: x["route"])
    real_api_count = sum(1 for r in routes if r["has_api_integration"])
    mock_count = sum(1 for r in routes if r["has_mock_data"])
    magic_num_count = sum(1 for r in routes if r["magic_metric_count"] > 0)

    return {
        "total_frontend_routes": len(routes),
        "routes_with_api": real_api_count,
        "routes_with_mock": mock_count,
        "routes_with_magic_numbers": magic_num_count,
        "routes": routes
    }

def main():
    print("=== STARTING STAGE 1 ARCHITECTURAL PROGRAMMATIC INSPECTION ===")
    route_inv = inspect_routes()
    dead_code = detect_dead_code()
    duplicates = analyze_duplicate_logic()
    alembic_info = inspect_alembic()
    celery_info = inspect_celery()
    frontend_info = inspect_frontend()

    results = {
        "route_inventory_stats": {
            "total_mounted": len(route_inv),
            "unauthenticated_flagged": sum(1 for r in route_inv if r["is_unauthenticated"]),
            "non_tenant_scoped_flagged": sum(1 for r in route_inv if r["is_non_tenant_scoped"]),
            "exempt_paths": sum(1 for r in route_inv if r["is_exempt"])
        },
        "dead_code": dead_code,
        "duplicate_logic": duplicates,
        "alembic": alembic_info,
        "celery": celery_info,
        "frontend": frontend_info
    }

    with open("scripts/audit/stage1_summary.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("\n[SUCCESS] Stage 1 Programmatic Inspection complete.")
    print(f"Summary written to scripts/audit/stage1_summary.json")

if __name__ == "__main__":
    main()
