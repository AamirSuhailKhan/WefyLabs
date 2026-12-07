# Proposed ADRs — not application changes

ADR 001 COMPANION FIRST: retain current CRM system of record and permissioned CSV shadow import, because code breadth is not replacement parity and customer integration rights are unknown. Reject fourth CRM engine. Revisit after repeat paid workflow, actual source rights and customer-signed parity/rollback.

ADR 002 DETERMINISTIC ACTION AUTHORITY: LLM only extracts/drafts authorized facts; tenant, suppression, hard budget, inventory freshness, money, lock and spend decisions deterministic. Reject prompt-only safety or provider failure as success. Tradeoff: human effort and fewer automated actions, measured before autonomy.

ADR 003 EVIDENCE LEDGER/OUTBOX: versioned event envelope and per-event payload with tenant/source/idempotency, atomic command/outbox and inbox receipts. Preserve current canonical tables after parity review. Reject deleting old route generations without client contract evidence. Migration not approved; PostgreSQL clean bootstrap/races required.

ADR 004 UNKNOWN IS VISIBLE: absent current source, legal policy, cost tariff or attendance/cash evidence blocks related claim/action; UI distinguishes missing from zero. Reject hardcoded certifications, confidence and fabricated normalized amounts. Tradeoff: lower apparent conversion/automation but honest decision trail.

ADR 005 ONE COUNTRY/ONE WORKFLOW: IN CP missed-visit companion is a provisional implementation-fit choice, not validated demand. No geography expansion before rights, three renewals, sustainable contribution/support and evidence completeness. Revisit if another accessible paid buyer produces stronger evidence.
