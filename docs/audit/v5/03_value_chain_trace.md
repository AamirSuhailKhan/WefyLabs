# Stage 3 — Lead-to-revenue aur failure traces

## Bottom line

- **Decision: linked workflow ko supervised pilot se pehle regression-test karna zaroori hai. Route coverage end-to-end proof nahi hai.**
- Intake, identity, qualification, matching, action review, delivery, visits aur financial ledgers ke mounted code paths present hain (`CODE_IMPLEMENTED`).
- Legacy recommendation path hard-rejected inventory wapas scoring mein daalta hai; budget/availability claims par concrete correctness risk hai. Stage 4 runtime test pending.
- Canonical communication has explicit HMAC, persisted receipt states and send guards; every legacy/task path par equivalent enforcement abhi `UNKNOWN` hai.
- Google Calendar missing token ko error banata hai; Microsoft missing token/failed availability query ko empty busy list bana sakta hai. Empty list ko “verified free” kehna unsafe hoga.
- Attendance, booking, earned brokerage aur collected cash ko distinct evidence states chahiye. Current narrow local smoke in states ko verify nahi karta.
- No live message, calendar write, paid provider or production DB action hua.

## Main chain — source-grounded, runtime limits explicit

| Link / user job | Code path and opened evidence | Technical status | Failure / false-success question |
|---|---|---|---|
| Capture inquiry | `modules/ingestion/controller/ingestion_controller.py:23,44,97` submit/webhook/file functions; exact mounted prefixes in `route_inventory.csv` | `CODE_IMPLEMENTED` | Payload accepted is not durable deduplicated lead; confirm outbox/retry and row reconciliation |
| Attribution and identity | `modules/identity_resolution/service.py:70,292,305` resolve/simulate/undo; mounted acquisition routes in inventory | `CODE_IMPLEMENTED` | Ambiguous identity merge must be reviewable/reversible; duplicate-event tests pending |
| Routing/SLA | CRM reassignment and CRM intelligence SLA task registrations in `celery_tasks.csv` | `CODE_IMPLEMENTED` endpoint/task definitions only | Scheduler execution, timezone policy and stalled queue behavior `UNKNOWN` |
| Qualification | Mounted `lead_qualification`, `prospect_intelligence`, `conversation_intelligence` functions listed in source inventory | `CODE_IMPLEMENTED` wiring only | No live extraction-quality or multilingual grounding claim; unknown required fields must remain unknown |
| Hard property match | `recommendation/service.py:88-104`; `constraint_engine/hard_constraints.py:41-87`; `property_recommendation/hard_filter.py:48-89` | `PARTIAL` | Old orchestration reintroduces rejected candidates; newer filter uses raw-price fallback on FX error. Final eligible inventory semantics not verified |
| Review and approval | `sales_action/action_executor.py:85-121` evaluates Phase 2 approval/governance before real delivery | `CODE_IMPLEMENTED` | A displayed draft or approval is not a send; stale action and manager rejection must be checked at execution |
| Guarded delivery | `communication/delivery_engine/real_delivery_engine.py:206-317` deterministic key, stored replay, lifecycle/approval/consent; `:416-420` config-required result | `CODE_IMPLEMENTED` | A provider acceptance ID is not delivered/replied. Process-local locks do not independently prove cross-process idempotency |
| Signed inbound/receipts | `communication/canonical_service.py:114-179` Meta HMAC; `:231-258` status receipt path; `:393-405` receipt service | `CODE_IMPLEMENTED` | Invalid signature/config must reject; out-of-order/replayed receipts and tenant binding need local tests |
| Reply/human takeover | `conversation_intelligence/intent_extractor.py:25-28,100-118` STOP priority; `communication/automation_policy.py:28-78` persisted tenant/lifecycle/control/consent checks | `CODE_IMPLEMENTED` | Detection alone is not global cancellation; race between queued send and reply/STOP must be tested |
| Slot hold/calendar | `calendar/booking_lock/lock_manager.py:43-107`; Google provider `:65-94`; Microsoft provider `:39-71` | `PARTIAL` | Check-then-insert hold has no atomic guard visible in this method; PostgreSQL constraint/concurrency proof pending. Unconnected Microsoft returns empty busy list |
| Visit attendance/outcome | Mounted `sales_pipeline` create/update/outcome routes in route inventory; pipeline `service.py:245-288` requires evidence for specified stage transitions | `CODE_IMPLEMENTED` | A manager marking done is not buyer-confirmed attendance. Exact proof tier must be preserved, not upgraded |
| Cash and attribution | `revenue_intelligence/service_b09.py:77,227-229` distinguishes payment received/booking/refund; source imports `:43-58` | `CODE_IMPLEMENTED` | Collected property payments are not automatically brokerage receipts. Tenant, currency, refunds, commission lineage and causality still need reconciliation tests |

