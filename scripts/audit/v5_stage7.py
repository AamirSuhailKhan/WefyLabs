"""Compile prioritized customer-impact backlog after the test baseline is recorded."""
import json

from v5_backlog_data import tasks
from v5_ledger import finish
from v5_stage1 import OUT, csv_write


def main():
    progress = json.loads((OUT / "progress.json").read_text(encoding="utf-8"))
    if progress.get("6", {}).get("status") == "IN_PROGRESS":
        raise SystemExit("Stage 6 is still running; Stage 7 cannot be marked complete")
    rows = tasks()
    for row in rows:
        row["gap_class"] = ("REPAIR" if row["status_label"] == "BROKEN" else "VERIFY/ACTIVATE" if row["status_label"] == "UNKNOWN"
                            else "HIDE/DE-SCOPE" if row["recommended_action"] == "HIDE" else "CONSOLIDATE" if row["recommended_action"] == "MERGE" else "VERIFY/ACTIVATE")
    csv_write("tech_debt_register.csv", rows)
    (OUT / "issue_catalog.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    engineering = "\n".join(f"{i}. **{r['id']} [{r['severity']}, {r['status_label']}] {r['title']}** — `{r['code_path']}`. {r['gap_class']}; {r['effort_dev_days_low']}–{r['effort_dev_days_high']} assumed dev-days. Acceptance: {r['acceptance_test']}" for i, r in enumerate(rows, 1))
    customer = "\n".join(f"| {i} | {r['id']} | {r['title']} | {r['gap_class']} | {r['status_label']} | {r['effort_dev_days_low']}–{r['effort_dev_days_high']} |" for i, r in enumerate(rows[:20], 1))
    text = f"""# Stage 7 — Gap register aur technical debt

## Bottom line

- **Production readiness: NOT READY. Supervised 14-day paid-pilot readiness: NOT READY.**
- Confirmed tenant read/write defects and hard-matching/currency defects take priority over features or branding.
- Top 30 engineering work items below include both reproduced defects and explicit verification gaps; they are not 30 proven vulnerabilities.
- Top 20 customer-impact priorities reuse those contracts and retain evidence status. No customer interviews or financial losses observed.
- Every effort estimate is an **ASSUMPTION**, depends on shared canonical contracts and review, and is not a promised schedule.
- Safe implementation remains scoped Stage 32 approval. No application changes, outbound calls or production actions authorized by this backlog.

## Priority, dependencies and readiness gates

Prioritize confidentiality/integrity and truthful eligibility first: ISSUE-001/002 tenant boundaries; ISSUE-003–007 hard constraints, FX and confidence/estimate semantics. ISSUE-008–012 are high-risk verification work, not demonstrated exploits. Resolve conflicting router selection before declaring all aliases safe. Passing tests of the newer engine do not protect legacy endpoints.

For a supervised pilot, require: confirmed P0 fixes with failing-before/passing-after tests; scoped import and access review; one usable four-screen workflow; honest outcome evidence; approved channel or explicit no-send mode; effective consent/retention terms; rollback/export and support owner; safe full baseline with triaged failures. Production additionally needs PostgreSQL bootstrap/race proof, Redis/task/retry/receipt verification, backup restore, dependency exposure review and incident/secret management. Docker and live-provider limitations must not be hidden behind SQLite/mocked test success.

## Top 30 engineering tasks

All task paths were checked to exist. `tech_debt_register.csv` and `issue_catalog.json` add effort ranges, acceptance, owner proposal, dependencies and cash-cost unknowns. Source and exact line/test evidence for reproduced findings remain in Stages 4/5 and the append-only finding register. Unknown tasks ask for specific verification before implementation; they do not assert a vulnerability merely from a missing keyword.

{engineering}

## Top 20 customer-impact priorities

These are impact hypotheses derived from the engineering evidence, not reported customer complaints. Actual lost money, complaint frequency and willingness to pay remain `UNKNOWN` until interviews/authorized observations. Acceptance tests in the engineering list define how each priority exits.

| Rank | Task | Customer-impact gap | Class | Evidence status | Assumed dev-days |
|---|---|---|---|---|---|
{customer}

## What to hide or defer

Keep unsupported Microsoft calendar provider unavailable; hide uncalibrated confidence/ROI/no-show claims; defer full CRM replacement, autonomous cold calls, global payment promises and simultaneous country launches. Do not mass-delete apparently dead modules: static reachability is not a safe removal proof. Preserve working imports, tenant-scoped service methods, signed receipts, deterministic catalog tests and supported Google failure semantics.

## Commercial implication

More code does not solve a reason-to-switch problem. The current safe next deliverable is a narrow, supervised workflow whose tenant boundaries, inventory truth and outcome receipts can be independently checked. Stage 9 onward must test whether a buyer will pay for that job; code volume and an earlier executive memo are not willingness-to-pay evidence.
"""
    (OUT / "07_gap_register_and_tech_debt.md").write_text(text, encoding="utf-8")
    finish(7, "docs/audit/v5/07_gap_register_and_tech_debt.md", limitations=["Effort/customer economics are unvalidated assumptions", "Verification tasks are not proven defects"])
    print("Stage 7: 30 engineering items and 20 customer-impact priorities recorded")


if __name__ == "__main__":
    main()
