"""Paid-MVP design contracts only; does not modify app behavior or send anything."""
import json

from v5_ledger import finish
from v5_stage1 import OUT, csv_write

EVENTS = [
    ("lead_received", "source connector", "Lead / intake outbox", "source_record_id; consent_provenance_ref"),
    ("lead_assigned", "manager/routing service", "Lead / assignment history", "assigned_agent_id; assignment_reason"),
    ("first_contact_attempted", "approved execution worker", "ChannelMessage / SalesAction", "action_id; channel; approval_id"),
    ("first_contact_confirmed", "signed provider receipt", "ChannelMessage / receipt history", "provider_message_id; delivered_at; provider_account_id"),
    ("buyer_qualified", "human or schema-validated extractor", "Lead / prospect requirements", "requirements_version; confirmation_status; unknown_fields"),
    ("valid_property_matched", "deterministic match service", "Recommendation / PropertyListing", "property_id; requirements_version; inventory_version; fx_ref"),
    ("visit_booked", "authorized scheduling actor", "SiteVisit / Meeting / hold", "visit_id; slot_id; property_id; hold_version"),
    ("visit_confirmed", "authenticated buyer", "SiteVisit / buyer confirmation", "visit_id; buyer_confirmation_ref; slot_version"),
    ("visit_attended", "authenticated buyer or independent verifier", "SiteVisit / outcome", "visit_id; attendance_ref; evidence_tier; verification_actor"),
    ("visit_no_show", "authorized verifier/manager", "SiteVisit / outcome", "visit_id; evidence_ref; observation_cutoff"),
    ("offer_sent", "approved agent", "Deal / offer / ChannelMessage", "offer_id; approval_id; receipt_ref"),
    ("booking_verified", "authorized booking reviewer", "DealBooking / RevenueEvent", "booking_id; verification_ref; amount_minor; currency"),
    ("brokerage_due", "authorized finance actor", "Commission / due ledger", "commission_id; contract_ref; amount_minor; currency"),
    ("brokerage_received", "finance reconciler", "Commission settlement / payment evidence", "commission_id; cash_receipt_ref; amount_minor; currency; reconciliation_status"),
    ("lead_lost", "authorized agent/manager", "Lead / stage history", "reason_code; evidence_ref"),
    ("lead_reactivated", "authorized agent", "Lead / stage history", "prior_lost_event_id; current_consent_ref; reactivation_reason"),
    ("opt_out_recorded", "authenticated buyer or signed inbound", "CommunicationConsent / suppression", "channel_scope; purpose_scope; request_ref; effective_at"),
    ("human_override", "permissioned human", "AI action audit / override", "action_id; original_decision_ref; override_reason; actor_role"),
]


