"""Generate a conservative feature matrix from actual mounted endpoint evidence.

No feature is promoted to TEST_VERIFIED from a test filename or generic suite pass.
"""
import ast
import csv
import json
import re
from collections import Counter

from v5_ledger import finish
from v5_stage1 import OUT, ROOT, csv_write

# Domain | distinct capability | endpoint function regex | buyer job | provider
SPEC = """CRM|Lead list|get_leads|Find overdue leads|none
CRM|Lead capture|create_new_lead|Record a new buyer inquiry|none
CRM|Lead update|update_lead|Correct buyer requirements|none
CRM|Lead soft deletion|delete_lead|Remove an obsolete inquiry|none
CRM|Pipeline stage|patch_lead_stage|Keep opportunity progress current|none
CRM|Lead notes|create_lead_note|Preserve handoff context|none
CRM|Customer 360|get_customer_360|Understand the full buyer journey|none
CRM|Agent assignment|reassign_lead|Assign an accountable owner|none
Ingestion|Unified ingestion|submit_lead|Capture incoming inquiries once|channel dependent
Ingestion|Connector webhook|receive_webhook_lead|Receive authorized portal leads|portal contract
Ingestion|File import|import_lead_file|Import lead spreadsheets|none
Ingestion|Import batches|list_import_batches|Reconcile import totals|none
Ingestion|Failed intake review|list_dlq_failed_items|Recover rejected input safely|none
Ingestion|Import preview|preview_csv_import_endpoint|See field errors before commit|none
Ingestion|Import commit|commit_csv_import_endpoint|Commit reviewed rows exactly once|none
Identity|Identity resolution|resolve_lead$|Connect duplicate inquiries|none
Identity|Manual merge|manual_merge$|Resolve ambiguous duplicate buyers|none
Identity|Undo merge|undo_merge$|Reverse a mistaken identity merge|none
Identity|Merge preview|simulate_merge$|Review records before merging|none
Identity|Review queue|get_review_queue$|Avoid incorrect automatic merges|none
Scoring|Lead score|score_lead$|Prioritize by declared business rules|none
Scoring|Rule administration|create_scoring_rule$|Control scoring criteria|none
AI|Inbound assistant|process_inbound_message$|Extract buyer intent with human fallback|LLM
AI|Human escalation|force_session_escalation$|Take over a stalled conversation|none
AI|Human reply|human_agent_reply$|Respond personally after takeover|channel provider
AI|Prompt versions|create_prompt_version$|Control prompt changes|LLM
AI|Usage visibility|get_llm_usage$|Understand model consumption|LLM
Buyer|Requirement profile|get_customer_requirement_profile$|Maintain explicit budget and needs|none
Buyer|Requirements update|update_customer_requirements$|Correct extracted preferences|none
Inventory|Project create|create_project$|Record authorized project inventory|none
Inventory|Unit create|create_unit$|Maintain unit-level availability|none
Inventory|Unit transition|transition_unit_status$|Prevent pitching sold units|none
Inventory|Availability snapshot|get_availability_snapshot$|See current unit status|none
Inventory|Price book create|create_price_book$|Manage authorized price versions|none
Inventory|Price book publish|publish_price_book$|Publish reviewed prices|none
Inventory|Truth lookup|get_property_truth_endpoint$|Inspect source and freshness|inventory source
Inventory|Availability verification|check_property_availability_endpoint$|Check before making availability claims|inventory source
Matching|Legacy recommendations|generate_recommendations_endpoint$|Find properties for a buyer|none
Matching|Recommendation simulation|simulate_recommendation_endpoint$|Explain budget tradeoffs|none
Matching|Recommendation refresh|refresh_recommendation_endpoint$|Recheck inventory before reuse|inventory source
Matching|Property comparison|compare_properties_endpoint$|Compare eligible options|none
Matching|Reverse matching|matching_leads|Find eligible buyers for a listing|none
Messaging|Webhook handshake|verify_webhook_handshake$|Authenticate provider setup|Meta
Messaging|Inbound receipt|inbound_webhook|Reconcile delivery and incoming replies|messaging provider
Messaging|Outbound send|send_message$|Send an approved eligible message|messaging provider
Messaging|Draft reply|generate_draft_reply$|Review grounded suggested wording|LLM
Messaging|Approve reply|approve_draft_reply$|Authorize the final message|messaging provider
Messaging|Sales action preview|preview_sales_action_endpoint$|Review a proposed next action|none
Messaging|Sales action approval|approve_sales_action_endpoint$|Control outbound execution|none
Messaging|Sales action execution|execute_sales_action_endpoint$|Execute one authorized action|messaging provider
Messaging|Cancel action|cancel_sales_action_endpoint$|Stop queued outreach|none
Followup|Followup pause|pause_follow_up_endpoint$|Respect takeover or buyer requests|none
Followup|Followup resume|resume_follow_up_endpoint$|Resume only eligible contact|messaging provider
Autonomy|Automation state|get_automation_state$|Inspect automation status|none
Autonomy|Automation pause|pause_automation$|Stop automation immediately|none
Autonomy|Human takeover|force_broker_takeover$|Return control to an agent|none
Autonomy|Approve pending action|approve_pending_action$|Approve a bounded proposed action|none
Autonomy|Reject pending action|reject_pending_action$|Block an unsuitable action|none
Autonomy|Dead letter review|list_dead_letters$|Investigate stuck automation|none
Calendar|Site visit create|create_site_visit$|Book an accountable visit|calendar optional
Calendar|Visit status|update_site_visit_status$|Track visit progression|none
Calendar|Visit outcome|record_site_visit_outcome$|Record evidence of attendance|none
Calendar|Buyer confirmation|confirm_appointment$|Obtain independent buyer confirmation|none
Deals|Offer submission|submit_offer$|Record a negotiated offer|none
Deals|Offer response|respond_to_offer$|Preserve approval or rejection|none
Deals|Reservation|create_reservation$|Hold an available unit safely|none
Deals|Booking approval|request_booking_approval$|Separate request from confirmed booking|none
Deals|Booking confirmation|approve_and_confirm_booking$|Verify a booking before reporting it|none
Revenue|Commission record|record_commission$|Record earned commission separately|none
Revenue|Commission settlement|settle_commission$|Reconcile collected brokerage|payment evidence
Revenue|Commission dispute|dispute_commission$|Resolve disputed attribution|none
Revenue|Commission reversal|reverse_settlement$|Reverse an invalid settlement|none
Revenue|Funnel summary|get_funnel_summary$|See conversion denominators|none
Revenue|Leakage report|get_leakage_report$|Inspect at-risk pipeline estimates|none
Revenue|Outcome summary|get_outcome_summary$|Separate verified outcomes|none
Revenue|Action queue|get_action_queue_endpoint$|Choose the next supervised task|none
Billing|Plan catalog|list_plans|See authoritative prices|payment gateway
Billing|Subscription create|create_subscription|Purchase a permitted plan|Razorpay
Billing|Billing webhook|razorpay_webhook|Reconcile signed payment events|Razorpay
Security|Account login|login$|Authenticate an authorized agent|none
Security|Logout revocation|logout$|Revoke a session immediately|Redis in production
Security|API key rotation|rotate_api_key$|Rotate integration access safely|none
Security|Audit search|search_audit_logs$|Explain a sensitive action|none
Security|Governed export|request_governed_export$|Export only authorized customer records|storage
Security|Account deletion|delete_account_me$|Request scoped account removal|none
Security|Backup listing|list_backups$|Inspect recovery evidence|storage
Security|File scan|scan_file_upload$|Reject unsafe uploads|ClamAV optional
Global|Market settings|list_markets|Configure a supported jurisdiction|none
Onboarding|Activation|get_tenant_activation_endpoint$|See real activation blockers|none
Onboarding|Team invitation|invite_team_member_endpoint$|Assign staff access|email
Observability|Readiness|readiness_check$|See dependency failure honestly|PostgreSQL and Redis
Observability|Incidents|list_incidents$|Investigate service interruptions|none
Observability|Metrics|export_prometheus_metrics$|Observe reliability and performance|none"""


