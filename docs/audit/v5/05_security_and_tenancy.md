# Stage 5 — Security aur tenant isolation

## Bottom line

- **Decision: production aur paid pilot both `NOT READY` until reproduced P0 tenant defects are fixed and regressions pass for safe behavior.**
- Real mounted HTTP + real synthetic JWT signature/expiry/broker lookup + real in-memory SQLite rows reproduced **cross-tenant read and write**. No auth service was mocked.
- Tenant A read tenant B's private listing details via POST `/api/v1/recommendations/compare` (200).
- Tenant A inserted a price-book entry into tenant B's book via POST `/api/v1/inventory/price-books/{id}/entries` (201), persisted in DB.
- Controls also passed: scoped foreign-project read returned 404; global email opt-out blocked WhatsApp; valid HMAC accepted and tampered/missing HMAC rejected.
- Backend lockfile scan: 99 dependencies, zero reported advisories at scan time. Frontend audit: six moderate **package findings associated with one advisory**, not six distinct proven exploits.
- Four secret-shaped code/test candidates identified by path/type only; validity unknown. No secret values recorded or printed.
- Remaining routes, background jobs, vector/cache/file boundaries are not globally certified by five tests.

## Reproducible local authorization evidence

Command `python scripts/audit/v5_run_tests.py --pattern test_v5_security.py`.

Actual summary: **`Ran 5 tests in 79.397s` / `OK`**. JSON `test_v5_security.json`; full log `test_v5_security.log`; test source `tests/audit/test_v5_security.py`.

Tests create separate tenants, brokers, projects, books and listings. JWT uses deliberately synthetic test settings and real verification code; no production keys or customer records. Only `get_db` is overridden to the ephemeral SQLite session. Application routes, authentication, ORM queries and commits are real. Token has no `jti`, so revocation behavior is not exercised; no claim of revocation coverage. SQLite does not reproduce hosted PostgreSQL RLS; the demonstrated application authorization defects are real in this supported local backend. Hosted RLS mitigation, if any, remains `UNKNOWN` and must not substitute for application checks.

| Test | Observed result | What it proves |
|---|---|---|
| `test_authenticated_a_cannot_read_b_inventory_project` | 404 | This scoped project-read endpoint rejects the tested foreign ID |
| `test_reproduces_authenticated_a_reading_b_property_comparison` | 200 with both foreign IDs/private titles | Reachable cross-tenant application read under valid A identity |
| `test_reproduces_authenticated_a_writing_b_price_book_entry` | 201; foreign-book entry exists in DB | Reachable cross-tenant application write under valid A identity |
| `test_global_email_opt_out_blocks_whatsapp` | permitted false | Global denial checked before channel-specific grant for this guard call |
| `test_meta_signature_rejects_invalid_and_accepts_valid_synthetic_body` | valid true, tampered/missing false | Pure HMAC primitive for these synthetic cases; not provider tenant routing or replay proof |

Passing bug-reproduction tests mean the unsafe behavior was observed. Stage 32 repair tests must assert **no foreign rows returned** and **no foreign book mutated**, fail before and pass after the fix.

## Release blockers — full schema in findings register

**V5-S5-001, P0, confidence H, `BROKEN`:** `apps/api/app/modules/recommendation/service.py:187-198`, `PropertyRecommendationService.compare_properties`, invoked by `router.py:83-96`. Query uses listing IDs only; org/broker scope and soft-delete/visibility checks absent in this query. Earlier duplicate-route ordering actually selected the legacy comparison contract (response contains `compared_count` and `properties`). Customer impact: foreign private listing disclosure to authenticated tenant. Action `FIX`; **ASSUMPTION 1–2 dev-days**; dependencies canonical route contract, tenant/legacy-membership policy, scoped Stage 32 approval. Add tests for mixed-own/foreign IDs, all-foreign IDs, deleted/private listing and empty set. No production exploitation performed.

**V5-S5-002, P0, confidence H, `BROKEN`:** `apps/api/app/modules/inventory/router.py:321-330`, `add_price_entry`; `inventory/service.py:546-563`, `PriceBookService.add_entry`. Router authenticates broker then passes only requested book ID and caller data. Neither this service method nor router checks book ownership; unit ID parent ownership also needs coverage. Customer impact: foreign price-book integrity compromise. Action `FIX`; **ASSUMPTION 1–2 dev-days**; dependencies parent ownership contract, safe before/after regression, scoped approval. Validate org, book/project/unit lineage and allowed draft/publish state in the same transaction.

Other suspected gaps from Stage 4 — profile-by-lead lookup, cross-org price-book create/supersede, hold releases and feedback ownership — require additional dedicated local tests. They are **not promoted to proven exploits** by the two reproduced routes.

## Security control review and explicit unknowns

