from collections import Counter

from app.main import app


def test_no_duplicate_operation_paths():
    seen = Counter()
    for route in app.routes:
        methods = getattr(route, "methods", set()) or set()
        path = getattr(route, "path", "")
        for method in methods:
            seen[f"{method} {path}"] += 1

    duplicates = {k: v for k, v in seen.items() if v > 1}
    assert not duplicates, f"Duplicate route registrations: {duplicates}"


def test_openapi_operation_ids_unique():
    schema = app.openapi()
    op_ids = []
    for path_item in schema.get("paths", {}).values():
        for operation in path_item.values():
            if isinstance(operation, dict) and "operationId" in operation:
                op_ids.append(operation["operationId"])
    dupes = {oid for oid in op_ids if op_ids.count(oid) > 1}
    assert not dupes, f"Duplicate operationId values: {dupes}"
