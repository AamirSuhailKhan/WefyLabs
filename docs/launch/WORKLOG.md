# V6 implementation worklog

8 November 2026: user explicitly adopted V6 and authorized continuous local implementation. Base 1179b24e2ea2613fcfe72837b809bbd1c41879a6. Created launch/v6-hardening; retained pre-existing settings/audit/scratch changes. Remote remains BeetleLabs; no push/deploy. First task: replay tenant and trust failures, fix business-layer scope, verify negative and authorized controls.

## First security/trust increment

Reproduced comparison read, foreign price-book write and unsupported trust responses with3tests/6assertion failures. Fixed server-derived tenant predicates, all-or-nothing comparisons including legacy aliases, draft/parent/unit price-book checks, UNKNOWN security evidence, truthful PARTIAL erasure with local email removal/soft suppression and consent withdrawal. Removed fabricated audit-on-read. Retests caught and corrected status-constraint and UUID-type errors. Final security-after-v3:3passed; existing related API suites:13passed. Erasure remains PARTIAL for linked systems/legal retention/providers; no certification or production validation. Next: matching/FX correctness and adjacent ownership tests.

## Tenant adjacency, strict matching and actual PostgreSQL

Commit49320a2 repairs foreign profiles, reverse listing/lead exposure, feedback writes and price-book parent scoping. Four adjacent regressions passed. Matching red4 failures became5 unit passes and2 real PostgreSQL HTTP passes; combined14 V6 tests passed after isolating known synthetic rate fixtures and PostgreSQL savepoints. Existing related34 tests passed (matching-final-related.xml). Hard constraints do not reintroduce rejected listings, FX snapshots require dated provenance, stale/unknown FX blocks affordability, AED normalization is null when unknown, unsupported confidence is null, simulations no longer persist buyer overrides. No default market rate is trusted.

Docker Desktop started locally. Labelled loopback PostgreSQL16/Redis7 created from free local Docker images; plain Postgres lacked required vector extension. A separate pinned pgvector/Postgres16 instance migrated from zero to0058 with410model tables present (411includingAlembic). Prior partially migrated instance retained, no records dropped. Schema comparison reports493 differences (mostly indexes/legacy columns); parity NOT green, defaults not yet compared. Runtime credentials remain ignored in runtime.local.json.

Calendar baseline3tests/7failures reproduced overlapping holds on separate PostgreSQL connections and fabricated Microsoft outcomes. After per-broker row locking and provider fail-closed changes,3tests passed; API idempotency and unvalidated no-show checks in progress. No hosted/provider/customer action performed.

## Calendar and membership increment

Calendar overlap race now serializes on the broker row in PostgreSQL; owned release required. Microsoft missing credentials, HTTP failures and missing provider IDs fail closed (mocked HTTP contract, no provider calls). Tenant-scoped, namespaced booking idempotency prevents foreign response disclosure; uncalibrated no-show endpoint is disabled by default, and booked response explicitly does not assert buyer confirmation. Added real organization memberships to synthetic fixtures. Membership revocation and distinct organization IDs reproduced two failures; explicit get_current_tenant dependencies on matching/inventory/compliance routers fix both, including workspace header validation. Combined21 V6 PostgreSQL tests passed;39 existing calendar/compliance tests passed with2 pre-existing duplicate recommendation operation-ID warnings. Consent red tests next.
