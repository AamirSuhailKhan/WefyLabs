# Fresh v5 evidence index

Canonical report: [A–AF blueprint](31_final_decision_and_blueprint.md). Statuses preserve limitations; historical docs outsidev 5 are not fresh proof.

- Stage 0: [COMPLETE_WITH_LIMITATIONS](../v5_stage0/00_snapshot_and_environment.md); limitations: Docker/production runtime unverified

- Stage 1: [COMPLETE_WITH_LIMITATIONS](01_architecture_map.md); limitations: PostgreSQL bootstrap and model parity require unavailable Docker; Auth absence and dead-code flags are candidates, not proven defects

- Stage 2: [COMPLETE_WITH_LIMITATIONS](02_feature_truth_matrix.md); limitations: Per-feature runtime, UI binding and test assertion quality require subsequent tracing

- Stage 3: [COMPLETE_WITH_LIMITATIONS](03_value_chain_trace.md); limitations: Six failure traces are source-level contracts; local regressions and global path coverage pending

- Stage 4: [COMPLETE_WITH_LIMITATIONS](04_deep_dive_inspections.md); limitations: Ownership hypotheses awaiting Stage 5 tests; PostgreSQL races and live providers unverified

- Stage 5: [COMPLETE_WITH_LIMITATIONS](05_security_and_tenancy.md); limitations: Not exhaustive authorization proof for all routes, jobs, caches, vector search or files; Secret candidates unvalidated; Dependency advisory reachability untested

- Stage 6: [COMPLETE_WITH_LIMITATIONS](06_test_reality.md); limitations: SQLite/Python 3.14 Windows baseline is not PostgreSQL/Python 3.11 Linux proof; Single run cannot establish flakiness or exhaustive security coverage

- Stage 7: [COMPLETE_WITH_LIMITATIONS](07_gap_register_and_tech_debt.md); limitations: Effort/customer economics are unvalidated assumptions; Verification tasks are not proven defects

- Stage 8: [COMPLETE_WITH_LIMITATIONS](08_compliance_in_code.md); limitations: Legal applicability/effective-clause reconciliation not signed off; No global compliance certification; Selected technical tests do not cover all send/retention paths

- Stage 9: [COMPLETE_WITH_LIMITATIONS](09_competitors_and_weaknesses.md); limitations: No competitor trial/independent performance benchmark; Customer reports sparse/identity and frequency unverified; Dynamic/quote pricing and country rights remain unknown

- Stage 10: [COMPLETE_WITH_LIMITATIONS](10_segments_wedges_and_switching.md); limitations: All segment/wedge scores are explicit assumptions; Buyer WTP and founder reach unverified; Provisional country/wedge subject to global stages

- Stage 11: [COMPLETE_WITH_LIMITATIONS](11_paid_mvp_spec.md); limitations: Conditional proposed design, not implemented/validated MVP; Pilot WTP, cohort size and legal/provider permissions unverified

- Stage 12: [COMPLETE_WITH_LIMITATIONS](12_pricing_and_unit_economics.md); limitations: No active contracts/catalog/customer cost or WTP evidence; Most model inputs explicit assumptions; Provider/FX/tax/account terms unverified

- Stage 13: [COMPLETE_WITH_LIMITATIONS](13_roadmap_and_issues.md); limitations: Estimates and schedule are proposed; no application changes or issue creation; Buyer/provider/legal dependencies unverified

- Stage 14: [COMPLETE_WITH_LIMITATIONS](14_redteam_and_founder_decision.md); limitations: No buyer experiment conducted; Verdict provisional until stages 15–31

- Stage 15: [COMPLETE_WITH_LIMITATIONS](15_global_market_atlas.md); limitations: 25 profiles remain incomplete; no claim of 20 decision-grade studies; Full ISO OBP export and active eligible-firm counts not verified

- Stage 16: [COMPLETE_WITH_LIMITATIONS](16_global_TAM_SAM_SOM_WTP.md); limitations: Actual TAM/SAM/SOM and WTP not estimable; Scenarios are hypothetical and capacity inputs unvalidated

- Stage 17: [COMPLETE_WITH_LIMITATIONS](17_global_jobs_and_research.md); limitations: No observed buyer journeys or volumes; Ranking driven by explicit assumptions; founder reach unknown

- Stage 18: [COMPLETE_WITH_LIMITATIONS](18_global_competitor_benchmark.md); limitations: No competitor trial; feature-level capability remains vendor claimed/unknown; Full API/contract/onboarding and reliability quality not independently verified

