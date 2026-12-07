# Eight reproduced/partial P0 findings plus two unproven release risks

- V5-S4-001 — BROKEN: Rejected candidates re-enter legacy recommendation output; `apps/api/app/modules/recommendation/service.py:89-100`; evidence in finding_register.jsonl.
- V5-S4-002 — BROKEN: Legacy recommendation confidence and AED normalization misrepresent output; `apps/api/app/modules/recommendation/service.py:133-137`; evidence in finding_register.jsonl.
- V5-S4-003 — BROKEN: Unknown currency silently converts to AED at parity; `apps/api/app/modules/property_recommendation/currency_converter.py:42-50`; evidence in finding_register.jsonl.
- V5-S4-004 — BROKEN: FX error falls back to comparing incompatible currency magnitudes; `apps/api/app/modules/property_recommendation/hard_filter.py:76-80`; evidence in finding_register.jsonl.
- V5-S5-001 — BROKEN: Authenticated tenant A reads tenant B listing comparison; `apps/api/app/modules/recommendation/service.py:187-198`; evidence in finding_register.jsonl.
- V5-S5-002 — BROKEN: Authenticated tenant A inserts into tenant B price book; `apps/api/app/modules/inventory/router.py:321-330`; evidence in finding_register.jsonl.
- V5-S8-001 — BROKEN: Security-status endpoint returns hardcoded compliance and tenant-isolation assurances; `apps/api/app/presentation/api/v1/compliance.py:53-64`; evidence in finding_register.jsonl.
- V5-S8-002 — PARTIAL: Forget endpoint claims successful anonymization while lead email remains; `apps/api/app/presentation/api/v1/compliance.py:149-185`; evidence in finding_register.jsonl.
- SUSPECTED/UNKNOWN: all-path queued STOP suppression, ISSUE-011/018; selected opt-out test is insufficient.
- SUSPECTED/UNKNOWN: webhook account/replay/ordering binding, ISSUE-019; selected HMAC test is insufficient.
