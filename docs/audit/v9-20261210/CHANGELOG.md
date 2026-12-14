# V9 changes

- Modified apps/api/app/common/config/validated_settings.py: canonicalize Neon hostnames centrally so absolute DNS spelling preserves verified TLS, transaction pooler and direct migration restrictions. Six added lines; no migration/schema/product policy edits.
- Added apps/api/tests/test_neon_endpoint_boundaries.py: four offline connection-configuration regressions, no DNS or hosted calls.
- Added docs/audit/v9-20261210 and fresh uniquely labelled evidence under docs/neon/evidence and docs/launch/evidence. Earlier evidence is retained.
- Pre-existing ten tracked modifications and source files are separately preserved by SOURCE_CHECKPOINT.json and the ignored worktree archive.
- Rollback: reverse only the six added normalizer lines and remove the new regression file if deliberately backing out this fix; preserve every pre-existing hunk and all evidence. No database rollback is needed. Do not reset the worktree.
- Added scripts/audit/v9_neon_runtime.py: repeatable exact-manifest working-tree image startup check using the existing owned API helper; nine real HTTP assertions pass. It requires successful WORKING_TREE build evidence, current file hashes and local ownership.
