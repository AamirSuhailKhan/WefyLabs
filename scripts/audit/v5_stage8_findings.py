from v5_ledger import finding, finish

for suffix, title, lines, label, effort, evidence, impact in [
    ("001", "Security-status endpoint returns hardcoded compliance and tenant-isolation assurances", "53-64", "BROKEN", "ASSUMPTION 0.5-1", "Real local authenticated GET /api/v1/compliance/security-status returned soc2_readiness=compliant, iso27001_readiness=compliant and strict RLS strings. Source literals, not deployment measurement; earlier real local tenant leaks contradict universal isolation claim.", "Unsupported trust/procurement assurances can mislead customers; actual external certification status remains unknown."),
    ("002", "Forget endpoint claims successful anonymization while lead email remains", "149-185", "PARTIAL", "ASSUMPTION 2-4", "Real local authenticated POST /api/v1/compliance/gdpr/forget returned HTTP 200 and anonymization success; DB refresh retained synthetic subject email. Own-tenant row, real JWT and DB; no auth mock.", "Erasure completion scope is overstated; does not establish adjudicated GDPR violation or remove lawful-retention exceptions."),
]:
    finding({"id": f"V5-S8-{suffix}", "stage": 8, "title": title,
             "file_path": "apps/api/app/presentation/api/v1/compliance.py", "symbol_or_route": "/api/v1/compliance/security-status or /gdpr/forget",
             "line_range": lines, "status_label": label,
             "evidence": evidence + " Executed tests/audit/test_v5_compliance.py::ComplianceTruthTests.test_reproduces_hardcoded_compliance_claims_and_incomplete_forget (1 test, OK, 17.070s).",
             "customer_impact": impact, "severity": "P0", "confidence": "H", "recommended_action": "FIX", "effort_dev_days": effort,
             "dependencies": ["Stage 32 scoped approval", "Honest evidence-status contract", "Counsel-reviewed data inventory/retention scope"]})

finish(8, "docs/audit/v5/08_compliance_in_code.md", limitations=["Legal applicability/effective-clause reconciliation not signed off", "No global compliance certification", "Selected technical tests do not cover all send/retention paths"])
