import sys
import os
import json

sys.path.insert(0, os.path.abspath("apps/api"))

from app.main import app

routes_list = []
for r in app.routes:
    methods = list(getattr(r, "methods", []))
    path = getattr(r, "path", None)
    name = getattr(r, "name", None)
    endpoint = getattr(r, "endpoint", None)
    ep_module = getattr(endpoint, "__module__", None) if endpoint else None
    ep_name = getattr(endpoint, "__name__", None) if endpoint else None
    tags = list(getattr(r, "tags", []))
    routes_list.append({
        "path": path,
        "methods": methods,
        "name": name,
        "module": ep_module,
        "endpoint": ep_name,
        "tags": tags
    })

routes_list.sort(key=lambda x: (x["path"] or "", str(x["methods"])))

with open("scratch/all_registered_api_routes.json", "w") as f:
    json.dump(routes_list, f, indent=2)

print(f"Dumped {len(routes_list)} routes to scratch/all_registered_api_routes.json")

# Check for duplicates
seen = {}
duplicates = []
for r in routes_list:
    for m in r["methods"]:
        key = f"{m} {r['path']}"
        if key in seen:
            duplicates.append({"route": key, "existing": seen[key], "new": r})
        else:
            seen[key] = r

print(f"Total method+path combinations: {len(seen)}")
print(f"Total duplicate collisions: {len(duplicates)}")
if duplicates:
    for d in duplicates:
        print(f"COLLISION: {d['route']}")
        print(f"  Existing: {d['existing']['module']}.{d['existing']['endpoint']}")
        print(f"  New:      {d['new']['module']}.{d['new']['endpoint']}")