| Area | Source / performed check | Status and remaining scope |
|---|---|---|
| Auth/JWT | `dependencies.py:57-134`; actual signed request exercised | `TEST_VERIFIED` for valid local identity path; expired/forged tokens, revocation, OAuth state, session fixation not covered by these five tests |
| Tenant guard | `infrastructure/security/tenant_guard.py:29-65` rejects mismatched entity ownership | `CODE_IMPLEMENTED`; existence does not prove universal invocation, as reproduced routes demonstrate |
| RBAC | Full nested dependency graph in Stage 1; route-level role tests pending | `UNKNOWN` across every action. Authenticated broker is not automatically entitled finance/admin actor |
| CORS/headers | `main.py:200,207-209` wires headers and settings-driven credentialed CORS | `CODE_IMPLEMENTED`; actual deploy origins/CSP/cookie settings `UNKNOWN`; no claim of wildcard vulnerability without effective config |
| Rate limiting | `dependencies.py:29-53` distributed limiter with test/dev behavior | `CODE_IMPLEMENTED`; distributed failure behavior and abuse resistance untested |
| Webhooks | HMAC primitive test + `canonical_service.py:114-179` source | `TEST_VERIFIED` primitive only; replay, account mapping and alternate providers still need integration tests |
| Consent/STOP | Real DB cross-channel guard test | `TEST_VERIFIED` scoped guard; global queued legacy/task cancellation `UNKNOWN` |
| SSRF | `common/security/ssrf_protection.py:58-134` URL helper; DNS failure allowed in helper | `CODE_IMPLEMENTED` utility only. Search found its definition but no other direct `validate_outbound_url` call; actual outbound call-site protection `UNKNOWN`. No SSRF exploitation claimed |
| Uploads | `communication/media_handler/media_service.py:71-100` size/type validation, scanner and private storage calls | `CODE_IMPLEMENTED`; MIME spoof/polyglot/archive bomb/AV unavailable behavior and ownership require local cases. Filename-guessed MIME alone is insufficient proof |
| Logs/PII | Actual HTTP traces observed redaction, sometimes UUID fragments classified as phone numbers | `PARTIAL`; full prompt/message/exception/history scan and retention access unresolved |
| Cache/vector/background | Task/import inventories created | `UNKNOWN` exhaustive org scoping, query joins, cache keys, embeddings, retries and system operations. Do not certify universal isolation |
| Database RLS | No production database inspected | `UNKNOWN`; cannot assume deployment policy compensates missing application checks |

The earlier `tests/test_tenant_isolation_security.py:35-47` returns a hand-picked mocked tenant list; `:74` manually raises its own 403. Those tests cannot demonstrate mounted authorization behavior. This audit uses actual HTTP and rows for the reproduced findings instead of carrying forward a broad “100% tenant isolation” claim.

## Dependency advisories — observed 7 November 2026

`python scripts/audit/v5_security_scan.py` recorded exact commands and raw public advisory responses in `security_scan_summary.json`, `pip_audit.json`, `npm_audit.json`. `pip-audit --no-deps --disable-pip -r requirements.lock.txt` checked 99 pinned Python dependencies; zero matches reported. This does not cover every installed package, source vulnerability or future advisory.

Frontend `npm audit --json` reported six moderate package findings: `minimatch` and five `@typescript-eslint` dependency ancestors, associated with one GHSA. The [maintainer advisory](https://github.com/advisories/GHSA-g3hv-75wg-m249), published 27 October and updated 4 November 2026, describes a glob-pattern amplification denial-of-service issue and lists a patched version. **Application exploitability not tested.** Prioritize dependency-path/runtime exposure review and compatible patch rather than `npm audit fix --force`. These are toolchain/dependency observations, not six demonstrated internet-facing attacks.

## Secrets and history

The scanner never reads private env/key/DB files and never emits matched key values. Four Google-key-shaped candidates remain **`SUSPECTED`**:

- `apps/api/smoke_test_ai_ocr.py:123` — Google API key shape.
- `apps/api/tests/test_ai_migration.py:148,159` — Google API key shape.
- `apps/api/tests/test_part8_final_integration.py:406` — Google API key shape.

`secret_candidates.csv` has path/type only; `secret_history_paths.log` has commit IDs and filenames from `git log --all -G ...`, no patches or matched lines. Regex candidates may be test fixtures; no attempt to validate credentials was made. If real, rotate/revoke through the owner and remove from current/history safely after coordination; no history rewrite performed. Pattern-only scans do not establish secret absence or capture every credential format.

## Exit

Stage 5 completed for prioritized source review and tested boundaries, with an explicit remaining-security-scope register. Both proven P0 routes block pilot/production readiness. Continue to full isolated suite execution in Stage 6, preserving failures rather than declaring certification.