def main():
    enum = [name for name, *_ in EVENTS]
    envelope = {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "PROPOSED WorkflowEvent v1; not an implemented API",
                "type": "object", "additionalProperties": False,
                "required": ["schema_version", "event_id", "event_type", "organization_id", "person_id", "actor", "occurred_at", "ingested_at", "source", "evidence_tier", "evidence_ref", "idempotency_key", "synthetic", "payload"],
                "properties": {"schema_version": {"const": "1.0"}, "event_id": {"type": "string", "format": "uuid"},
                               "event_type": {"enum": enum}, "organization_id": {"type": "string", "format": "uuid"},
                               "person_id": {"type": "string", "description": "tenant-scoped canonical pseudonymous ID"},
                               "lead_id": {"type": ["string", "null"]}, "actor": {"type": "object", "required": ["id", "role"]},
                               "occurred_at": {"type": "string", "format": "date-time"}, "ingested_at": {"type": "string", "format": "date-time"},
                               "source": {"type": "string"}, "evidence_tier": {"enum": ["PROVIDER_VERIFIED", "AGENT_CHECKIN_VERIFIED", "BUYER_CONFIRMED", "MANAGER_ATTESTED"]},
                               "evidence_ref": {"type": "string"}, "idempotency_key": {"type": "string", "minLength": 16},
                               "synthetic": {"type": "boolean"}, "experiment_id": {"type": ["string", "null"]},
                               "assignment": {"enum": ["TREATMENT", "HOLDOUT", "NOT_ENROLLED"]}, "payload": {"type": "object"}}}
    contract = {"status": "PROPOSED; NOT IMPLEMENTED", "envelope": envelope,
                "storage_proposal": "workflow_evidence_events (new versioned append-only contract; no migration created)",
                "idempotency_proposal": "unique organization_id + source + source_event_id/event_type + version; signed receipt dedup",
                "events": [{"name": name, "actor": actor, "existing_model_candidates": models, "required_payload": payload.split("; "),
                            "current_exact_event_contract": "UNKNOWN/PARTIAL; related domain exists, exact emission/evidence semantics unverified",
                            "financial_invariant": "amount_minor integer with explicit currency; never sum mixed currencies without dated approved conversion"}
                           for name, actor, models, payload in EVENTS]}
    (OUT / "event_contracts_proposed.json").write_text(json.dumps(contract, indent=2), encoding="utf-8")
    csv_write("event_mapping_proposed.csv", contract["events"])
    event_table = "\n".join(f"| `{name}` | {actor} | {models} (candidate) | {payload} |" for name, actor, models, payload in EVENTS)
    text = f"""# Stage 11 — Paid MVP specification (conditional design)

## Bottom line

- **Decision: specify one supervised companion experiment; implementation/launch remain blocked by proven P0 defects and unvalidated demand.**
- Working name **VisitRescue**. Twelve-word promise: **“Recover missed property visits through supervised follow-ups, verified inventory, and attendance evidence.”**
- Provisional buyer: owner/operations manager of a 10–50-agent Indian CP/mandate brokerage; daily user: visit coordinator and assigned agent. This ICP is a hypothesis, not a verified best market.
- No CRM replacement. First connector is permissioned CSV with preview/reconciliation; messaging stays no-send until lawful consent, provider approval and scoped authorization.
- Four P0 work surfaces reuse existing dashboard, lead drawer, calendar and revenue-intelligence routes; nothing here proves they already satisfy the contract.
- Primary proof is independently evidenced attendance per preassigned eligible lead, not lead budget, projected brokerage or a closed property deal in 14 days.
- All screenshots/demos/data below are synthetic or proposed; no live delivery, customer outcome, paid pilot or production behavior is claimed.

## One 10-step workflow and acceptance contracts

| Step | Deterministic behavior / optional grounded AI | Human control | Given / When / Then acceptance |
|---|---|---|---|
| 1 Permissioned intake | CSV/API row IDs, source and consent provenance validated; no auto-opt-in | Manager approves import scope/mapping | Given valid/invalid/foreign/replayed rows, when dry-run then counts and errors reconcile; commit only authorized rows once |
| 2 Identity/dedup | Tenant-scoped canonical person/household resolution with reviewable ambiguity | Human decides ambiguous merge; undo available | Given shared phone or duplicate portals, when resolve then one appropriate identity with both sources; never merge household consent automatically |
| 3 Eligibility/experiment | Predefine at-risk inquiry/visit window, contactability and holdout before action | Manager freezes protocol and exclusions | Given ineligible/opted-out cases, when assign then exclude with reason; stable same-person allocation prevents cross-arm contamination |
| 4 Requirements | Explicit budget/currency/location/type/timeline and unknown fields; AI extracts only supported source text | Buyer/agent confirms material ambiguity | Given contradictory budget or missing currency, when normalize then unknown/review, not guessed country/currency from a city word |
| 5 Inventory truth | Hard constraints, authoritative unit status, source permission/time/TTL; unavailable FX fails closed | Agent may choose only verified eligible option | Given all-sold/over-budget/stale inventory, when match then honest no-match and reasons; never reintroduce rejected units |
| 6 Draft and review | Grounded, role-safe message; consent/channel/window/quiet-hours/cost controls | Explicit permissioned approval tied to content, recipient and evidence version | Given edited content or stale approval, when execute then re-review; no approval cannot send |
| 7 Execution/receipts | Durable idempotency, current STOP/lifecycle check, signed provider states | Global/tenant kill switches and immediate takeover | Given failure/replay/STOP after enqueue, when worker runs then no false delivered status or duplicate send; blocked causes visible |
| 8 Book and confirm | Atomic slot/unit hold, timezone-aware schedule, buyer confirmation separate from booking | Human selects slot; buyer confirms independently | Given competing holds or unavailable calendar authorization, when book then exactly one valid reservation or honest configuration/conflict error |
| 9 Attend/no-show/reschedule | Evidence-backed event with actor/time/source/tier; old reminders canceled | Buyer confirmation or independently trusted attendance source required for primary metric | Given agent-only GPS or manager mark-done, when report then retain attestation tier without upgrading to independently verified attendance |
| 10 Outcome/reconciliation | Preserve offer/booking/commission-due/cash-received states; randomized comparison plus exports | Finance verifies receipts; owner reviews results and decides renewal | Given zero collections or no causal lift, when report then show actual zero cash and unestablished incremental value, not recovered budgets |

**Deterministic fallback:** typed intake, filters, guards, approval, slot locks and receipts must work with LLM disabled. AI may draft/extract/summarize grounded facts; it cannot invent availability, consent, FX rates, attendance, contracts or cash. No unrestricted autonomous calls.

## Four-screen UI contract — proposed, exact existing route anchors

1. **Work queue — `/dashboard` (`src/app/dashboard/page.tsx`).** Columns: pseudonymous lead/name under role permission, SLA/at-risk reason, consent/channel state, evidence freshness, suggested action, owner and last receipt. Actions: open, draft, approve eligible action, assign, pause. Filters: owner, due time, channel eligibility, block reason. Empty state distinguishes no eligible work from failed load. Bulk send excluded from P0.
2. **Lead review — `/dashboard/leads` plus existing lead drawer (`src/components/leads/LeadDrawer.tsx`).** Source/consent timeline, explicit requirements, eligible/rejected inventory with reasons, proposed message and approval version, conversation control. Buttons: correct requirement, inspect source, approve one message, reject, take over, record STOP. Never show private owner details to unauthorized roles or false numeric confidence.
3. **Visits — `/dashboard/calendar` (`src/app/dashboard/calendar/page.tsx`).** Local-time slot, timezone, hold expiry, unit status, buyer-confirmed flag, attendance evidence tier and conflict/reminder state. Actions: propose, confirm, reschedule, cancel, request/inspect evidence. Unconnected external calendar is not “free”; use clearly internal-only scheduling if approved.
4. **Evidence/results — `/dashboard/revenue-intelligence` (`src/app/dashboard/revenue-intelligence/page.tsx`).** Eligible denominator, treatment/holdout counts, independently verified attended visits, attested-only outcomes, blocked/failed receipt counts, booking vs earned/received brokerage and costs. Export scoped audit and pilot report; unknown denominator shows unavailable/null, not fabricated zero-percent lift.

Every screen needs loading, empty, partial-sync, consent-denied, stale, permission-denied, offline and recoverable failure states. Desktop table and mobile cards preserve the same action/evidence; keyboard labels/focus, readable contrast and touch targets are acceptance requirements, not verified achievements. Buttons must have actual handlers. Disable action pending transaction; on error revert optimistic state. Hide/defer predictions, generic autopilot, marketing sprawl, cross-border advice and unrelated dashboards for the pilot; preserve role-safe admin/configuration access.

## Telemetry contract — design, not deployed

`event_contracts_proposed.json` defines a versioned JSON Schema envelope and 18 event specifications; `event_mapping_proposed.csv` maps related existing domain models conservatively. Proposed append-only storage `workflow_evidence_events` is **not created**. Existing models are candidates, not proof of exact emitter/evidence contracts. Stage 23 refines this proposal against canonical entities.

Common required fields: schema/event version and IDs, server-derived organization, pseudonymous canonical person, actor ID/role, occurred/ingested timestamps, source, evidence tier/reference, tenant-scoped idempotency key, synthetic flag and typed payload. Experiment assignment is stable and auditable. Keep raw messages/PII out of generic event logs; evidence objects need scoped access, retention and legal-hold policy. Duplicate receipts must not mint new outcomes; corrections append superseding records.

| Event | Responsible actor | Existing model/flow candidate | Additional mandatory payload |
|---|---|---|---|
{event_table}

Tiers: `PROVIDER_VERIFIED` validates a specific provider fact (delivery does not prove attendance); `AGENT_CHECKIN_VERIFIED` validates the authenticated check-in, not independent physical attendance; `BUYER_CONFIRMED` retains identity/slot confirmation; `MANAGER_ATTESTED` remains self/manager report. Primary attendance numerator requires buyer-confirmed presence or a specifically approved independent attendance source, never automatic promotion of GPS/mark-done.

Financial payload uses integer minor units and currency, with authoritative receipt/reference. Booked property value, forecast brokerage, earned brokerage, invoice and collected cash are separate. No raw cross-currency sum or LLM arithmetic.

## Pilot protocol and attribution limits

**Hypothesis (unvalidated):** supervised follow-through increases independently verified attended visits per 100 eligible preassigned at-risk inquiries versus current workflow, without unacceptable consent violations, support cost or data errors.

Choose one team/country/workflow, a fixed pre-experiment eligibility window and common cutoff. Randomize deduplicated person/household clusters before any treatment action, initially **80/20 as a proposed operational allocation**, not a statistically optimal default. Keep same-person duplicates in one arm. Record exclusions and all assigned eligible leads; report intent-to-treat, equal observation windows, contamination, missing evidence and no arm reassignment after outcomes.

Primary rate `independently_verified_attended_leads / all_eligible_assigned_leads`; difference treatment minus holdout in percentage points. A person counts once in primary numerator; visits may be reported separately. Secondary: time to first eligible attempted/confirmed contact, buyer confirmations, no-show/reschedules, data/evidence coverage, opt-outs, failures, agent activity and support minutes. Message accepted ≠ delivered ≠ replied ≠ qualified ≠ booked ≠ confirmed ≠ attended.

No observed baseline, effect size or eligible volume exists. Therefore power/sample size is **NOT ESTIMABLE** yet; 14 days may be underpowered. Pre-register a sample-size calculation and confidence-interval method after authorized baseline data, rather than declaring a tiny 80/20 cohort statistically conclusive. Small pilot establishes operational feasibility and directional leading signals only. Closings, causally attributable brokerage and retention may need 45–180+ days with adequate cohorts.

Proposed **zero-tolerance gates**: any unauthorized contact, tenant leak or fabricated evidence stops the experiment. Proposed operational targets: ≥95% required event completeness and ≤1% import reconciliation error; these are targets/assumptions, not current measurements. Failure to collect independent evidence or renew at sustainable price rejects the commercial hypothesis even if demo feedback is positive.

## Synthetic 14-day report example — NOT CUSTOMER DATA

| Metric | Treatment | Holdout | Interpretation |
|---|---:|---:|---|
| Eligible assigned leads | 64 | 16 | Synthetic 80/20 allocation |
| Booked visits | 20 | 5 | Booking is not attendance |
| Buyer confirmations | 15 | 4 | Confirmation is not presence |
| Independently verified attended leads | 12 | 3 | Synthetic 18.75% in both arms |
| Attendance-rate difference | 0 percentage points | — | **No incremental improvement shown in this synthetic example** |
| Verified bookings / collected brokerage | 0 / INR0 | 0 / INR0 | No recovered revenue claim |

Show evidence completeness, blocked reasons, staff/support time and total cost as required report fields. If not measured, write `UNKNOWN`; do not fill them with plausible numbers. This synthetic report demonstrates honest reporting even with no lift/closings; it is not a product case study or proof of willingness to pay.

## Fifteen-minute synthetic demo script — future acceptance demo

**0–2 min:** label all data `SYNTHETIC / NO SEND`, disclose current audit gates and show permissioned CSV preview: valid, duplicate and invalid rows. No live account or provider.

**2–5 min, Gurugram/INR:** synthetic buyer budget INR75 lakh, fixture unit at INR72 lakh with explicit synthetic source/time, a sold unit and an over-budget unit. Show hard rejection and honest no-match when all fail. Do not imply current buggy legacy service already meets this contract.

**5–8 min:** review grounded draft, consent, human approval, version binding and stop switch. Fake provider failure stays failed/configuration-required; a synthetic receipt is visibly simulated. Show queue-before-STOP resulting in zero provider calls.

**8–11 min, Dubai/AED:** separate synthetic org and AED1.8m cap, no assumed live FX/permit. Unknown FX/expired availability blocks eligibility; unconnected Microsoft does not get a real confirmation. Show tenant A cannot inspect B data as an acceptance requirement after repairs.

**11–13 min:** propose slot, buyer-confirmation and attendance tiers, distinguishing internal hold from external sync and GPS from independent presence.

**13–15 min:** synthetic equal-arm-rate report above, no cash collection/causal revenue claim, scoped export and cancellation. Ask for observation/paid experiment only after gates; promise no guarantee or exclusivity. This is a specification/demo protocol, not a claim of a shipped working end-to-end path.
"""
    (OUT / "11_paid_mvp_spec.md").write_text(text, encoding="utf-8")
    finish(11, "docs/audit/v5/11_paid_mvp_spec.md", limitations=["Conditional proposed design, not implemented/validated MVP", "Pilot WTP, cohort size and legal/provider permissions unverified"])
    print("Stage 11: conditional 10-step workflow, four screens, 18-event contract and synthetic demo/report")


if __name__ == "__main__":
    main()
