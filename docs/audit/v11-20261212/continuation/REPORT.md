# V11 continuation | Commission evidence and timeout investigation

Started 12 December 2026, Asia/Calcutta. [Source checkpoint](checkpoint.json) and [changed files](changed-source.json). Original V11 artifacts retain their original meaning. All 14 previous source changes and 1,456 frozen backend inputs matched at resume. The ignored backups/v11/continuation.zip covers the previous changes and Deals page. The previously unchanged web verification runner is in the original tree.zip. To roll back this increment only, compare against those versions and remove only newly introduced helper and spec files. No schema rollback.

## Confirmed behavior and decisions

| ID | Evidence before | Change and postcondition |
| --- | --- | --- |
| V11-FIN-05 P0 | v11-manual-before reported PAID for a receipt explicitly marked unverified with the UI's stock note | Draft reference and notes now start empty. An explicit unverified receipt cannot be promoted by evidence keywords. The UI uses returned status and no longer offers human provider confirmation. |
| V11-FIN-06 P1 | v11-detail-before returned null for a zero net commission and reviewed provenance after a reversal | Preserve zero. The generated allocation records its gross or net basis. Clear current review metadata and payment mode on reversal and retain audit history. Detail derives manual review from a paid receipt with matching audit evidence. |
| V11-FIN-07 P1 | v11-detail-before accepted an unknown allocation basis | Validate supported bases, percentage totals and supplied amount totals and reject review-only fields before commission creation. Keep old percentage aliases. |
| V11-CI-01 P2 | Earlier two-worker runs had variable 45-second failures | Add optional per-phase profiles and allow xdist on the six-case reproducer. The full-suite deadline is unchanged. Root cause remains open. |

## Contract and compatibility

An omitted provenance field retains the existing legacy reviewed-note behavior for authorized reviewers. The explicit MANUAL_UNVERIFIED field always takes precedence. Legacy split_amount is interpreted as net because the existing lifecycle fixture records two 95,000 shares on a 190,000 net and 200,000 gross commission. The generic amount follows the supplied split basis. Amount columns must reconcile when supplied. Per-recipient contractual entitlement, historical data remediation, independent verification of manual notes and automated provider receipt ingestion remain outside this proof. The detail API no longer treats a payment-mode label as evidence. Review historical provider-labelled rows independently. No data was bulk rewritten.

The frontend ignores late detail responses after navigation and clears transferred state when reopening a deal. This prevents stale details from replacing newer selections. The receipt action distinguishes recorded, reviewed and ambiguous responses. The dedicated spec tests the draft and response mapping. Full browser exercise of the Deals route remains outside the approved preview surface.

## Executed regressions

[Three initial failures](../../../neon/evidence/v11-detail-before.xml) and [explicit unverified failure](../../../neon/evidence/v11-manual-before.xml). The [updated HTTP and service selection](../../../neon/evidence/v11-detail-after.xml) passed 20 with one deprecation. The [PostgreSQL clone](../../../neon/evidence/v11-detail-pg.xml) verified separate-session recording and settlement, duplicate-reference exclusion and outbox interruption rollback. The [web checks](../../../launch/evidence/v11-detail-web.json) passed type checking, 157 specs across 47 suites, lint and production build. The web snapshot now explicitly includes new spec files. Installed dependencies were reused. Browser and full-suite results are recorded separately.

## Timing evidence

[Phase CSV](phase-profile.csv) includes individual setup, call and teardown durations, cumulative CPU, peak worker RSS and scheduling counters. Both [serial](../../../launch/evidence/v11-profile-single.json) and [two-worker](../../../launch/evidence/v11-profile-dual.json) selections passed six cases. The largest recorded phase was 13.5732 s serial and 10.9966 s with two workers. Process high-water RSS was 408,196 KiB serial, and 300,020 and 356,464 KiB on the two workers. The captures differ in an unselected financial test file and overlapped other work. These observations do not prove a speedup or reproduce full-run resource conditions. Retain serial verification as the current baseline.

## Recovery verification on the updated source

The [Chrome run](../../../launch/evidence/v11-receipt-chrome.json) passed 112 checks on headless Google Chrome 158.0.8127.108. It recorded 80 API calls without mocking, zero external page requests and zero page errors. All 15 console entries were classified as expected negative probes or warnings. Two queue requests logged a disconnect and an abort. The [independent read-only audit](../../../launch/evidence/v11-receipt-chrome-invocation.json) passed 15 checks and the runner confirmed cleanup. See the [check list](CHROME_VERIFICATION.csv). Recovery preview excludes Deals. Its receipt form has automated specification coverage only. The browser used next start. Windows still reported EPERM while copying the standalone dependency link.

## Serial backend verification on 13 December

[Interrupted run](../../../launch/evidence/v11-receipt-backend-interruption.json) reached 41% before exit 255. Docker did not flag an out-of-memory kill. No JUnit or child summary survived. The invocation retains the last host state. Its matching container, volume and temporary directory were removed after evidence capture. The [retry](../../../launch/evidence/v11-receipt-retry-invocation.json) uses an identical 1,456-file manifest and the same harness.

## Linux standalone package

V11-WEB-01 has separate Linux evidence. The [offline attempt](../../../launch/evidence/v11-receipt-linux.json) could not fetch the Alpine package index. The [standard Dockerfile build](../../../launch/evidence/v11-receipt-package.json) used the same 284 hash-verified frontend inputs before Docker exclusions, the pinned Node base, npm ci and loopback URL arguments. It completed all 63 static pages. The [runtime probe](../../../launch/evidence/v11-receipt-package-smoke.json) used the resulting image by digest, its default entrypoint, UID 1001, a read-only root, all capabilities dropped and no external network. Inside that container, GET /login returned 200 HTML and all 16 linked scripts and one stylesheet returned nonempty responses with matching content types. The container was removed. This covers standalone startup and login assets only. Windows junction tracing remains a host limitation. No live API or provider was used in this probe.

The [build log](../../../launch/evidence/v11-receipt-package.log) reports 11 moderate npm findings across the installation. Runtime exposure and remediation are unassessed. No automatic dependency upgrades were applied.

## Final result and continuation checkpoint

The [pinned serial retry](../../../launch/evidence/v11-receipt-retry.json) completed in 4,408.48 pytest seconds. Python 3.11.18 matched 108 locked distributions. Of 4,039 collected tests, 3,986 passed and 53 skipped with zero failures, zero errors and 25 warnings. [Skip identities and reasons](SKIPPED_TESTS.csv) matched the previous serial run exactly. The full two-worker failures remain open. [Closure](closure.json) confirms matching hashes for 1,456 backend files, 1,148 API build files, 284 frontend files and the nine continuation changes. These sets overlap. Owned test resources were cleaned up.

Next local action is to compare full-suite worker setup and teardown times under isolated resource limits while retaining the original deadline. Review historical manual provenance and allocation contracts before any data changes. Existing paid receipts were not rewritten. Hosted Neon still requires an administrator-approved disposable target, identity and spending ceiling via ignored configuration and authorization files. Share paths only. L0 RED / L1 BLOCKED / L2 EXTERNAL_BLOCKED. No deployment or commercial authorization.
