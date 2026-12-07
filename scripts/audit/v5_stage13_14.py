"""Sequential planning stages, built from the fresh issue evidence."""
from v5_backlog_data import tasks
from v5_reports import report, table, write


def backlog():
    rows = tasks()
    extras = [
        ('ISSUE-031', 'Remove hardcoded certification and strict-RLS assertions', 'apps/api/app/presentation/api/v1/compliance.py', 'GET security-status cannot assert SOC2/ISO certification or strict RLS without current auditable evidence; unavailable evidence is UNKNOWN; preserve authorized health information.'),
        ('ISSUE-032', 'Return honest erasure status and implement approved deletion scope', 'apps/api/app/presentation/api/v1/compliance.py', 'Forget request never reports completed anonymization while email and linked in-scope identifiers remain; scope, legal hold, downstream status and incomplete reasons are explicit; tenant boundaries tested.'),
    ]
    for issue, title, path, acceptance in extras:
        row = dict(rows[0])
        row.update(id=issue, title=title, code_path=path, acceptance_test=acceptance,
                   effort_dev_days_low=1, effort_dev_days_high=3,
                   customer_impact='Prevent misleading customer trust/privacy response')
        row['status_label'] = 'PARTIAL' if issue == 'ISSUE-032' else 'BROKEN'
        row['effort_dev_days_low'], row['effort_dev_days_high'] = (2, 4) if issue == 'ISSUE-032' else (0.5, 1)
        rows.append(row)
    # Stable IDs never renumbered. Lower-priority hygiene is retained as secondary.
    top = [r for r in rows if r['id'] not in {'ISSUE-025', 'ISSUE-027'}]
    top.sort(key=lambda r: (r['severity'], r['status_label'] != 'BROKEN', r['id']))
    table('top30_issues_final.csv', top)
    table('secondary_issues.csv', [r for r in rows if r not in top])
    issues = ['# GitHub-ready issues — proposed, not created remotely',
              'Evidence: fresh stages 4, 5 and 8. BROKEN means reproduced only within each recorded test scope. UNKNOWN tasks require reproduction first. All effort/cash estimates are assumptions. Stage 32 approval required.']
    for r in top:
        issues.append(f"## {r['id']} — {r['title']}\nLabels: {r['severity']}, {r['recommended_action'].lower()}, evidence:{r['status_label']}\n\nProblem/customer value: {r['customer_impact']}.\n\nTarget: `{r['code_path']}`. Owner: engineering, proposed. Effort: {r['effort_dev_days_low']}–{r['effort_dev_days_high']} dev-days, assumed. Dependencies: {r['dependencies']}.\n\nAcceptance: {r['acceptance_test']}\n\nFailure behavior: reject/withhold the unsafe action or misleading claim; return an explicit reason without leaking foreign data. Verify authorized positive control, denied negative control, no partial side effects and regression behavior. Rollback: revert the scoped change after reviewing compatibility; no migration or external effect is authorized here.")
    write('github_issues.md', '\n\n'.join(issues))
    return top


