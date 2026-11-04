import re
import json

def audit_api_client():
    with open("apps/web/src/lib/api-client.ts", encoding="utf-8") as f:
        text = f.read()

    with open("scratch/openapi_operations_ledger.json") as f:
        backend_ops = json.load(f)

    # Backend routes map
    backend_routes = {}
    for k, v in backend_ops.items():
        method, path = k.split(" ", 1)
        backend_routes[(method.upper(), path)] = v

    # Extract all fetcher calls in api-client.ts
    # Match fetcher<...>(`...` or '...' or "...")
    fetcher_pattern = re.compile(r'fetcher(?:<[^>]+>)?\(\s*[`\'"]([^`\'"]+)[`\'"]')
    matches = fetcher_pattern.findall(text)
    print(f"Total fetcher endpoint calls in api-client.ts: {len(matches)}")

    unmatched = []
    matched = []

    for ep in matches:
        # Endpoint in fetcher is e.g. "/deals", "/properties", "/leads/${leadId}"
        clean_ep = ep.split("?")[0] # remove query params
        # Replace template expressions ${...} with {param}
        norm_ep = re.sub(r'\$\{[^}]+\}', '{param}', clean_ep)
        full_backend_path = f"/api/v1{norm_ep}" if not norm_ep.startswith("/api/v1") else norm_ep

        # Check if full_backend_path matches any registered backend path
        found = False
        for (m, bp) in backend_routes.keys():
            bp_norm = re.sub(r'\{[^}]+\}', '{param}', bp)
            if bp_norm == full_backend_path or bp_norm == full_backend_path.rstrip('/'):
                found = True
                matched.append((ep, m, bp))
                break

        if not found:
            unmatched.append(ep)

    print(f"Matched api-client endpoints: {len(matched)}")
    print(f"Unmatched api-client endpoints: {len(unmatched)}")
    
    unique_unmatched = sorted(set(unmatched))
    print(f"\nUnique Unmatched Endpoints in api-client.ts ({len(unique_unmatched)}):")
    for u in unique_unmatched:
        print(f"  {u}")

    with open("scratch/api_client_connectivity_audit.json", "w") as f:
        json.dump({
            "total": len(matches),
            "matched_count": len(matched),
            "unmatched_count": len(unmatched),
            "unique_unmatched": unique_unmatched
        }, f, indent=2)

if __name__ == "__main__":
    audit_api_client()

