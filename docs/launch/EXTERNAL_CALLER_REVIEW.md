26 November supplement: the new frozen AST snapshot `external-caller-candidates-20261126.json` parses1048production files and records111candidates (27background,9factories,6model/message,13communication/proxies,56HTTP/proxies). The count changed after removing unsupported predictive calls; it is not a measured risk reduction.0newruntime boundary reviews and complete caller coverage=false remain. Earlier114candidate snapshots retain their original source/date.

# External caller candidate review

25 November 2026. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED.

`inspect_external_callers.py` parses tracked production-path Python source without importing or running application modules. The current snapshot parses 1,047 files and records 114 candidates: 27 background dispatches, 9 SDK/connection factories, 9 model/message handoff symbols, 13 communication/proxy symbols and 56 HTTP/proxy symbols. Evidence: `evidence/external-caller-candidates-current-20261125.json`; the earlier 1,046-file snapshot is retained separately.

Every candidate remains OPEN. The count is a source-review queue, not a count of unsafe external calls, measured attempts, provider charges or independently tested boundaries. Examples include local ML `predict` methods, client construction, disabled embedding code, local proxies and guarded communication/model adapters. Flag names or budget/consent/approval calls occurring within a function subtree do not prove that a handoff is dominated by the check or bound to the current actor, resource, consent, retry and spend reservation.

The output contains symbol paths, line numbers and file hashes, not call arguments, nested option values, URLs, keys or record contents. Collector controls check nested argument redaction and retain the distinction between lexical incidence and runtime proof. Dynamic imports, reflection, generated calls, ambiguous aliases and a complete interprocedural call graph remain outside this collector. Existing scoped runtime evidence must be reviewed and linked per actual boundary before changing a candidate status. No complete caller, privacy, consent or budget coverage is inferred.

Source inspection of local predictive paths separately led to the demonstrated cached-lead disclosure and repair recorded in PREDICTIVE_LEAD_ACCESS_CONTRACT.md. Local model invocations are not paid provider handoffs. This discovery does not certify any other candidate or resolve the prediction truth/validation limits.
