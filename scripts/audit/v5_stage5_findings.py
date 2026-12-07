from v5_ledger import finding, finish

for suffix, title, path, symbol, lines, evidence, impact in [
    ("001", "Authenticated tenant A reads tenant B listing comparison", "apps/api/app/modules/recommendation/service.py", "PropertyRecommendationService.compare_properties / POST /api/v1/recommendations/compare", "187-198", "Real local JWT authentication and real SQLite rows: HTTP 200 returns two tenant-B property IDs/private titles to tenant A. Only DB dependency redirected to ephemeral session; no auth mock. test_reproduces_authenticated_a_reading_b_property_comparison.", "Private listing confidentiality crosses tenant boundary."),
    ("002", "Authenticated tenant A inserts into tenant B price book", "apps/api/app/modules/inventory/router.py", "add_price_entry / POST /api/v1/inventory/price-books/{id}/entries", "321-330", "Real local JWT authentication and real SQLite rows: HTTP 201, DB confirms new entry under B-owned book using A identity. Service add_entry inventory/service.py:546-563 lacks ownership argument/check. test_reproduces_authenticated_a_writing_b_price_book_entry.", "Foreign tenant price-book integrity can be modified."),
]:
    finding({"id": f"V5-S5-{suffix}", "stage": 5, "title": title, "file_path": path, "symbol_or_route": symbol,
             "line_range": lines, "status_label": "BROKEN", "evidence": evidence + " tests/audit/test_v5_security.py; docs/audit/v5/test_v5_security.log (5 tests, OK).",
             "customer_impact": impact, "severity": "P0", "confidence": "H", "recommended_action": "FIX",
             "effort_dev_days": "ASSUMPTION 1-2 each", "dependencies": ["Stage 32 scoped approval", "Tenant lineage contract", "Fail-before/pass-after negative authorization tests"],
             "scope": "Mounted local app exploit reproduced; hosted PostgreSQL/RLS not inspected; no production access"})

finish(5, "docs/audit/v5/05_security_and_tenancy.md", limitations=["Not exhaustive authorization proof for all routes, jobs, caches, vector search or files", "Secret candidates unvalidated", "Dependency advisory reachability untested"])
