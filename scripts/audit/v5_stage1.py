"""Actual mounted route/dependency, task, migration and static import inventories."""
from __future__ import annotations

import argparse
import ast
import csv
import importlib.util
import inspect
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter, deque
from pathlib import Path

from v5_stage0_checks import clean_environment

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/audit/v5"


def csv_write(name, rows):
    if not rows:
        return
    fields = sorted(set().union(*(row.keys() for row in rows)))
    with (OUT / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def source_location(obj):
    try:
        path = Path(inspect.getsourcefile(obj)).resolve().relative_to(ROOT).as_posix()
        return path, inspect.getsourcelines(obj)[1]
    except (TypeError, OSError, ValueError):
        return "UNKNOWN", 0


def dep_names(dependant, seen=None):
    seen = set() if seen is None else seen
    names = []
    for dep in getattr(dependant, "dependencies", []):
        if id(dep) in seen:
            continue
        seen.add(id(dep))
        call = getattr(dep, "call", None)
        names.append(f"{getattr(call, '__module__', '')}.{getattr(call, '__qualname__', type(call).__name__)}")
        names.extend(dep_names(dep, seen))
    return sorted(set(names))


def effective_routes(routes):
    """Handle both eager APIRoutes and FastAPI's lazy included-router contexts."""
    for route in routes:
        expand = getattr(route, "effective_route_contexts", None)
        if expand is not None:
            yield from expand()
        else:
            yield route


def runtime():
    from v5_runtime import install_guard

    install_guard()
    sys.path.insert(0, str(ROOT / "apps/api"))
    from app.main import app

    rows = []
    for route in effective_routes(app.routes):
        endpoint = getattr(route, "endpoint", None)
        deps = dep_names(getattr(route, "dependant", None))
        auth = [d for d in deps if re.search(r"current_(user|broker)|auth|rbac|permission|api_key|portal.*token", d, re.IGNORECASE)]
        tenant = [d for d in deps if re.search(r"tenant|organi[sz]ation|current_broker|current_user", d, re.IGNORECASE)]
        file, line = source_location(endpoint)
        generation = "L3 modular" if "/modules/" in file else "L2 infrastructure/presentation" if any(s in file for s in ("/presentation/", "/infrastructure/")) else "L1 legacy/entrypoint"
        for method in sorted(getattr(route, "methods", []) or []):
            rows.append({"method": method, "path": route.path, "module": getattr(endpoint, "__module__", "UNKNOWN"),
                         "function": getattr(endpoint, "__qualname__", "UNKNOWN"), "file_path": file, "line": line,
                         "generation": generation, "dependency_graph": ";".join(deps),
                         "auth_candidates": ";".join(auth), "tenant_candidates": ";".join(tenant),
                         "no_auth_dependency_candidate": not bool(auth), "no_tenant_dependency_candidate": not bool(tenant),
                         "authorization_status": "UNKNOWN until endpoint/local behavior review",
                         "include_in_schema": getattr(route, "include_in_schema", False)})
    csv_write("route_inventory.csv", rows)
    from app.celery_app import celery_app

    celery_app.conf.update(broker_url="memory://", result_backend="cache+memory://")
    celery_app.loader.import_default_modules()
    tasks = []
    for name, task in sorted(celery_app.tasks.items()):
        file, line = source_location(task.run)
        tasks.append({"name": name, "file_path": file, "line": line, "max_retries": task.max_retries,
                      "default_retry_delay": task.default_retry_delay, "acks_late": task.acks_late,
                      "autoretry_for": str(getattr(task, "autoretry_for", ())),
                      "tenant_context_verified": "UNKNOWN", "idempotency_verified": "UNKNOWN"})
    csv_write("celery_tasks.csv", tasks)
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from app.models import Base

    cfg = Config(str(ROOT / "apps/api/alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "apps/api/alembic"))
    graph = ScriptDirectory.from_config(cfg)
    migrations = []
    for revision in graph.walk_revisions():
        path = Path(revision.path)
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        downgrade = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "downgrade"), None)
        migrations.append({"revision": revision.revision, "down_revision": str(revision.down_revision),
                           "file_path": path.relative_to(ROOT).as_posix(),
                           "downgrade_present": downgrade is not None, "downgrade_runtime_tested": False})
    csv_write("migration_graph.csv", migrations)
    keys = Counter((r["method"], r["path"]) for r in rows)
    import fastapi

    summary = {"fastapi_installed": fastapi.__version__,
               "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
               "mounted_method_paths": len(rows), "generations": dict(Counter(r["generation"] for r in rows)),
               "auth_dependency_candidates_absent": sum(r["no_auth_dependency_candidate"] for r in rows),
               "tenant_dependency_candidates_absent": sum(r["no_tenant_dependency_candidate"] for r in rows),
               "warning": "dependency-name heuristics are review candidates, not demonstrated auth bypasses",
               "duplicate_method_paths": [{"method": k[0], "path": k[1], "count": v} for k, v in keys.items() if v > 1],
               "celery_includes": list(celery_app.conf.include), "task_count_including_celery_builtins": len(tasks),
               "queues": [q.name for q in celery_app.conf.task_queues],
               "task_routes": celery_app.conf.task_routes,
               "beat": {k: {"task": v.get("task"), "schedule": str(v.get("schedule"))} for k, v in celery_app.conf.beat_schedule.items()},
               "orm_table_count": len(Base.metadata.tables), "orm_tables": sorted(Base.metadata.tables),
               "alembic_heads": graph.get_heads(), "alembic_bases": graph.get_bases(), "migration_count": len(migrations),
               "fresh_postgres_bootstrap": "NOT RUN: Docker unavailable; no existing DB used",
               "model_migration_parity": "UNKNOWN: requires fresh local PostgreSQL"}
    (OUT / "architecture_runtime.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("mounted_method_paths", "generations", "task_count_including_celery_builtins", "orm_table_count", "alembic_heads", "migration_count")}))


def static():
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().rstrip("\0").split("\0")
    modules, graph, scan_errors = {}, {}, []
    for name in paths:
        if name.startswith("apps/api/app/") and name.endswith(".py"):
            module = name.removeprefix("apps/api/").removesuffix(".py").replace("/", ".").removesuffix(".__init__")
            modules[module] = name
    for module, name in modules.items():
        try:
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8-sig"))
        except (OSError, SyntaxError) as error:
            scan_errors.append(f"{name}:{type(error).__name__}")
            continue
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(x.name for x in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    package = module if name.endswith("__init__.py") else module.rpartition(".")[0]
                    try:
                        base = importlib.util.resolve_name("." * node.level + base, package)
                    except (ValueError, ImportError):
                        continue
                imports.add(base)
                imports.update(f"{base}.{alias.name}" for alias in node.names)
        graph[module] = imports & modules.keys()
    runtime_info = json.loads((OUT / "architecture_runtime.json").read_text(encoding="utf-8"))
    queue = deque(["app.main", "app.celery_app", *runtime_info["celery_includes"]])
    visited = set()
    while queue:
        node = queue.popleft()
        if node in visited:
            continue
        visited.add(node)
        queue.extend(graph.get(node, set()) - visited)
    csv_write("import_reachability.csv", [{"module": module, "file_path": name,
                                              "static_reachable": module in visited,
                                              "verdict": "STATIC_IMPORT_PATH" if module in visited else "POSSIBLY_UNREACHABLE; dynamic imports not excluded"}
                                             for module, name in sorted(modules.items())])
    rows = []
    web_sources = [(p, (ROOT / p).read_text(encoding="utf-8-sig")) for p in paths
                   if p.startswith("apps/web/src/") and Path(p).suffix in {".ts", ".tsx"}]
    for name, content in web_sources:
        if Path(name).name not in {"page.tsx", "route.ts"}:
            continue
        rel = name.removeprefix("apps/web/src/app/")
        route = "/" + "/".join(p for p in rel.split("/")[:-1] if not p.startswith("("))
        refs = sorted({p for p, text in web_sources if route != "/" and re.search(r"['\"]" + re.escape(route) + r"['\"]", text)})
        rows.append({"route": route, "kind": "API handler" if name.endswith("route.ts") else "page",
                     "file_path": name, "api_call_candidate": bool(re.search(r"api\.|apiClient|fetch\(|api-client|useSWR|useQuery", content)),
                     "mock_candidate_lines": ";".join(str(i) for i, line in enumerate(content.splitlines(), 1) if re.search(r"mockData|MOCK_|SAMPLE|dummy|simulated", line, re.IGNORECASE)),
                     "source_reference_files": ";".join(refs), "navigation_verified": "UNKNOWN",
                     "data_authenticity": "UNKNOWN until endpoint and UI task inspection"})
    csv_write("ui_screen_inventory.csv", rows)
    (OUT / "architecture_static.json").write_text(json.dumps({"python_modules": len(modules), "static_reachable": len(visited & modules.keys()),
                                                             "scan_errors": scan_errors, "frontend_entrypoints": len(rows)}, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.runtime:
        runtime()
        return
    with tempfile.TemporaryDirectory(dir=ROOT / "scripts/audit", prefix=".v5-arch-") as temp:
        empty = Path(temp) / "empty.env"
        empty.write_text("", encoding="utf-8")
        env = dict(clean_environment(), ENV_FILE=str(empty))
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--runtime"], env=env, cwd=temp,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False)
        (OUT / "architecture_probe.log").write_text(p.stdout + p.stderr, encoding="utf-8")
        if p.returncode:
            raise SystemExit(f"Architecture probe failed ({p.returncode}); inspect sanitized log")
        print(p.stdout.splitlines()[-1])
    static()


if __name__ == "__main__":
    main()
