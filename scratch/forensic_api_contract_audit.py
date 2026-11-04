import re
import json

def parse_api_client():
    with open("apps/web/src/lib/api-client.ts", "r", encoding="utf-8") as f:
        lines = f.readlines()

    with open("scratch/openapi_operations_ledger.json", "r", encoding="utf-8") as f:
        backend_ledger = json.load(f)

    functions = []
    
    current_namespace = "root"
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        ns_m = re.match(r"^([a-zA-Z0-9_]+)\s*:\s*\{$", stripped)
        if ns_m and not stripped.startswith("//"):
            current_namespace = ns_m.group(1)
            i += 1
            continue

        fn_m = re.match(r"^([a-zA-Z0-9_]+)\s*:\s*(?:async\s*)?\(([^)]*)\)\s*(?:=>|:)", stripped)
        if fn_m and not stripped.startswith("//"):
            fn_name = fn_m.group(1)
            start_line = i + 1

            fn_code = ""
            brace_count = 0
            paren_count = 0
            while i < len(lines):
                cur_line = lines[i]
                fn_code += cur_line + "\n"
                for char in cur_line:
                    if char == '{': brace_count += 1
                    elif char == '}': brace_count -= 1
                    elif char == '(': paren_count += 1
                    elif char == ')': paren_count -= 1
                
                if "fetcher" in fn_code:
                    if (brace_count <= 0 and paren_count <= 0 and cur_line.strip().endswith(",")) or \
                       (brace_count < 0):
                        break
                if len(fn_code.splitlines()) > 50:
                    break
                i += 1

            fetcher_call_m = re.search(r"fetcher(?:<[^>]+>)?\(\s*([`'\"][^`'\"]+[`'\"])", fn_code)
            if fetcher_call_m:
                raw_url = fetcher_call_m.group(1).strip("`'\"")
                
                method = "GET"
                method_m = re.search(r"method\s*:\s*['\"](POST|GET|PATCH|PUT|DELETE)['\"]", fn_code)
                if method_m:
                    method = method_m.group(1)

                functions.append({
                    "namespace": current_namespace,
                    "function_name": fn_name,
                    "method": method,
                    "raw_url": raw_url,
                    "line_number": start_line,
                    "code_snippet": fn_code[:200].strip()
                })
        i += 1

    unique = []
    seen = set()
    for f in functions:
        k = (f["namespace"], f["function_name"], f["method"], f["raw_url"])
        if k not in seen:
            seen.add(k)
            unique.append(f)

    # Accurate normalization
    def normalize_url(raw_url):
        # 1. strip literal query params starting with ?
        url = raw_url.split("?")[0]
        # 2. strip interpolated query parameters like ${qStr}, ${qs}, ${q}, ${query}, ${redirectUri ? ...}
        url = re.sub(r"\$\{[^}]*\?.*", "", url)
        url = re.sub(r"\$\{[^}]*$", "", url)  # unclosed template interpolation due to nested backticks
        url = re.sub(r"\$\{(?:qStr|qs|q|query|queryParams|params|options)\}.*", "", url)
        # 3. replace path parameter interpolations ${id}, ${leadId}, ${foo} with {param}
        url = re.sub(r"\$\{[^}]+\}", "{param}", url)
        # 4. strip trailing slash
        if url.endswith("/") and len(url) > 1:
            url = url[:-1]
        return url

    backend_ops = []
    for op_key, op_val in backend_ledger.items():
        parts = op_key.split(" ")
        m = parts[0]
        p = parts[1]
        norm_p = re.sub(r"\{[^}]+\}", "{param}", p)
        backend_ops.append({
            "key": op_key,
            "method": m,
            "path": p,
            "norm_path": norm_p,
            "summary": op_val.get("summary", ""),
            "operation_id": op_val.get("operation_id", "")
        })

    exact_matches = []
    aliased_matches = []
    unmatched = []

    for fn in unique:
        norm_client = normalize_url(fn["raw_url"])
        candidates = [
            norm_client,
            f"/api/v1{norm_client}",
            f"/api{norm_client}"
        ]

        matched = None
        for cand in candidates:
            for b in backend_ops:
                if b["method"] == fn["method"] and (b["norm_path"] == cand or b["path"] == cand):
                    matched = b
                    break
            if matched:
                break

        if matched:
            fn["backend_op"] = matched["key"]
            fn["summary"] = matched["summary"]
            if matched["path"].startswith("/api/v1"):
                exact_matches.append(fn)
            else:
                aliased_matches.append(fn)
        else:
            diff_methods = [b["method"] for b in backend_ops if any(b["norm_path"] == c for c in candidates)]
            fn["diff_methods"] = diff_methods
            fn["norm_client"] = norm_client
            unmatched.append(fn)

    print(f"Total Unique Functions: {len(unique)}")
    print(f"Exact Matches: {len(exact_matches)}")
    print(f"Aliased Matches: {len(aliased_matches)}")
    print(f"Unmatched: {len(unmatched)}")

    print("\n--- REMAINING UNMATCHED BREAKDOWN ---")
    for u in unmatched:
        print(f"[{u['namespace']}.{u['function_name']}] {u['method']} {u['raw_url']} -> {u['norm_client']} (Line {u['line_number']}) - Backend has: {u['diff_methods']}")

    with open("scratch/forensic_contract_ledger.json", "w") as out:
        json.dump({
            "summary": {
                "total_functions": len(unique),
                "exact_matches": len(exact_matches),
                "aliased_matches": len(aliased_matches),
                "unmatched": len(unmatched)
            },
            "exact_matches": exact_matches,
            "aliased_matches": aliased_matches,
            "unmatched": unmatched
        }, out, indent=2)

if __name__ == "__main__":
    parse_api_client()