def main():
    top = backlog()
    horizons = [
        ('7 days', 'Contain stop-ship risks', '001,002,031,032', 'Disable affected exposure pending approved fixes; reproduce and verify tenant/trust responses', 'No pilot with unresolved tenant leakage or false privacy completion'),
        ('30 days', 'Correct property and send truth', '003–007;011', 'Empty means no match; supported dated FX; honest confidence; STOP race coverage', 'No outbound pilot before exact send-path/consent tests'),
        ('60 days', 'Single supervised workflow', '012,018,019,024', 'Execution-time inventory checks, canonical suppression, receipt binding, durable cost reservation', 'No unlimited or autonomous sends'),
        ('90 days', 'Prove one paid operational outcome', '014,015,028,030', 'PG bootstrap/races; reversible import; four real screens; paid supervised trial', 'No scale on a statistically weak visit anecdote'),
        ('180 days', 'Renew or stop', '017,020,021,029', 'Cash-state reconciliation, contract-aware billing, entitlement and deletion checks', 'Require three renewals, positive contribution and repeat workflow'),
        ('365 days', 'Conditional repeatability', '013,022,023,026', 'One canonical contract, verified egress/upload boundaries and owner-led credential triage', 'Second country only after local rights, economics and support gates'),
    ]
    rows = []
    for horizon, objective, ids, acceptance, gate in horizons:
        rows.append({'horizon': horizon, 'objective': objective, 'task_bundle': ids,
                     'why_now': 'Security/correctness precedes paid learning; later work conditional',
                     'customer_value': acceptance, 'existing_code': 'See stable issue IDs in github_issues.md',
                     'mode': 'REPAIR/ACTIVATE before BUILD', 'dev_days': 'See issue ranges; capacity-constrained, not a deadline promise',
                     'dependencies': 'Prior gate; scoped approval; 1–2 engineers; buyer availability',
                     'cash_cost': 'UNKNOWN; reserve legal/provider/test infrastructure separately',
                     'acceptance_test': acceptance, 'metric': 'Zero known stop-ship exposures; paid renewal and verified outcome',
                     'owner': 'Engineering + founder (proposed)', 'hard_exit_gate': gate})
    table('roadmap.csv', rows)
    schedule = '\n'.join(f"|{r['horizon']}|{r['objective']}|{r['task_bundle']}|{r['hard_exit_gate']}|" for r in rows)
    report(13, '13_roadmap_and_issues.md', f'''# Narrow before expanding — proposed roadmap

**Nateeja:** customer-facing release abhi blocked hai. Confirmed tenant bugs aur misleading trust/privacy responses pehle; next workflow ek supervised visit-recovery companion hai. Yeh implementation ya committed delivery date nahin hai.

Fresh Stage 8 findings add stable ISSUE-031/032. The final top 30 retain IDs and move ISSUE-025/027 into the secondary list; dependency hygiene remains required before release. Full issue contracts: [github_issues.md](github_issues.md), [top30](top30_issues_final.csv), [secondary](secondary_issues.csv), [roadmap detail](roadmap.csv). {len(top)} prioritized tasks include both proven defects and verification tasks; UNKNOWN is not a defect count.

|Horizon|Objective|Stable issue bundle|Hard exit gate|
|---|---|---|---|
{schedule}

## Capacity and ordering

Each horizon is an objective window, not one oversized sprint. Maximum four engineering tasks per two-week sprint: choose from the current horizon only after dependencies and scope are reviewed. Initial sprint: 001,002,031,032; second: 003,004,005,006; third: 007,011,018,019; fourth: 012,014,015,024. Remaining issues scheduled by evidence, not feature count. At 1 engineer assume 6–8 effective dev-days per fortnight; 2 engineers 12–16, both ASSUMPTION after support/review. Add legal/buyer/provider waiting time separately. The complete backlog exceeds the first month; never equate summed estimates to elapsed calendar time.

P0 exposure stays dark until corrected. Hide simulated Microsoft capability, unsupported confidence/ROI, certification assertions, non-wedge autonomous modes, speculative revenue and unrelated dashboards. Keep debug/sample states labelled and restricted. Retain working authorized CRM records and export access while choosing the smallest supported route contract.

DO NOT BUILD now: worldwide portal scraping (rights unknown), autonomous voice (risk/cost unproven), another general CRM engine (three generations already), native global apps (no adoption evidence), investor forecasting (no cash/causal truth), AI scoring of protected traits (fairness/privacy), exchange or inventory network (no authoritative partners), service mesh/multi-region (no load evidence), closing guarantees (no attribution), broad replacement migrations (no parity proof).

## Onboarding contract

Account → org → agent import → lead import → mapping/dry-run → quality/consent validation → scoped permissions → first queue → first approved action → receipt → independent visit evidence. Ideal 15 minutes is a synthetic task target after prerequisites; realistic proposed 2–5 hours internal setup plus buyer data cleanup, and external provider/template approvals with UNKNOWN duration. Zero provider activation promise before approved account/credentials/template and jurisdiction checks. CSV fallback remains read-only/shadow when send permissions are absent. IMPORTED is never equivalent to CONTACTABLE.

Owner: founder obtains permission, budget and observation access; engineer owns scope/test/rollback; qualified counsel signs applicable policies; coordinator verifies attendance independently. Actual people, cash budget and provider lead times remain UNKNOWN.
''', ['Estimates and schedule are proposed; no application changes or issue creation', 'Buyer/provider/legal dependencies unverified'])

    questions = [
        'Walk me through the most recent 100 leads, including how you counted them.',
        'What happened to the last lead that did not receive a response?',
        'How did you verify the last buyer phone number?',
        'Show the last duplicate and how ownership was decided.',
        'How was the last visit booked and confirmed?',
        'What evidence records whether that buyer actually attended?',
        'What happened after the most recent missed visit?',
        'Who checked the last quoted unit and price, and when?',
        'Show the last availability mismatch and its consequence.',
        'What does your team use each day, including personal messaging?',
        'Which task did the current CRM handle well yesterday?',
        'Which recent task required another spreadsheet or person?',
        'What did you actually pay for software, messages and coordination last month?',
        'Who approved that purchase and what evidence was required?',
        'Tell me about the last tool you cancelled or renewed.',
        'What failed during your last migration or onboarding?',
        'What would prevent sharing a permissioned anonymized cohort?',
        'Which records must remain in your current CRM and why?',
        'What operational change is already funded this quarter?',
        'After reviewing a fixed scope and cap, who could approve or reject a paid pilot, and on what terms?',
    ]
    hostile = [
        ('Expensive problem?', 'UNTESTED: lost attendance and coordinator time need logged frequency/cost, not property prices.'),
        ('Dissatisfied with alternatives?', 'Sparse CUSTOMER_REPORTED setup/support grievances; no buyer-specific rejection of Sell.Do/Zoho demonstrated.'),
        ('Observable advantage?', 'None measured. Same-input supervised recovery with verified attendance is the proposed test.'),
        ('Incumbents copy?', 'Yes, plausible within 90 days. Prompts and dashboards offer no defensibility.'),
        ('AI necessary?', 'No for eligibility, reminders, consent, booking or evidence math; optional drafting only.'),
        ('Right beachhead?', 'India 10–50-agent CP brokerage is provisional code-fit, not validated demand or founder access.'),
        ('Sustainable costs?', 'Stage 12 shows support/volume-sensitive scenarios; actual COGS unknown.'),
        ('Onboarding?', 'High risk: dirty data, permissions and provider approvals; 15 minutes only a synthetic target.'),
        ('Portal access?', 'Not obtained. Permissioned CSV narrows claims and avoids dependence.'),
        ('Fresh inventory?', 'Not achievable by inference. Need an authorized owner/feed and timestamp.'),
        ('Incremental outcome?', 'Not measured; eligible cohort denominator and independent attendance required.'),
        ('14 days enough?', 'Enough to observe activation/errors; usually insufficient for bookings, cash or powered lift.'),
        ('Founder involvement?', 'UNKNOWN; log hours and cap support before repeatable sales.'),
        ('Renewal?', 'UNKNOWN; require real paid renewal, not intent.'),
        ('Margin?', 'UNKNOWN actual; account support and retries can dominate AI.'),
        ('Compliance?', 'Release gate with country/channel/provider-specific permission; not a badge.'),
        ('Six-month killer?', 'No deposits/renewals, tenant incident, no data rights, or negative contribution.'),
        ('Remove first?', 'Unsupported confidence/revenue/certification and simulated confirmations.'),
        ('Improve first?', 'Tenant isolation and honest inventory/send/evidence semantics.'),
        ('Experienced founder?', 'Sell one permissioned supervised workflow and test renewal before more platform scope.'),
    ]
    pitch_items = [
        ('one-liner', 'SAFE TODAY', 'We are testing a supervised workflow for following up missed property visits.'),
        ('one-liner', 'SAFE TODAY', 'Our pilot proposal focuses on attendance evidence, not predicted property revenue.'),
        ('one-liner', 'SAFE AFTER VERIFIED INTEGRATION', 'Review follow-ups alongside your existing CRM.'),
        ('one-liner', 'SAFE AFTER VERIFIED INTEGRATION', 'See verified provider receipts for approved messages.'),
        ('one-liner', 'SAFE AFTER VERIFIED INTEGRATION', 'Check inventory provenance before approving a property message.'),
        ('one-liner', 'SAFE AFTER PILOTS', 'Compare attended visits in eligible treatment and holdout cohorts.'),
        ('one-liner', 'SAFE AFTER PILOTS', 'Measure coordinator time with and without the workflow.'),
        ('one-liner', 'ASPIRATIONAL', 'Build a reliable evidence trail from lead to collected brokerage.'),
        ('one-liner', 'DO NOT USE', 'Guaranteed conversions with zero missed leads.'),
        ('one-liner', 'DO NOT USE', "The world's first real-estate AI platform."),
        ('headline', 'SAFE TODAY', 'A focused pilot for supervised property-visit follow-up'),
        ('headline', 'SAFE AFTER VERIFIED INTEGRATION', 'Review the next action with its evidence'),
        ('headline', 'SAFE AFTER VERIFIED INTEGRATION', 'Keep your CRM. Test one workflow.'),
        ('headline', 'SAFE AFTER PILOTS', 'Operational results you can inspect'),
        ('headline', 'ASPIRATIONAL', 'A trustworthy record of every approved sales action'),
        ('investor', 'SAFE TODAY', 'We have substantial CRM code and documented release blockers; paid workflow demand remains unverified.'),
        ('investor', 'SAFE AFTER PILOTS', 'We test a companion wedge before full replacement.'),
        ('investor', 'ASPIRATIONAL', 'Permissioned workflow evidence could support a repeatable vertical business.'),
        ('owner', 'SAFE TODAY', 'Let us inspect where visit follow-up breaks in your current process.'),
        ('owner', 'SAFE AFTER VERIFIED INTEGRATION', 'Your team approves every outgoing action in the pilot.'),
        ('owner', 'SAFE AFTER PILOTS', 'Renew only against agreed operational evidence and support cost.'),
        ('developer', 'SAFE TODAY', 'We need your authorized unit-status and price evidence before any availability claim.'),
        ('developer', 'SAFE AFTER VERIFIED INTEGRATION', 'Expired inventory is withheld until reviewed.'),
        ('developer', 'ASPIRATIONAL', 'Reconcile partner claims against permissioned versioned inventory.'),
    ]
    copy = '\n'.join(f'- **{kind}; {tag}:** {line}' for kind, tag, line in pitch_items)
    qa = '\n'.join(f'|{q}|{a}|' for q, a in hostile)
    interview = '\n'.join(f'{i}. {q}' for i, q in enumerate(questions, 1))
    report(14, '14_redteam_and_founder_decision.md', f'''# PROVISIONAL NARROW — evidence before platform

**Nateeja:** paid demand prove nahin hui. Tenant/correctness fixes ke bina pilot bhi release nahin karna. Strongest case against: incumbents already own data, habits, integrations and trust; WefyLabs has reproduced correctness/privacy failures and no observed paid outcome. Strongest case for: existing lead/inventory/communication/calendar assets may support a small supervised workflow without replacing a CRM. That is a hypothesis, not a moat.

|Hostile question|Evidence-bound answer|
|---|---|
{qa}

H1 buyer pain and H5 paid demand: UNTESTABLE-WITHOUT-CUSTOMERS. H2 usable assets, H3 reliability gap, H4 bounded companion feasibility: PARTIALLY SUPPORTED by fresh code/tests only. No measured competitor quality advantage.

## Three next-week falsification tests — proposals, not conducted

1. Permissioned observation: recruit 5 budget owners, inspect at least 100 recent eligible lead records each where rights permit. Pass discovery gate only if 3/5 show at least 10 documented unworked/missed-visit cases and can quantify current handling; fail if fewer than 2 or records contradict claims. In-between: insufficient evidence, no build expansion.
2. Fixed offer: make 3 qualified written offers at INR4,999 for 14 days, capped at 200 eligible leads/3 users, shadow by default, approved channel costs specified, no outcome guarantee. Pass WTP gate at 2 actual paid deposits with consented data access; fail at 0/3 after a documented decision cycle. One deposit = inconclusive, not validation.
3. Workflow/time test: 5 coordinators each do 10 randomized identical synthetic cases using current stack and proposed supervised workflow. Pass task gate at >=90% correct completion, zero unsafe/unauthorized actions, median handling time <=80% of baseline, and <=2 support hours/account/week after setup. Fail on any unsafe send or <70% success. Prototype tests cannot prove real visit uplift.

Numeric thresholds are founder decision rules, ASSUMPTION; not statistical significance or market probabilities. Pause after security incident/no permissions. Pivot workflow if paid users prefer a different repeated job. Stop scope expansion if no two deposits after two well-documented offer iterations or no three paid renewals within six months.

## Unbiased buyer script (20 questions)

{interview}

Observation: with explicit permission, compare CRM timestamps, message receipts, visit register, unit-owner confirmation and invoices; record discrepancies without copying unnecessary PII. Never use a buyer's verbal claim as attendance/cash proof. Record current-tool strengths and reasons to refuse.

## Positioning pack — reusable copy in English

{copy}

Rebuttals (SAFE TODAY as discovery framing): Sell.Do — keep working project/CP operations, test only a documented missed-visit gap. LeadSquared — benchmark against its configured routing/workflows first. Zoho — compare a configured automation plus coordinator before buying another tool. Follow Up Boss — preserve integrated agent habits and verify incremental workflow value. Lofty — retain IDX/lead platform; do not claim an export/overlay without rights. HighLevel — compare a configured workflow and its real usage costs. Excel + WhatsApp + telecaller — count handling time and evidence errors before assuming software is better.

15 seconds (SAFE TODAY): “We are testing a supervised way for brokerage teams to follow up missed property visits. The proposal measures verified attendance and team effort while keeping your existing CRM.”

30 seconds (SAFE TODAY): “We start with one permissioned lead cohort and the process you already use. The proposed workflow checks contact permission and inventory evidence, puts drafts in a human review queue, and records provider receipts separately from actual attendance. A capped paid pilot tests operational usefulness; it does not promise bookings or extra brokerage.”

English tagline (SAFE TODAY): “Follow up with evidence.” Hinglish tagline (SAFE TODAY): “Har follow-up, saboot ke saath.” What does it do? “A proposed supervised workflow that helps a team review property-visit follow-up and verify what happened.”

## Provisional founder block — ten decisions

1. ICP: India-based 10–50-agent channel-partner brokerage, subject to global comparison.
2. Problem: repeated missed-visit follow-up with no reliable outcome trail; UNTESTED buyer pain.
3. Offer: 14-day capped supervised companion, INR4,999 price hypothesis.
4. Advantage to prove: less coordinator effort with safer evidence and no CRM replacement.
5. KPI: independently verified attended leads / all preassigned eligible leads.
6. Price: INR4,999 fixed pilot; separate monthly renewal hypothesis, not an entitlement promise.
7. Pitch: “We are testing supervised follow-up for missed property visits.”
8. Ten actions: stable ISSUE-001,002,031,032,003,004,005,006,011,019; paths and acceptance in github_issues.md.
9. Experiments: observation, paid-deposit offer, controlled task benchmark above.
10. Verdict: NARROW. Superseded only by Stage 31, not by optimism or feature count.
''', ['No buyer experiment conducted', 'Verdict provisional until stages 15–31'])


if __name__ == '__main__':
    main()