- Stage 19: [COMPLETE_WITH_LIMITATIONS](19_competitor_claims_and_reviews.md); limitations: Sparse convenience sample; no prevalence or independent reviewer identity proof; No head-to-head test conducted

- Stage 20: [COMPLETE_WITH_LIMITATIONS](20_global_integrations_feasibility.md); limitations: Many region-specific portal terms/access remain unknown; No connector/provider live test or commercial approval

- Stage 21: [COMPLETE_WITH_LIMITATIONS](21_white_space_and_innovation.md); limitations: Opportunity benefits/economics untested; PRDs proposed; No claim of unique inventions or shipped new capabilities

- Stage 22: [COMPLETE_WITH_LIMITATIONS](22_ai_agent_and_evaluation.md); limitations: 108 fixtures created, zero LLM/provider evaluations; Language review and actual task quality/cost unverified

- Stage 23: [COMPLETE_WITH_LIMITATIONS](23_data_trust_and_revenue_proof.md); limitations: Schema and DB/API proposal not implemented; Full runtime transition, ownership and evidence validation pending

- Stage 24: [COMPLETE_WITH_LIMITATIONS](24_world_class_product_ux.md); limitations: Proposed UX not implemented or observed; Accessibility/mobile/RTL task checks not run

- Stage 25: [COMPLETE_WITH_LIMITATIONS](25_localized_monetization.md); limitations: All geo offers/FX/labor/most costs hypothetical; Actual merchant rails/taxes/account fees not verified

- Stage 26: [COMPLETE_WITH_LIMITATIONS](26_global_compliance_gates.md); limitations: Primary research incomplete; no legal sign-off in any jurisdiction; Proposed fail-closed config not implemented; all rollout gates RED

- Stage 27: [COMPLETE_WITH_LIMITATIONS](27_migration_switching_and_moat.md); limitations: No actual migration or incumbent customer switch; Defensibility and posture economics unvalidated

- Stage 28: [COMPLETE_WITH_LIMITATIONS](28_global_go_to_market.md); limitations: No actual prospect identities, outreach, pilot or payment; Founder distribution/CAC and commercial proof unknown

- Stage 29: [COMPLETE_WITH_LIMITATIONS](29_scalability_sre_and_finops.md); limitations: Production/PG/Redis/load/restore/chaos not verified; SLOs and runbooks proposed, no advertised SLA

- Stage 30: [COMPLETE_WITH_LIMITATIONS](30_expansion_capital_and_scenarios.md); limitations: Financials all hypothetical; actual company cash/tax/funnel unknown; No country legally/commercially launch-ready; no actual renewal

- Stage 31: [COMPLETE_WITH_LIMITATIONS](31_final_decision_and_blueprint.md); limitations: Commercial/customer/provider/legal evidence unavailable; market research depth incomplete; Actual TAM/WTP/cost/ROI unknown; all forward scenarios hypothetical; Stage 32 application fixes await scoped approval; release blocked


## Executed evidence and generated contracts

Baseline backend: backend_suite_invocation.json, backend_suite.log/xml, backend_test_results.csv; supplemental: backend_supplemental.*. See Stage 6 before interpreting.

Audit reproductions: test_v5_regressions.json/log, test_v5_security.json/log, test_v5_compliance.json/log; source tests in tests/audit. Passing reproduction means unsafe current behavior exists.

Contract-only checks: contract_checks_result.json (9 passed); initial date-format failure preserved contract_checks_initial_result.json. Command: uv run --no-project --with "jsonschema[format-nongpl]==4.26.0" python scripts/audit/v5_contract_checks.py. Does not invoke application/model/provider.

Feature truth 93; opportunity 111; competitor 33; named battlecards 15; gap hypotheses 33 and actualreports 8; directory 249; focusedcountry profiles 25 incomplete; marketcells 75/WTPcells 150; geocost 90; AIcases 108 andmodel runs 0; strict event variants 21; top issues 30+secondary 2.

Source retrieval type and exact captures: SOURCES.csv + web_evidence/. Unknowns: unknowns.csv. Findings: finding_register.jsonl includes Stage 0 and freshv 5 only; historic canonical register preserved.

Design-only execution assets: top 15_prds.md, architecture_decisions.md, api_contracts_proposed.json, workflow_event.schema.json, jurisdiction_policy_proposed.json, pilot_agreement_outline.md, pilot_report_template.md, operations_runbooks_proposed.md. No proposed contract claimed mounted.

Audit generators: scripts/audit/v5_stage*.py plus v5_reports/global_data/backlog_data/ledger. Safe baseline runner and network/environment guards documented in Stage 0/6. No live external account action.
