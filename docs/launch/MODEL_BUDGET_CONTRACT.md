# Model operation budget contract

17 November 2026. Local implementation/test contract; no paid activation, account verification or vendor tariff acceptance. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED.

## Admission and units

The canonical AIGateway requires a current member actor, UUID operation_id, PostgreSQL and a current server-only AI_BUDGET_POLICY_JSON before any external attempt. Both LIVE_EXTERNAL_ACTIONS_ENABLED and AI_EXTERNAL_GENERATION_ENABLED must be true; both remain false in the inert template. A key alone never grants permission. Disabled staging model transports can boot without a model key; enabling still requires selected credentials/model. Other startup/security checks remain in force.

The policy is one JSON object with exactly these fields:

| Field | Contract |
|---|---|
| version | Nonempty operator review version, at most64characters |
| provider / model | Exact selected adapter and model; provider openai, anthropic, google or azure |
| currency | Explicit uppercase three-letter declared currency; no implicit USD/FX |
| max_charge_microunits | Positive integer through2,147,483,647, an operator-declared ceiling reservation |
| max_input_bytes | Positive integer through65,536; full canonical text/tools/options payload |
| max_output_tokens | Positive integer through2048 |
| expires_at | Explicit future datetime with timezone offset |
| evidence_reference | Bounded reference to the operator review; not a claim the vendor accepted it |
| account_scope | Bounded reviewed account reference; no credential in the policy |
| review_status | OPERATOR_APPROVED_ESTIMATE; never silently treated as reconciled cost |

No usable policy, price or real account reference is supplied. Test values are synthetic. Required finite canonical grant keys are model_request_attempts and model_cost_{currency_lower}_microunits. One currency unit equals1,000,000reservation microunits; these are neither ISO minor units nor model tokens. Atomic reservation binds the entire two-key manifest plus organization, actor, operation, feature, task, prompt version, exact model, policy and request hash. No partial hold is allowed. Shared role/resource locks revalidate current membership and nondeleted organization at reserve and claim.

## Handoff and settlement

Only a newly committed bundle claim can mint a short-lived in-process capability. It binds exact provider/model/request/policy; it is consumed synchronously once before an SDK client is constructed. It cannot be supplied by an HTTP flag, copied JSON, environment test name or provider credential. Copied async contexts share the same one-use object; scope closure invalidates unused copies. A private serialized request copy prevents a caller changing SDK input after admission.

The first transport attempt settles one request unit and leaves currency capacity UNKNOWN until actual charge evidence is reconciled. A successful text response or token count is not a vendor charge. Timeouts, disconnects and missing acknowledgements never release a submitted hold or start another paid model. A proven unused in-process handoff can settle local reservation units to0; that does not certify zero account charges or a free tier. Lost settlement acknowledgement preserves the submitted holds. The original billing window remains authoritative.

The attempt unit records admission to the SDK boundary, including uncertainty during client construction; it does not certify that the provider received, accepted or billed a request.

Identical operation replay returns PENDING and never invokes the transport again. Changed request/policy/actor under the same key is rejected. This version does not persist/replay model output; callers must retain an operation reference and reconcile uncertain/known-completed attempts rather than automatically generate a new UUID. The application request_id is the canonical supplied operation UUID for admitted calls, linking model traces to model-operation:{UUID} reservations. No public financial reconciliation endpoint or operator UX has been implemented. Do not clear UNKNOWN holds from elapsed time or absent receipts.

## Concrete boundary and disabled paths

OpenAI, Anthropic and Azure constructors set SDK retries0; Google configures one total SDK attempt, HTTPX transport retries0, explicit timeout and disabled automatic function calling. Official [Google retry options](https://googleapis.github.io/python-genai/genai.html) define attempts as including the initial call. The actual installed OpenAI and Google SDK tests use in-process HTTP doubles and show one OpenAI request and no second Google request on synthetic500/read timeout. This is not live acceptance or validation of repository-pinned SDK versions.

No availability method creates a client or uses a paid completion as a health probe. These methods returning false are not measured vendor downtime. Legacy synchronous extraction returns CONFIGURATION_REQUIRED/NOT_SUBMITTED with unknown account cost and no inferred fields. The enrichment history can record0only for its explicitly known unused local model operation, with NO_EXTERNAL_MODEL_ATTEMPT provenance; aggregate account charges remain null. Copilot retains labelled local deterministic tools; its old unbudgeted model loop and BI direct model HTTP path no longer contact a vendor. Legacy embeddings and Cohere reranking remain unavailable until their own scoped operation/cost contracts exist; they do not fabricate vectors, scores or transport success. Isolated parser/legacy HTTP contract tests explicitly replace the guard with a non-network double and do not prove production admission.

## Evidence and limits

Initial11budget acceptance cases errored because the operation API did not exist (model-budget-before.json); this is missing-feature evidence, not11old defects. First11, expanded15 and final19PG checks pass. Six initial transport cases recorded10failure entries, including subtests (model-transport-before.json); later Cohere denial and disabled-staging startup regressions were reproduced separately. The final36model boundary checks pass on PostgreSQL (model-boundaries-final.json), with explicit SDK doubles and installed-SDK mock HTTP tests. No vendor/account request occurred.

Installed OpenAI2.48.0 and google-genai2.24.0 differ from repository pins3.42.0/2.34.0; anthropic/cohere are absent. Exact locked-SDK acceptance, real tariffs/account agreements, charge reconciliation, customer-facing operation retry/recovery, broader HTTP/provider/export budget wiring, model factual/PII/injection evaluation, and complete backend/browser reruns remain OPEN. These controls do not guarantee a vendor will bill within an unverified operator estimate. No actual monetary cap, profitability, customer outcome or all-path G09/G18 completion is claimed.

Current combined regression:278PG tests pass;283related backend tests pass/1existing live skip. After unused-import cleanup,36model boundary tests pass again. Refreshed0062logical backup restores all414table counts/content fingerprints and clone rollback unchanged (restore-drill.json); this remains same-host local recovery, not offsite or full worker recovery.
