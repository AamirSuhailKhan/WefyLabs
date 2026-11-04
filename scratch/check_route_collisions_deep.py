import sys
import os

sys.path.insert(0, os.path.abspath("apps/api"))

from app.main import app

def check_all_routes():
    # To check for shadowed or duplicate routes in Starlette/FastAPI,
    # we can recursively traverse app.router.routes and included routers!
    all_routes = []

    def extract_routes(router_or_app, current_prefix=""):
        routes = getattr(router_or_app, "routes", [])
        for r in routes:
            r_type = type(r).__name__
            if r_type == "_IncludedRouter":
                # Included router
                inc_ctx = getattr(r, "include_context", None)
                sub_prefix = getattr(inc_ctx, "prefix", "") if inc_ctx else ""
                orig_router = getattr(r, "original_router", None)
                if orig_router:
                    extract_routes(orig_router, current_prefix + sub_prefix)
            elif hasattr(r, "path") and hasattr(r, "methods"):
                full_path = current_prefix + r.path
                for m in r.methods:
                    all_routes.append({
                        "method": m,
                        "path": full_path,
                        "endpoint": f"{getattr(r.endpoint, '__module__', '')}.{getattr(r.endpoint, '__name__', '')}",
                        "name": getattr(r, "name", "")
                    })

    extract_routes(app.router, "")
    print(f"Total extracted sub-routes: {len(all_routes)}")

    # Detect exact duplicates
    seen = {}
    collisions = []
    for r in all_routes:
        key = (r["method"], r["path"])
        if key in seen:
            collisions.append({
                "method": r["method"],
                "path": r["path"],
                "first_endpoint": seen[key]["endpoint"],
                "second_endpoint": r["endpoint"]
            })
        else:
            seen[key] = r

    print(f"Total unique (method, path): {len(seen)}")
    print(f"Total exact collisions (shadowed routes): {len(collisions)}")
    for c in collisions:
        print(f"  COLLISION: {c['method']} {c['path']}")
        print(f"     1st: {c['first_endpoint']}")
        print(f"     2nd: {c['second_endpoint']}")

if __name__ == "__main__":
    check_all_routes()