def tests_index():
    result = []
    for path in sorted((ROOT / "apps/api").rglob("test_*.py")):
        if any(x in path.parts for x in (".venv", "node_modules", "scratch", "__pycache__")):
            continue
        try:
            content = path.read_text(encoding="utf-8-sig")
            tree = ast.parse(content)
        except (OSError, SyntaxError, UnicodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                segment = ast.get_source_segment(content, node) or ""
                result.append({"file_path": path.relative_to(ROOT).as_posix(), "test_name": node.name, "line": node.lineno,
                               "mock_marker_present": bool(re.search(r"AsyncMock|MagicMock|monkeypatch|patch\(", segment)),
                               "assert_count": sum(isinstance(x, ast.Assert) for x in ast.walk(node)),
                               "status_label": "UNKNOWN: not executed by this inventory"})
    csv_write("test_inventory.csv", result)
    return result


def main():
    routes = list(csv.DictReader((OUT / "route_inventory.csv").open(encoding="utf-8")))
    screens = list(csv.DictReader((OUT / "ui_screen_inventory.csv").open(encoding="utf-8")))
    tests = tests_index()
    features = []
    for number, spec in enumerate(SPEC.splitlines(), 1):
        domain, feature, pattern, job, provider = spec.split("|")
        hits = [r for r in routes if re.search(pattern, r["function"], re.IGNORECASE) and "/v1/v1/" not in r["path"]]
        files = sorted({r["file_path"] for r in hits})
        models = set()
        for filename in files:
            if filename == "UNKNOWN":
                continue
            tree = ast.parse((ROOT / filename).read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("app.models"):
                    models.add(f"{node.module}:" + ",".join(n.name for n in node.names))
        module_tokens = {r["module"].split(".")[2] for r in hits if len(r["module"].split(".")) > 2}
        candidate_tests = [t for t in tests if any(token in t["file_path"] for token in module_tokens)][:8]
        candidate_ui = [s["route"] for s in screens if domain.lower() in s["route"].lower()]
        features.append({"id": f"FEATURE-{number:03}", "Domain": domain, "Feature": feature, "User job": job,
                         "Frontend route": "CANDIDATES: " + ";".join(candidate_ui) if candidate_ui else "UNKNOWN binding",
                         "Backend endpoint": ";".join(sorted({r["method"] + " " + r["path"] for r in hits})) or "UNKNOWN: no function-name match; not proof of absence",
                         "DB models/migration": ";".join(sorted(models)) or "UNKNOWN; inspect delegated service",
                         "Celery task": "UNKNOWN per-feature linkage; see celery_tasks.csv",
                         "External provider": provider, "Provider active?": "UNKNOWN; no provider calls" if provider != "none" else "not required by scoped endpoint",
                         "RBAC/tenant enforced?": "UNKNOWN runtime; dependency candidates in route_inventory.csv",
                         "Tests (file::name, mocks?)": ";".join(f"CANDIDATE {t['file_path']}::{t['test_name']} mock_marker={t['mock_marker_present']}" for t in candidate_tests) or "UNKNOWN",
                         "Status label": "CODE_IMPLEMENTED" if hits else "UNKNOWN",
                         "Commercial relevance": f"{job}; useful only if full transaction and evidence chain passes",
                         "Duplicated where?": "recommendation/property_recommendation" if domain == "Matching" else "UNKNOWN; see Stage 1",
                         "Action": "IMPROVE" if hits else "DEFER",
                         "Acceptance test": f"Given authorized tenant A and a conflicting tenant B record, when a user attempts to {job.lower()}, then verify permitted state change and receipt, reject B access, and show a recoverable error on failure.",
                         "source_evidence": ";".join(f"{r['file_path']}:{r['line']}::{r['function']}" for r in hits),
                         "exists": "mounted function" if hits else "UNKNOWN", "reachable_in_UI": "UNKNOWN", "API_wired": bool(hits),
                         "DB_functional": "UNKNOWN", "needs_provider": provider != "none", "provider_active": "UNKNOWN",
                         "failure_handling": "UNKNOWN until Stage 3/4", "permissions_runtime": "UNKNOWN", "meaningful_tests": "UNKNOWN until assertion review",
                         "live_verified": False, "would_customers_notice": job, "commercially_relevant": "INFERRED", "duplicated": "UNKNOWN",
                         "retain_fix_merge_remove_defer": "verify then improve existing implementation" if hits else "investigate before build"})
    csv_write("feature_truth_matrix.csv", features)
    summary = Counter(row["Status label"] for row in features)
    text = f"""# Stage 2 — Feature truth matrix

## Bottom line

- **Decision: capability count ko commercial readiness se separate rakhein.**
- {len(features)} buyer-job rows mapped against fresh effective route inventory.
- Status totals: {dict(summary)}. `CODE_IMPLEMENTED` means mounted endpoint source only; service correctness, DB durability and usable UI are unproven.
- No row is `TEST_VERIFIED` merely because a nearby test exists or Stage 0 frontend tests passed.
- {len(tests)} test functions statically inventoried; each has source line, assert count and mock-marker signal. A marker is not an assertion-quality verdict.
- Matching/availability/cash distinctions need Stage 3/4 tracing before a paid pilot recommendation.

## Reproduction and scope

`python scripts/audit/v5_stage2.py` creates the full prescribed `feature_truth_matrix.csv` plus `test_inventory.csv`. It reads actual source AST for model imports and test functions; it does not execute application tests or call providers.

Every row answers the 14 requested questions separately. Unknowns are deliberately retained: route-name matches establish a wired function, not a complete feature. Missing matches are `UNKNOWN`, never automatically `MISSING`. Frontend paths and test names are explicitly **candidates**; their bindings/assertions require inspection. Common endpoint names such as `send_message` may map multiple domain contracts and must be disambiguated before implementation.

## Commercial interpretation

Keep existing lead intake, tenant identities, inventory, action review and visit/commission ledgers where they pass scoped regressions. Do not expose all available routes as the MVP. Feature counts cannot prove customer adoption, a reason to switch, reliable delivery or willingness to pay.

Priority user jobs: import and reconcile a permitted inquiry; verify identity without accidental merging; retain explicit hard budget/location constraints; review one eligible action; stop immediately on reply/opt-out; book and independently evidence attendance; reconcile actual collected commission. These are `INFERRED` product priorities pending buyer research.

Schema evidence is conservative: direct model imports are recorded; models delegated through services and individual migration/table mapping remain `UNKNOWN` rather than inferred from similar names. Worker linkage and provider activation remain `UNKNOWN` per row. Stage 1 inventories support follow-up tracing.

## Exit

Stage 2 source matrix delivered with explicit uncertainty. Stage 3 now traces the linked journey and six failure cases. The earlier audit's 90.3% test-verified score is not carried forward.
"""
    (OUT / "02_feature_truth_matrix.md").write_text(text, encoding="utf-8")
    finish(2, "docs/audit/v5/02_feature_truth_matrix.md", limitations=["Per-feature runtime, UI binding and test assertion quality require subsequent tracing"])
    print(json.dumps({"features": len(features), "status_totals": dict(summary), "test_functions": len(tests)}))


if __name__ == "__main__":
    main()
