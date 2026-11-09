# Recovery workflow and accessibility evidence

9 November 2026. The supervised recovery surface has four screens: owner queue/import, lead and exact-action review, visits/evidence, and results/trust. A narrow guest response page accepts a purpose-bound one-use capability. The rest of the legacy dashboard remains outside this scoped UX verification.

[recovery-browser.json](evidence/recovery-browser.json) records25 passing checks on a frozen production Next frontend with real loopback API, PostgreSQL, Redis and Celery. Synthetic JWTs authenticate persisted members; there are no API/auth mocks. The transport, consent and buyer-reply fixtures are explicitly synthetic. The run covers an empty queue, reconciled permissioned import, canonical draft/review/worker receipt, reply, eligible property, booking, guest confirmation, attendance self-report after actual start, contradictory agent evidence, aggregate report/export, foreign-tenant404, agent403,375px layout and offline/reconnection. It proves no independent physical attendance or external delivery.

Browser failures drove actual repairs: qualification membership used the wrong workspace, readiness inspected a different provider, dispatch omitted current policy, initial booking hid its stored SIMULATED state, a hardcoded review-policy version hid new proposals, and navigating to a second fragment token retained the first guest response. The guest page now resets and aborts stale preview requests on fragment/history changes, prevents a prior response from updating the new link, and waits until appointment start for attendance answers. Unknown mutation outcomes instruct the user to refresh before retrying.

## Automated accessibility scan

Run `node scripts/launch/browser_accessibility.mjs` after the synthetic scenario, while its API/web processes are running. The script uses the installed locked axe-core4.14.0 dependency and real rendered Edge pages. It selects WCAG2 A/AA,2.1 A/AA,2.2 AA and best-practice tags without suppressing rules. The method follows the [axe-core API](https://github.com/dequelabs/axe-core/blob/develop/doc/API.md).

[recovery-accessibility.json](evidence/recovery-accessibility.json) records six scanned states: populated recovery queue, expanded permissioned-import form, lead review, visits/evidence, results/trust and invalid guest link. Each has zero automated violations and zero incomplete rule findings. Each fits320px and375px viewports without document-level horizontal overflow. The recorded first-Tab probe captures the actual focused element and computed outline. These are scoped measurements at the recorded source hash, not a full conformance certificate.

The scan does not cover every dynamic state, valid guest form, keyboard-only completion, screen-reader narration,200%/400% zoom, forced colours, custom device settings, translation quality or assistive-device combinations. Those checks remain OPEN. Neither zero axe findings nor a viewport screenshot establishes full WCAG compliance.

Recovery navigation and controls have semantic names, explicit form labels, visible focus styles, loading/status/error feedback and accessible403/offline states. Unrelated copilot/command controls are hidden on recovery/guest routes. The app preserves a recovery session when the session service times out and offers retry. This does not certify the wider product navigation or all legacy controls.

Screenshots under `evidence/recovery-browser/` show actual synthetic UI. One-use link fields are masked. No customer data or external account is used. Current unresolved UX gates include complete role/state coverage, entitlement-exhausted flows once enforcement is wired, import reversal, native-language review and manual assistive-technology testing.
