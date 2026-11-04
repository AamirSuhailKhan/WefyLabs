import sys
import os
import json

sys.path.insert(0, os.path.abspath("apps/api"))

from app.main import app

def analyze_openapi():
    schema = app.openapi()
    paths = schema.get("paths", {})
    print(f"Total OpenAPI path URLs registered: {len(paths)}")
    
    total_operations = 0
    operations_by_tag = {}
    path_method_map = {}

    for path, methods_dict in paths.items():
        for method, op in methods_dict.items():
            if method.lower() in ("get", "post", "put", "patch", "delete", "options", "head"):
                total_operations += 1
                op_id = op.get("operationId", "unnamed")
                tags = tuple(op.get("tags", ["Untagged"]))
                for tag in tags:
                    operations_by_tag[tag] = operations_by_tag.get(tag, 0) + 1
                path_method_map[f"{method.upper()} {path}"] = {
                    "operation_id": op_id,
                    "tags": list(tags),
                    "summary": op.get("summary", "")
                }

    print(f"Total API operations: {total_operations}")
    print(f"\nTop tags by operation count:")
    for tag, count in sorted(operations_by_tag.items(), key=lambda x: x[1], reverse=True)[:25]:
        print(f"  {tag:<35}: {count}")

    # Check for flagged collision paths:
    print("\n--- Checking Flagged Paths ---")
    for f in ["/workflows", "/intelligence", "/insights", "/leads", "/properties", "/brokers"]:
        matched = [k for k in path_method_map.keys() if f in k]
        print(f"Paths containing '{f}': ({len(matched)})")
        for m in sorted(matched)[:10]:
            print(f"   {m} -> {path_method_map[m]['operation_id']} (Tags: {path_method_map[m]['tags']})")
        if len(matched) > 10:
            print(f"   ... and {len(matched) - 10} more")

    # Save full openapi dump
    with open("scratch/openapi_operations_ledger.json", "w") as f:
        json.dump(path_method_map, f, indent=2)
    print(f"\nSaved full operations ledger to scratch/openapi_operations_ledger.json")

if __name__ == "__main__":
    analyze_openapi()

