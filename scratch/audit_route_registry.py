import sys
import os

# Add apps/api to sys.path
sys.path.insert(0, os.path.abspath("apps/api"))

from app.main import app

def inspect_routes():
    print(f"Total routes registered in FastAPI: {len(app.routes)}")
    
    route_map = {}
    collisions = []

    for route in app.routes:
        methods = getattr(route, "methods", None)
        path = getattr(route, "path", None)
        endpoint = getattr(route, "endpoint", None)
        endpoint_module = getattr(endpoint, "__module__", "unknown") if endpoint else "unknown"
        endpoint_name = getattr(endpoint, "__name__", "unknown") if endpoint else "unknown"

        if path and methods:
            for m in methods:
                key = (m, path)
                if key in route_map:
                    collisions.append({
                        "method": m,
                        "path": path,
                        "first": route_map[key],
                        "duplicate": f"{endpoint_module}.{endpoint_name}"
                    })
                else:
                    route_map[key] = f"{endpoint_module}.{endpoint_name}"

    print(f"\n--- Collisions detected: {len(collisions)} ---")
    for c in collisions:
        print(f"COLLISION: {c['method']} {c['path']}")
        print(f"   First:     {c['first']}")
        print(f"   Duplicate: {c['duplicate']}")

    # Check specifically for /workflows, /workflows/{id}/execute, /intelligence/insights
    print("\n--- Specifically checking flagged paths ---")
    flagged = ["/workflows", "/workflows/{id}/execute", "/intelligence/insights"]
    for (m, p), ep in route_map.items():
        for f in flagged:
            if f in p:
                print(f"MATCH: {m} {p} -> {ep}")

if __name__ == "__main__":
    inspect_routes()