Symbols/route source lines in the CSV are exact source locations from runtime introspection. Broad module references above establish source wiring only; they do not imply an executed business chain.

```mermaid
sequenceDiagram
    participant S as Authorized lead source
    participant I as Intake and identity
    participant M as Hard-filtered matching
    participant H as Human review
    participant G as Send guard and provider
    participant V as Visit evidence
    participant R as Financial ledger
    S->>I: inquiry plus source/consent provenance
    I->>M: scoped buyer requirements
    M-->>H: eligible properties or honest no match
    H->>G: approve one bounded action
    G-->>I: accepted / delivered / replied, distinct receipts
    I->>V: confirmed slot and evidence identity
    V-->>R: attended outcome, not revenue
    R-->>H: booking / earned commission / collected cash, separate
```

## Six failure traces

### A. Buyer sends STOP

`intent_extractor.py:100-118` prioritizes opt-out; persisted `CommunicationConsent` global denial lookup in `sales_action/guards/consent_guard.py:56-67` blocks even first-party channels before exemptions. `communication/automation_policy.py:28-78` rechecks current lead/control/consent for automation. **Status `PARTIAL`:** enqueue-to-send STOP propagation across every legacy adapter, outbox replay and worker is not proven. Required test: queue before STOP, persist STOP, execute every outbound entry point with a fake provider; provider must receive zero calls and receipt must say blocked. Do not report STOP handling complete from text recognition alone.

### B. Duplicate inquiry across two portals

Ingestion webhook → identity resolve (`identity_resolution/service.py:70`) → review/simulate merge (`:292`) → reversible undo (`:305`). **Status `CODE_IMPLEMENTED`:** methods exist; cross-source event key and collision behavior `UNKNOWN`. Test simultaneous same lead with distinct source IDs, verify one canonical identity, both provenance records, no duplicate outbound and undo preserving history. Shared household phone must not imply shared consent.

### C. Matched unit sells before send

Candidate retrieval checks status and deletion (`recommendation/candidate_retrieval/retrieval_service.py:40-56`), hard constraints check status (`hard_constraints.py:49-50`), but old orchestrator fallback (`service.py:96-100`) can reintroduce rejected candidates. **Status `PARTIAL`, suspected release blocker.** Required test changes authoritative availability between recommendation approval and dispatch; send must fail closed or re-request approval for a newly eligible property. Cache freshness and sale-time behavior unverified; inventory query-time filtering alone is insufficient.

### D. Provider delivery fails

Real delivery's configuration/consent/approval gates produce explicit blocked/configuration states. WhatsApp provider (`provider_adapters/whatsapp_provider.py:250-266`) normalizes provider errors; canonical webhook receipt path persists provider statuses. **Status `CODE_IMPLEMENTED`:** current adapter exists; safe fake-provider tests must verify failure is never returned as delivered and retry reuses a stable idempotency key. Real acceptance/delivery testing remains unauthorized/unrun. UI must retain failed or unknown status; outbound intent count cannot become delivered count.

### E. No-show → reschedule

No-show service (`calendar/no_show/no_show_service.py:46-78`) computes heuristic risk from a fixed baseline and hand-set increments; confidence `0.88` is fixed. This is not a calibrated empirical probability. Visit outcome route then scheduling flow should cancel old reminders, retain prior no-show evidence, check consent, and propose a new slot. **Status `PARTIAL`:** reschedule linkage and concurrent hold safety require local tests; zero calibrated outcome claims permitted.

### F. Manager rejects a recommendation

Autonomous loop exposes reject endpoint (actual mounted function in CSV). `sales_action/action_executor.py:90-121` checks approval through governance; `recommendation/feedback/feedback_processor.py:28-62` separately writes preference feedback, which is not execution cancellation. **Status `PARTIAL`:** reject must revoke the execution lease and pending outbox event, not only record a preference. Required test approve→reject→worker replay; provider call count zero, prior receipt immutable, any new action gets a new explicit approval.

## What the customer may see incorrectly

1. A hard-rejected property can become a recommendation on the legacy route.
2. `recommendation_confidence=0.95` and raw `normalized_price_aed=prop.price` (`recommendation/service.py:133-137`) may look empirical/converted.
3. Missing Microsoft authorization can look like no busy appointments (`microsoft_provider.py:39-41`).
4. Heuristic no-show scores may look calibrated; fixed confidence must be removed or labeled (`no_show_service.py:46-78`).
5. An attendance or booking record may be misread as collected brokerage unless UI/API preserve explicit revenue type and evidence tier.

Items 1–4 are source observations, not yet end-to-end findings. Stage 4 supplies safe executable regressions and Stage 5 verifies authorization. No broad exploit or global compliance assertion is made here.
