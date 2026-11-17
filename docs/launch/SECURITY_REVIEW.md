# Scoped security review

17November2026: current model admission requires actor membership, finite request/currency reservations and one exact one-use SDK handoff. No unscoped availability probe opens a client; legacy extraction/embeddings/Cohere and direct Copilot/BI model calls are disabled or use labelled local tools.36model boundary checks pass, including independent-session races, current-role revocation, copied contexts and settlement uncertainty; SDK/HTTP evidence is synthetic. [Contract and limits](MODEL_BUDGET_CONTRACT.md). This does not close wider provider/HTTP/privacy/security or actual financial reconciliation gates.

10 November 2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. This is an engineering threat review of a local synthetic environment, not a penetration-test certificate or an assertion that every endpoint is secure.

## Boundaries and adversaries

Authenticated members can supply foreign UUIDs, malformed parent links, stale requests, replay keys and instructions embedded in imported content. An agent may have fewer rights than an owner. Membership, consent, inventory and approval can change while a queued task waits. Guest response links can be forwarded. Provider responses, webhooks and timeouts can be forged, duplicated, delayed or ambiguous. A compromised developer workstation, exposed credentials or an operator restoring an old backup can bypass application assumptions.

The protected assets are tenant contacts and inventory, message bodies and recipients, human approvals, visit evidence, billing capacity, credentials, audit history and recovery data. Trust decisions use persisted tenant/member/resource evidence; possession of a UUID, cached read, boolean approval, LLM output or provider acknowledgement is insufficient.

## Verified scope and residual risks

| Threat | Implemented protection and local proof | Remaining condition |
|---|---|---|
| Foreign recommendation detail or fabricated fallback | Exact persisted recommendation/property binding; eight PG detail cases; three personal-namespace cases | Other legacy resource entry points still need a complete authorization matrix |
| Deleted/revoked/unassigned conversation access | Canonical qualification access validation; five PG conversation cases | Broader read/export/search paths remain under review |
| Scheduled message changed after review | Persisted exact review, current actor, policy and resource checks in direct and worker paths | All older callers and operational policy changes require continued regression coverage |
| Quiet hours, STOP or consent changed before dispatch | Current dispatch-time checks; approval and queue lifecycle evidence | Historical/provider/backup erasure and all inbound STOP formats remain incomplete |
| Ambiguous provider outcome retried as a fresh send | Conservative UNKNOWN/no blind retry, durable queue states | Actual provider reconciliation and tariff/cost evidence are external blockers |
| Forged webhook or invented delivery | Telegram secret verification; unsupported SMS/SMTP webhooks denied; polling UNKNOWN | Actual vendor protocols/accounts and independent receipts not verified |
| Concurrent unit reservation and malformed linked parents | Seven failures reproduced across eight PG cases; original eight and expanded thirteen pass; database project/unit locks, current role and linked-record checks | 191combined PG and later17human-action PG cases pass; booking compensation, expiry cleanup and other write entry points remain open |
| Partial inventory transition after event failure | Savepoint rolls back unit/listing/counters/history when outbox fails, even if caller catches the exception | This does not establish outbox consumer recovery or exactly-once downstream effects |
| Quota races and uncertain cost refunded too early | Finite reservation/one handoff/original-window settlement; seventeen PG reservation cases | HTTP/model/provider/export enforcement and cost units remain OPEN |
| Guest response impersonation | Hash-only, purpose/resource/issuer-bound one-use token; expiring POST capability | A link holder is not independently verified as the buyer; forwarding remains possible |
| False attendance/ROI | Append-only self-report, disputes and simulation exclusions | Independent attendance, provider charges and commercial outcomes UNKNOWN |
| Numeric UUID collision in SQLite | CHAR(32) SQLite DDL; sixteen UUID/security cases | Previously corrupted data is not automatically repairable |
| Local verification opens external sockets | Python TCP/UDP/DNS guard; four tests; real browser non-loopback requests blocked | Python hooks are not an OS sandbox and do not constrain unrelated processes |
| Source contains credential-shaped literals | Metadata-only tracked-file scanner; three test literals replaced with constructed synthetic values | No git-history/ignored-file/provider authenticity scan or credential rotation performed |
| Restored state loses evidence or repeats handoffs | Guarded migration downgrade, same-host restore fingerprints and graceful service restart | Offsite/non-graceful/full Celery recovery and unknown-handoff reconciliation remain unproved |

