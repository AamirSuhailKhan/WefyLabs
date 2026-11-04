import re
import json

def refined_audit():
    with open("apps/web/src/lib/api-client.ts", encoding="utf-8") as f:
        text = f.read()

    with open("scratch/openapi_operations_ledger.json") as f:
        backend_ops = json.load(f)

    backend_paths_norm = set()
    for k in backend_ops.keys():
        method, path = k.split(" ", 1)
        # normalize {id} to {param}
        norm = re.sub(r'\{[^}]+\}', '{param}', path)
        backend_paths_norm.add(norm)
        # Also add without /api/v1 prefix for easy comparison
        backend_paths_norm.add(norm.replace("/api/v1", ""))

    # Find all fetcher calls
    fetcher_pattern = re.compile(r'fetcher(?:<[^>]+>)?\(\s*[`\'"]([^`\'"]+)[`\'"]')
    matches = fetcher_pattern.findall(text)

    truly_missing = []
    truly_matched = []

    for ep in matches:
        # Strip query string or query expressions like ${qStr}, ${qs}, ${q}, ?...
        clean = re.split(r'\?|\$\{q|\$\{redirectUri', ep)[0]
        # Replace ${param} with {param}
        norm = re.sub(r'\$\{[^}]+\}', '{param}', clean)
        norm = norm.rstrip('/')
        
        # Check if norm or /api/v1 + norm is in backend_paths_norm
        if norm in backend_paths_norm or f"/api/v1{norm}" in backend_paths_norm:
            truly_matched.append(clean)
        else:
            truly_missing.append(clean)

    print(f"Total calls: {len(matches)}")
    print(f"Truly matched: {len(truly_matched)}")
    print(f"Truly missing/unmatched: {len(truly_missing)}")
    
    unique_missing = sorted(set(truly_missing))
    print(f"\nUnique truly unmatched endpoints ({len(unique_missing)}):")
    for u in unique_missing:
        # Also show norm
        norm = re.sub(r'\$\{[^}]+\}', '{param}', u).rstrip('/')
        print(f"  {u}  (normalized: {norm})")

    # Let's inspect each missing endpoint against backend to find closest matches
    print("\n--- Proximity Search for Unmatched Endpoints in Backend ---")
    for u in unique_missing:
        norm = re.sub(r'\$\{[^}]+\}', '{param}', u).rstrip('/')
        first_segment = norm.strip('/').split('/')[0] if norm.strip('/') else ''
        candidates = [bp for bp in backend_paths_norm if first_segment and first_segment in bp][:3]
        print(f"Target: {norm} -> Possible backend routes with '{first_segment}': {candidates}")

if __name__ == "__main__":
    refined_audit()

