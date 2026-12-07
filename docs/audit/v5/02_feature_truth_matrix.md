# Stage 2 — Feature truth matrix

## Bottom line

- **Decision: capability count ko commercial readiness se separate rakhein.**
- 93 buyer-job rows mapped against fresh effective route inventory.
- Status totals: {'CODE_IMPLEMENTED': 88, 'UNKNOWN': 5}. `CODE_IMPLEMENTED` means mounted endpoint source only; service correctness, DB durability and usable UI are unproven.
- No row is `TEST_VERIFIED` merely because a nearby test exists or Stage 0 frontend tests passed.
- 3691 test functions statically inventoried; each has source line, assert count and mock-marker signal. A marker is not an assertion-quality verdict.
- Matching/availability/cash distinctions need Stage 3/4 tracing before a paid pilot recommendation.

## Reproduction and scope

`python scripts/audit/v5_stage2.py` creates the full prescribed `feature_truth_matrix.csv` plus `test_inventory.csv`. It reads actual source AST for model imports and test functions; it does not execute application tests or call providers.

Every row answers the 14 requested questions separately. Unknowns are deliberately retained: route-name matches establish a wired function, not a complete feature. Missing matches are `UNKNOWN`, never automatically `MISSING`. Frontend paths and test names are explicitly **candidates**; their bindings/assertions require inspection. Common endpoint names such as `send_message` may map multiple domain contracts and must be disambiguated before implementation.

## Commercial interpretation

Keep existing lead intake, tenant identities, inventory, action review and visit/commission ledgers where they pass scoped regressions. Do not expose all available routes as the MVP. Feature counts cannot prove customer adoption, a reason to switch, reliable delivery or willingness to pay.

Priority user jobs: import and reconcile a permitted inquiry; verify identity without accidental merging; retain explicit hard budget/location constraints; review one eligible action; stop immediately on reply/opt-out; book and independently evidence attendance; reconcile actual collected commission. These are `INFERRED` product priorities pending buyer research.

Schema evidence is conservative: direct model imports are recorded; models delegated through services and individual migration/table mapping remain `UNKNOWN` rather than inferred from similar names. Worker linkage and provider activation remain `UNKNOWN` per row. Stage 1 inventories support follow-up tracing.

## Exit

Stage 2 source matrix delivered with explicit uncertainty. Stage 3 now traces the linked journey and six failure cases. The earlier audit's 90.3% test-verified score is not carried forward.
