import os
import re
import json

def audit_connectivity():
    # 1. Load OpenAPI operations
    with open("scratch/openapi_operations_ledger.json") as f:
        backend_ops = json.load(f)

    # Normalize backend routes:
    # Key in ledger is e.g. "GET /api/v1/properties"
    backend_paths = set()
    backend_method_paths = set()
    for k in backend_ops.keys():
        method, path = k.split(" ", 1)
        backend_method_paths.add((method.upper(), path))
        backend_paths.add(path)

    # 2. Scan apps/web/src for API calls
    # Match patterns like:
    # api.fetcher(`/path`) or fetch(`/api/...`) or `/api/v1/...`
    web_dir = "apps/web/src"
    frontend_calls = []

    # Regex for api paths in frontend code
    path_regex = re.compile(r'["\'`](/(?:api/v1/|api/)[a-zA-Z0-9_\-\/{}$]+)["\'`]')

    for root, dirs, files in os.walk(web_dir):
        for file in files:
            if file.endswith((".ts", ".tsx", ".js", ".jsx")):
                file_path = os.path.join(root, file)
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                    matches = path_regex.findall(content)
                    for m in matches:
                        # Clean template strings ${...} to {param}
                        normalized = re.sub(r'\$\{[^}]+\}', '{param}', m)
                        frontend_calls.append({
                            "raw": m,
                            "normalized": normalized,
                            "file": os.path.relpath(file_path, web_dir).replace("\\", "/")
                        })

    print(f"Total frontend API call references found: {len(frontend_calls)}")

    # Check matches against backend paths
    # Convert backend paths from {param_name} to {param} for fuzzy matching
    normalized_backend = {}
    for p in backend_paths:
        norm = re.sub(r'\{[^}]+\}', '{param}', p)
        normalized_backend[norm] = p

    missing_endpoints = []
    matched_endpoints = []

    for call in frontend_calls:
        norm_call = call["normalized"]
        # Handle trailing slash or without /api/v1
        found = False
        if norm_call in normalized_backend or norm_call.rstrip('/') in normalized_backend:
            found = True
        elif f"/api/v1{norm_call}" in normalized_backend:
            found = True
        elif norm_call.replace("/api/", "/api/v1/") in normalized_backend:
            found = True

        if found:
            matched_endpoints.append(call)
        else:
            missing_endpoints.append(call)

    print(f"Matched frontend API calls: {len(matched_endpoints)}")
    print(f"Potentially unmatched or suspicious calls: {len(missing_endpoints)}")

    unmatched_by_path = {}
    for m in missing_endpoints:
        unmatched_by_path.setdefault(m["normalized"], []).append(m["file"])

    print(f"\nUnique potentially unmatched paths: {len(unmatched_by_path)}")
    for path, files in sorted(unmatched_by_path.items()):
        print(f"  {path} (called in: {list(set(files))})")

    with open("scratch/connectivity_audit_results.json", "w") as f:
        json.dump({
            "total_calls": len(frontend_calls),
            "matched_count": len(matched_endpoints),
            "unmatched_count": len(missing_endpoints),
            "unmatched_paths": unmatched_by_path
        }, f, indent=2)

if __name__ == "__main__":
    audit_connectivity()

