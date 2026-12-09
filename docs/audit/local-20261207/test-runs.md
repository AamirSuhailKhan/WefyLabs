# Test Runs

BASELINE-001: clean da43e76; local implementation audit begun 7 December 2026 (Asia/Calcutta).
Current results are pending; historical reports are not current verification.

- baseline-routes: PASS; exit 0; 34.84s; see baseline-routes.log

- results-date-reproduction: FAIL; exit 1; 35.68s; see results-date-reproduction.log

- secret-scan: PASS; exit 0; 43.12s; see secret-scan.log

- dependency-audit: BLOCKED; exit 124; 120.12s; see dependency-audit.log

- migrations: FAIL; exit 1; 0.86s; see migrations.log

- baseline-web: PASS; exit 0; 300.92s; see baseline-web.log

- baseline-backend: FAIL; exit 15; 483.58s; see baseline-backend.log

- migrations-retry: PASS; exit 0; 171.63s; see migrations-retry.log

- chrome-workflows-baseline: PASS; exit 0; 355.76s; see chrome-workflows-baseline.log

- backend-lint: FAIL; exit 1; 0.28s; see backend-lint.log

- ci-contract-baseline: FAIL; exit 1; 0.3s; see ci-contract-baseline.log

- install-locked-web: FAIL; exit 1; 107.14s; see install-locked-web.log

- ci-contract-final: PASS; exit 0; 0.3s; see ci-contract-final.log

- ci-smoke: FAIL; exit 1; 1.5s; see ci-smoke.log

- install-locked-web-online: PASS; exit 0; 76.29s; see install-locked-web-online.log

- ci-smoke-retry: FAIL; exit 1; 8.12s; see ci-smoke-retry.log

- dependency-audit-public: FAIL; exit 1; 16.67s; see dependency-audit-public.log

- prepare-cross-spawn-fix: PASS; exit 0; 4.41s; see prepare-cross-spawn-fix.log

- dependency-audit-root: FAIL; exit 1; 4.54s; see dependency-audit-root.log

- fix-root-shell-quote: PASS; exit 0; 4.1s; see fix-root-shell-quote.log

- install-declared-lint-tools: PASS; exit 0; 15.3s; see install-declared-lint-tools.log

- baseline-v6: FAIL; exit 1; 1056.84s; see baseline-v6.log

- registry-shell-quote: PASS; exit 0; 2.15s; see registry-shell-quote.log

- ci-smoke-owned-images: FAIL; exit 1; 293.93s; see ci-smoke-owned-images.log

- focused-results-fix: PASS; exit 0; 30.62s; see focused-results-fix.log

- fix-root-lock: PASS; exit 0; 2.12s; see fix-root-lock.log

- shell-quote-regression-before-install: FAIL; exit 1; 1.36s; see shell-quote-regression-before-install.log

- image-build-current: PASS; exit 0; 100.97s; see image-build-current.log

- install-final-node: PASS; exit 0; 138.03s; see install-final-node.log

- install-final-root: PASS; exit 0; 21.1s; see install-final-root.log

- ci-smoke-final: PASS; exit 0; 208.46s; see ci-smoke-final.log

- dependency-regressions-final: PASS; exit 0; 0.62s; see dependency-regressions-final.log

- dependency-audit-root-final: PASS; exit 0; 5.11s; see dependency-audit-root-final.log

- dependency-audit-web-final: FAIL; exit 1; 11.69s; see dependency-audit-web-final.log

- prepare-eslint-advisory-fixes: PASS; exit 0; 17.61s; see prepare-eslint-advisory-fixes.log

- dependency-audit-prepared-eslint: FAIL; exit 1; 7.4s; see dependency-audit-prepared-eslint.log

- chrome-extended: FAIL; exit 1; 265.87s; see chrome-extended.log
