# Data trust and privacy implementation record

25 November2026 scoped update: the [B01 synthetic API rehearsal](pilot/B01_SYNTHETIC_ENGINEERING_REHEARSAL.md) independently reconciles1000source rows into900distinct contacts,50duplicates and50explicitly quarantined missing-phone rows. Imported name/email/currency/budget/type/location facts are checked against the corpus, with first-seen location order preserved.53untrusted consent cells produce0recorded grants in both stores; no communication/outbound queue rows appear. Permission remains an operator attestation, not source/legal verification. Reversal, linked erasure/retention and every caller remain open. [India primary requirements](pilot/INDIA_PRIMARY_SOURCE_REQUIREMENTS.md) preserve12unresolved reviews, including actual roles, rights, retention, applicable duties and provider/merchant evidence; no country or legal readiness is inferred. The older dated assessments below retain their original scope.

Assessment:10November2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. This describes inspected code and named local evidence. Jurisdictional lawful basis, contracts, retention rules and provider deletion are not verified.

## Ownership and source boundaries

Lead, Organization and OrganizationMember are the existing contact/workspace records. Current workspace selection is derived from authenticated memberships; a header selects among memberships and grants no membership. `Broker.organization_id` reads the server-derived ambient tenant context and otherwise uses the coalesced personal namespace. It is not a client-supplied organization field. Repaired matching, qualification, conversation and workflow boundaries reject foreign/deleted parents. A NULL-workspace row belongs only to its owner's personal namespace and cannot follow that owner into multiple workspaces. Complete authorization coverage across all1,073mounted method/path registrations remains open.

The recovery CSV import requires a manager's permission attestation and validates the whole bounded batch before writes. It preserves supplied currency/requirements, reconciles duplicates through the existing intake service, records batch/audit identity and does not grant consent. An attestation is an operator statement; it is not independently verified source rights, identity or lawful basis. Reversible onboarding, linked erasure and large-file stress remain open.

Property listings and price books are CRM records. Recorded availability, date, amount and currency do not prove portal rights, title, independent valuation or live physical availability. Matching uses current hard constraints and dated approved FX; unknown/stale conversion cannot establish eligibility. Historical recommendation scores are distinct from current revalidation and are not calibrated outcome probabilities.

## Contact permission and review

`CommunicationConsent` and `ConsentRecord` are conservatively reconciled by `global_/consent/effective.py`. An explicit denial/withdrawal in either store suppresses contact. Grants are channel/purpose specific; a new grant cannot erase an existing withdrawal. Inference and import do not create marketing permission. Withdrawal is persisted before further reply/AI work and serialized with repaired dispatch paths.

`PilotApprovalItem` and canonical task records preserve exact human review and material contact/reply/policy/inventory binding, with expiry. A planner's APPROVED enum, raw approval boolean, scheduled status or approved provider template does not replace that record. Direct delivery, queued workers and the repaired legacy/workflow aliases recheck review and accountable current membership. Unknown/read-only contact roles cannot authorize contact. Entire legacy surface coverage is still a separate open audit.

Delivery states are evidence levels. An API acknowledgement can establish ACCEPTED/QUEUED; it does not prove delivered/read. Missing IDs, uncertain timeouts and ambiguous server outcomes require reconciliation and cannot authorize blind retry. Unsupported external polling returns UNKNOWN. Fake media IDs and unsigned SMTP/SMS webhook acceptance have been removed; Telegram requires its configured webhook secret. These are tested contracts, not live provider acceptance.

## Guest links and outcome provenance

Visit response tokens are hash-only at rest, purpose/resource/issuer bound, expiring and one-use. The raw capability travels in the browser fragment and is submitted for its intended action. Possession of that capability does not independently prove the responding person's identity. Linkholder/buyer attendance reports remain self-reports. Issuing an appointment or calendar event does not prove buyer confirmation, physical attendance, sale, payment or commission receipt.

Visit evidence is append-only through the implemented service. Corrections retain their predecessor; contradictory reports produce DISPUTED rather than silently replacing history. Simulated transport/calendar/outcome data stays explicitly labelled and is excluded from real outcome denominators. Unknown cost/causal attribution is not reported as zero or established ROI. See [AI_EVAL_REPORT.md](AI_EVAL_REPORT.md), [FULL_STACK_DEMO.md](FULL_STACK_DEMO.md) and the visit-evidence regressions.

## Erasure status and retained data

`POST /compliance/gdpr/forget` returns **PARTIAL**. In the inspected implementation it replaces the local lead name/phone, clears email/notes, marks the lead deleted and do-not-contact, withdraws local consent and records an audit event. Access is scoped to the current broker-owned contact and tenant. This is a bounded local operation, not proof of irreversible anonymization or complete erasure.

Linked messages, qualification facts, tasks, appointment evidence, files, exports, provider copies, downstream systems and backups have not been comprehensively erased or reconciled. Retention/legal-hold requirements are unknown. Existing backup dumps preserve their historical snapshot. The new reservation ledger restricts deletion of its referenced organization/billing/consumption evidence; it does not establish a legal retention period. No complete-erasure success or certification is claimed.

## Exports, storage and operational material

The supervised results CSV exports scoped aggregate metrics, uses explicit unknown/simulation labels, neutralizes spreadsheet formula prefixes and records an audit event. The demonstrated export contains no contact names, phone numbers or email addresses. This evidence does not certify every legacy export or eliminate re-identification risk in small cohorts. Export entitlements and complete retention/revocation propagation remain open.

Private object downloads use a signed, time-limited bearer capability bound to organization/key/expiry and containment checks. The endpoint sets private/no-store, no-referrer and nosniff headers. Upload source includes extension/MIME/content validation and malware scan requirements. Wider upload/version/storage call-site and scanner failure review remains open; source presence alone is not verification of every upload path.

Ignored local runtime files contain synthetic local credentials and session material; they must not be printed or committed. Ignore rules are not encryption or an access-control certificate. Evidence logs are local and ignored. Shared evidence contains source identity and synthetic results, with guest capability fields masked in browser screenshots. External provider credentials are cleared by launch runners; the Python test guard rejects external DNS/TCP/UDP. These tools are not an OS-wide sandbox.

## Open acceptance work

The current complete backend snapshot has3885passes/2failures/0errors/44skips; the later30-test compatibility subset passes, but the final full rerun is pending. Current privacy gates still require the complete tenant/role matrix, linked erasure/retention map, reversible import, all-path export and source-rights review, upload/SSRF/dependency checks, manual accessibility, operational recovery and actual authorized provider/legal evidence. The budget reservation primitive has local tests; HTTP/model/provider cost wiring and actual tariffs are not yet verified.


## Recorded aggregate export artifacts (16 November 2026)

Recovery exports now preserve the exact generated aggregate CSV in the existing tenant-scoped AuditLog with content hash, request fingerprint and quota reservation ID. These bytes contain cohort dates, aggregate metrics, simulation labels and unknown-value markers; no contact phone/email/name is exported by this path. The artifact is a dated snapshot and may differ from later live results. One quota unit means generated/persisted artifact, not verified receipt or download. Current owner/admin/manager permission and original actor/request binding are required on replay.

Artifact retention and erasure treatment must be included in the unresolved audit/backup/DSR policy. Storing an aggregate artifact does not establish anonymization, compliance or unlimited retention rights. Missing/corrupted artifact evidence or uncertain materialization must fail closed and retain the budget hold until authorized reconciliation; do not regenerate silently under the same key. No new provider data or paid action is created.
