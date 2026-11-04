import os
import re

api_dir = "apps/api/app"
router_defs = []

pattern = re.compile(r'APIRouter\s*\(([^)]*)\)')

for root, dirs, files in os.walk(api_dir):
    for f in files:
        if f.endswith(".py"):
            path = os.path.join(root, f)
            with open(path, "r", encoding="utf-8", errors="ignore") as py_file:
                content = py_file.read()
                matches = pattern.finditer(content)
                for m in matches:
                    args = m.group(1)
                    prefix_m = re.search(r'prefix\s*=\s*["\']([^"\']+)["\']', args)
                    prefix = prefix_m.group(1) if prefix_m else ""
                    rel_path = os.path.relpath(path, api_dir).replace("\\", "/")
                    router_defs.append({"file": rel_path, "prefix": prefix, "args": args.strip()})

print(f"Total APIRouter instances found: {len(router_defs)}")
print("\nRouters with '/v1' or 'api' in prefix:")
for r in router_defs:
    if "/v1" in r["prefix"] or "api" in r["prefix"]:
        print(f"  {r['file']}: prefix='{r['prefix']}'")

