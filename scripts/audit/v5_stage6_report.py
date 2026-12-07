"""Compile actual completed backend JUnit results; refuse an unfinished run."""
import csv
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter

from v5_ledger import finish
from v5_stage1 import OUT, csv_write


def redact(text):
    text = re.sub(r"AIza[0-9A-Za-z_-]{25,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}", "[REDACTED_KEY_SHAPE]", text)
    return re.sub(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "[REDACTED_JWT]", text)


def main():
    invocation = json.loads((OUT / "backend_suite_invocation.json").read_text(encoding="utf-8"))
    if "exit_code" not in invocation:
        raise SystemExit("Backend suite still running; no completion claim written")
    # Sanitize potential hardcoded test-token/key shapes before indexing results.
    for filename in ("backend_suite.log", "backend_suite.xml", "backend_supplemental.log", "backend_supplemental.xml"):
        path = OUT / filename
        if path.exists():
            path.write_text(redact(path.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
    tree = ET.parse(OUT / "backend_suite.xml")
    rows = []
    for case in tree.iter("testcase"):
        outcome = next((label for label in ("failure", "error", "skipped") if case.find(label) is not None), "passed")
        child = case.find(outcome)
        rows.append({"class": case.get("classname", ""), "name": case.get("name", ""), "seconds": case.get("time", "0"),
                     "outcome": outcome, "message": redact(child.get("message", ""))[:500] if child is not None else ""})
    csv_write("backend_test_results.csv", rows)
    counts = dict(Counter(row["outcome"] for row in rows))
    baseline_log = (OUT / "backend_suite.log").read_text(encoding="utf-8")
    pytest_summary = next((line for line in reversed(baseline_log.splitlines()) if " passed" in line and " in " in line), "See exact log")
    supplemental = None
    supplemental_path = OUT / "backend_supplemental_invocation.json"
    if supplemental_path.exists():
        candidate = json.loads(supplemental_path.read_text(encoding="utf-8"))
        if "exit_code" in candidate and (OUT / "backend_supplemental.xml").exists():
            sup_cases = list(ET.parse(OUT / "backend_supplemental.xml").iter("testcase"))
            supplemental = {"exit_code": candidate["exit_code"], "cases": len(sup_cases),
                            "failures": sum(case.find("failure") is not None for case in sup_cases),
                            "errors": sum(case.find("error") is not None for case in sup_cases),
                            "limitations": "locked python-docx added to temporary path, example templates copied, explicit NullPool override, fake Redis only for pause case"}
    index = list(csv.DictReader((OUT / "test_inventory.csv").open(encoding="utf-8")))
    coverage = []
    for domain, terms, invariant in [
        ("Tenant", ["tenant", "idor", "ownership"], "Authenticated A cannot read/write B across mounted routes and tasks"),
        ("Opt-out", ["opt_out", "consent", "stop"], "Queued sends recheck revocation before every provider attempt"),
        ("Matching", ["hard_filter", "recommendation", "matching"], "Rejected inventory never returns; unavailable FX blocks eligibility"),
        ("Slots", ["concurrency", "hold", "booking"], "Two simultaneous PostgreSQL slot/unit reservations have one winner"),
        ("Webhooks", ["webhook", "idempot"], "Forged/replayed/out-of-order receipts cannot duplicate or cross tenants"),
        ("Billing", ["billing", "payment", "entitlement"], "Authoritative catalog and tenant-bound signed billing events enforce limits"),
    ]:
        candidates = [r for r in index if any(term in (r["file_path"] + " " + r["test_name"]).lower() for term in terms)]
        coverage.append({"domain": domain, "required_invariant": invariant, "static_candidate_functions": len(candidates),
                         "verified_global_coverage": "UNKNOWN; names and suite passes do not prove every entry point",
                         "candidate_examples": ";".join(r["file_path"] + "::" + r["test_name"] for r in candidates[:5])})
    csv_write("critical_path_test_review.csv", coverage)
    summary = {"reported_cases": len(rows), "outcomes": counts, "exit_code": invocation["exit_code"],
               "duration_seconds": invocation["duration_seconds"], "timed_out": invocation["timed_out"],
               "static_functions": len(index), "mock_marker_functions": sum(r["mock_marker_present"] == "True" for r in index),
               "zero_assert_ast_functions": sum(r["assert_count"] == "0" for r in index),
               "exact_pytest_summary": pytest_summary, "supplemental": supplemental}
    (OUT / "test_reality_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    text = f"""# Stage 6 — Test reality

## Bottom line

- **Decision: test baseline ko actual scope ke saath preserve karein; a green suite cannot override the reproduced P0 routes.**
- Full backend invocation exit code **{invocation['exit_code']}**, timed out **{invocation['timed_out']}**, wall time **{invocation['duration_seconds']} seconds**.
- JUnit reports **{len(rows)} cases**: **{counts}**. Counts are from executed XML, not test-name estimates.
- Static AST inventory contains {len(index)} test functions; parametrization, skipped modules and collection semantics explain why functions and executed cases differ.
- Frontend unchanged source already passed 39 suites / 130 specs plus typecheck/lint/build in Stage 0. No second frontend run claimed.
- Five Stage 4 and five Stage 5 audit cases passed independently, including successful unsafe-behavior reproductions. These are separate from the tracked backend baseline.
- PostgreSQL-only/concurrency and live-provider proof remain limited by SQLite, unavailable Docker and no production/provider authorization.

## Exact command and isolation

`python scripts/audit/v5_full_suite.py` copied {invocation['copied_files']} tracked nonprivate files to an ephemeral source tree, excluded all env files and DB/key files, stripped inherited application configuration, installed a Python child-process network guard, and invoked pytest against the configured backend test paths. Actual pytest argv, Python version, HEAD and wall time are in `backend_suite_invocation.json`. The isolated tree was removed afterward; source application code is unchanged.

The runner uses four process workers (`--dist loadfile`) and 45-second per-test timeout. This is a safety boundary, not proof that the same tests pass under production dependencies, real Redis or PostgreSQL. Python is the available 3.14.6 Windows runtime; production lock header declares Python 3.11 Linux. Environment-sensitive failures must be triaged, not silently patched to pass. No cached production DB or provider credentials were used.

## Results and interpretation

`backend_test_results.csv` lists every reported case, outcome, duration and sanitized failure/skip message. `backend_suite.log` is the exact summary/trace evidence; `backend_suite.xml` contains case records. Key/JWT-shaped strings are redacted before indexing. JUnit root counts and the final pytest summary must be read together when collection errors occur. If the global runner timed out, results do not imply full completion.

No flaky-test verdict is made from one run. A failing case is a reproducible failure in this invocation, not automatically a customer runtime defect. A passing mocked provider test is not live integration proof.

Exact baseline pytest summary: `{pytest_summary}`.

### Failure triage and supplemental checks

Initial full baseline remains unchanged. Its five failures and one collection error separate as follows:

1. `test_master_document_parser_roundtrip` could not collect because installed environment lacked `docx`, although `requirements.lock.txt:70` pins `python-docx==1.2.0`. This is local dependency drift, not demonstrated parser failure. Locked package was installed only into a temporary audit dependency path for a focused retry.
2. Two `test_part33_unit.TestEnvironmentMatrix` failures came from the first harness excluding even `.env.example` contracts. Runner now copies nonprivate example templates while still excluding private env files and forcing an empty active `ENV_FILE`. These were harness-induced assertions, not missing original templates.
3. `test_a5_nullpool_test_isolation` expected a PostgreSQL/NullPool-style global engine while initial SQLite memory setup used StaticPool. Focused retry explicitly selects `DATABASE_USE_NULLPOOL=true`; this does not prove hosted connection budgets or PostgreSQL behavior.
4. `test_emergency_payment_pause` attempts a Redis write and ignores its false return when Redis is unavailable. The service explicitly fails closed on unavailable Redis in production/staging (`razorpay_service.py:122-148`), so the initial development/test-mode 201 response does not demonstrate a production pause bypass. Supplemental test uses an explicit in-memory Redis double for this existing case only, preserving provider simulation.
5. `test_gemini_key_is_not_placeholder` fails because real provider credentials are intentionally absent. No fake production-looking credential was inserted to turn this assertion green. Live-provider configuration remains unavailable/unverified.

Supplemental result (separate environment/scope): `{supplemental}`. Exact command, fixture overrides, logs and JUnit are `backend_supplemental_invocation.json`, `backend_supplemental.log`, `backend_supplemental.xml`. Never add these passing retry counts to the baseline or call the complete suite green. Application source was not changed to satisfy these tests.

## Assertion quality and critical paths

`critical_path_test_review.csv` records tenant, opt-out, hard matching, concurrency, webhook and billing invariants with static candidate counts and exact test names. Names are a discovery aid, not coverage measurement. {summary['mock_marker_functions']} functions contain a recognized mock/monkeypatch marker; {summary['zero_assert_ast_functions']} have no Python `assert` AST node. Neither count alone proves test weakness: helper assertions, unittest methods and raises contexts may be meaningful.

Concrete reviewed examples:

- `tests/test_tenant_isolation_security.py:35-47` returns a predetermined mocked list; `:74` raises its own 403. These cannot certify HTTP authorization.
- `tests/test_recommendation_engine.py:209-264` tests comparison with mocked DB results and no cross-tenant mounted request. Our real authenticated comparison test demonstrates the missing negative case.
- `tests/test_recommendation_engine.py:88` tests a hard-filter unit; it does not cover the old orchestrator's reintroduction of rejected results.
- `tests/test_part21_3_property_recommendation.py:44-67,482-538` covers a different/newer service. It cannot certify the conflicting legacy route's contract.
- `tests/test_calendar_router_tenant_boundary.py:38-68` includes real row-level object-scope checks; this is meaningful evidence for that selected calendar path, not all inventory/recommendation routes.
- `tests/test_master_billing_catalog_resolution.py:14-59` changes persisted plan versions and verifies effective catalog resolution without a provider. This is useful deterministic billing proof, not live gateway settlement.
- `tests/test_live_calendar_smoketest.py:189-205` uses a synthetic provider event ID; “live” in a filename is not live-provider evidence.

Zero-existing-test claims for entire critical domains would be false: candidate tests exist in all six. The demonstrated gap is **missing effective negative coverage for specific legacy/ownership/failure contracts**. PostgreSQL concurrency and cross-process idempotency remain not proven by this SQLite run. Add targeted before/after security and hard-filter tests, rather than a new superficial coverage percentage.

## Exit

Stage 6 baseline recorded with all observed failures/skips/limits. Stage 7 prioritizes customer-impacting defects and distinguishes production readiness from supervised pilot readiness; neither is certified by suite size.
"""
    (OUT / "06_test_reality.md").write_text(text, encoding="utf-8")
    finish(6, "docs/audit/v5/06_test_reality.md", limitations=["SQLite/Python 3.14 Windows baseline is not PostgreSQL/Python 3.11 Linux proof", "Single run cannot establish flakiness or exhaustive security coverage"])
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