Refer to [test results](TEST_BASELINE_AND_RESULTS.md), [defect evidence](DEFECT_REGRESSION_REPORT.md), [privacy boundaries](DATA_TRUST_AND_PRIVACY.md) and [budget limits](UNIT_ECONOMICS_AND_LIMITS.md). Counts refer to overlapping suites and must not be added.

## Credential handling and scan

Run `python scripts/launch/test_secret_scan.py` and `python scripts/launch/scan_secrets.py`. Two local scanner tests pass, including six constructed credential shapes whose matching text must never appear in output. The scanner outputs path, line, rule, SHA-256 identifier and review state only. It reads tracked working files, handles BOM UTF-16 and preserves ASCII credential shapes in legacy text, and records binary skips/read failures. It never contacts a provider or validates a credential.

[Original scan](evidence/security-secret-scan.json) recorded three credential-shaped test literals and two undecodable legacy text files. [Current scan](evidence/security-secret-scan-current.json) records no matching shapes or unreadable text; original test literals were replaced with deliberately constructed synthetic values. Their prior authenticity remains NOT_CHECKED. If a prior literal was ever an actual credential, its account owner must revoke/rotate it and inspect access; deleting current source does not invalidate a secret or remove git history. Runtime files, ignored data, arbitrary key formats and repository history are outside this scan. A zero finding count is a scoped result, not proof that credentials cannot be exposed.

Private service URLs, demo JWTs, raw contact data and request bodies must not be copied into chat, evidence, screenshots, logs or commits. Runtime state remains ignored. Existing CI/dependency/secret tools have not been executed on a hosted runner by this work; no hosted CI success is claimed.

## Release closure still required

Complete the current frozen suite and investigate every failure without dropping assertions or silently skipping coverage. Exercise all mounted resource methods against owner/agent/read-only/revoked/foreign/deleted cases; implement import reversal, enforce budgets at actual handoff boundaries, review upload/download and stored prompt-injection paths, inspect dependency and container advisories using current authoritative data, and test full worker/queue recovery. Resolve the 493 legacy schema differences and server-default comparison before making schema-parity claims. Production TLS/cookie/CORS/secrets/retention and jurisdiction/provider rights require an approved deployment and accountable owner. No certification, legal compliance or production readiness is asserted.


## Operator and scaling evidence truth (16 November 2026)

Real allowlisted-operator JWT/API tests reproduced6failures across7cases: registered users were converted to invented MRR/ARR, fixed provider/worker health and AI spend were presented as measured, a fictitious incident was returned, and no-op maintenance/impersonation claimed success. An added cache case reproduced7failures across8cases (operator-cache-before.json): zero observations implied100%hits and fixed1.2ms latency. Operator reads now return measured ONBOARDED/lead counts with source definitions; only the current database aggregate query is markedREACHABLE/timed. Other dependency health, financial/quality/account usage metrics remainUNKNOWN. Raw AI metadata aggregates are explicitly separate from unverified provider/account totals. Empty cache ratios and unmeasured latency areNULL and counters are labelledPROCESS_LOCAL.

Further3scaling regressions exposed public invented1million-broker capacity/CDN/P99 guarantees and a single query reported as1000successful concurrent requests (scaling-truth-before.json). The scaling router now requires the actual operator allowlist; unmeasured capacity/CDN/pool/latency guarantees areUNKNOWN. The fake load endpoint and no-op maintenance/impersonation return501; unavailable incident feed503. No identity/session/services or actual benchmark are falsely reported. Existing admin frontend was already unavailable and remains so; actual operational controls are stillNOT_IMPLEMENTED, not fixed by a denial response.

All11PG operator/scaling cases pass in operator-scaling-truth-after.json.56existing scaling/operator/security/observability tests pass in operator-scaling-existing.xml. The old test asserting fabricated1000-request performance was replaced with actual authorization, unknown metadata and unavailable-operation assertions; no cases were skipped. This is not a load benchmark or full platform readiness proof.
