# Actual Recovery HTTP runtime contract

Stage120 rebuilds the corrected API from committed source `44e0e28` using the production Dockerfile, verified1146raw Git blobs and the pinned base/locked dependencies. Candidate image `sha256:117021e3e9781e2be4da6957336996f488a430b69e0017047e6d9506b583eb1c` passes1142packaged-file hashes,99production pins/pip consistency, nonroot UID999, Python3.11.18, native Tesseract/Poppler invocation, actual isolated import/lifespan and background-startup rejection. Those isolated checks retain their no-network/read-only/no-source-mount scope.

The actual image CMD `/app/entrypoint.sh` then runs without override or application-source mounts. It uses production/recovery_preview, documented CSV CORS input, fresh synthetic signing keys, no provider credentials, live actions/startup DDL/startup migrations disabled, one API process and the existing owned populated synthetic PG/Redis services. Its existing readonly Alembic-head check precedes normal Uvicorn startup. The normal process reaches DB/Redis connectivity readiness. This does not establish column/default semantics, full data recovery or release readiness.

The API has a read-only root, bounded resources and only an owned internal Docker network, with no published API port. A separate fixed-target test relay bridges host127.0.0.1 to that API; it holds no application credentials and has bridge plus owned internal connectivity. Its network configuration is not universal system/native-I/O isolation. No database reset/replacement, migration runner, task consumer, live provider, account, push or deploy action occurs.

The first repaired-image run reached readiness and passed5conditions, but its docs request received404 from the relay's own prefix filter. That failed6case result remains `recovery-image-http-env-repaired-20261206.json`; it is not API docs-gate evidence. The relay now forwards ordinary origin-form paths to its fixed API target. The final9case run also requires the API's actual `FEATURE_OUTSIDE_ACTIVE_SURFACE` JSON code for every503, preventing relay error responses from satisfying that assertion.

Final real HTTP checks:

- Liveness/readiness return200; database and cache report ok.
- Docs, registration, trailing queue alias, wrong queue method and legacy direct execution return503 with the API denial marker.
- Workspace discovery and canonical queue require authentication and return401 without credentials.
- All9responses have no-store. Unsupported POST requests carry invalid JSON and are denied by the active surface. No live send is attempted.

Evidence is in `recovery-shipping-env-build-20261206`, `recovery-shipping-env-isolated-20261206`, `recovery-shipping-env-review-20261206`, `recovery-image-http-transparent-relay-20261206` and `recovery-shipping-env-http-review-20261206`. The final independent review compares current committed API, packaged files, dependency/image identity, runtime case names/status/API marker/configuration/current checker hashes, artifact hashes and current container/network absence. API/relay/network/private Temp cleanup and existing lab service preservation pass. Build context is removed; the owned local candidate image and normal caches remain for further checks.

No application/frontend code changes occur in this stage; the API fix is stage119. There is no new frontend build/browser, provisioned login/session/workspace data journey, worker-task/provider acceptance, complete full V6 result, load/recovery/operator/business/rights or shipping_accepted promotion. The previous complete-V6 attempt was interrupted without final totals. Source inspection identified real login auto-selecting the returned organization while the previous mock omitted it; that explicit workspace-choice gap must be reproduced/repaired next. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED.
