# Stage 10 — Segments, wedge aur switching test

## Bottom line

- **Decision: NARROW to a supervised companion hypothesis; no launch authorization or global winner established.**
- Provisional discovery target: **10–50-agent Indian CP/mandate brokerage with permissioned existing inquiries and enough scheduled visits to observe**.
- Provisional job: recover at-risk follow-through into independently evidenced attended visits, with no CRM migration and no revenue guarantee.
- India is selected for an initial experiment because current CSV/INR/CRM assets reduce implementation novelty, not because its TAM/WTP or founder access has been proven superior.
- UAE/US/Canada/UK/EEA/SEA/Australia remain candidates; final country selection waits for Stage 15–30 evidence and sensitivity.
- Current WefyLabs has **no convincing reason for a satisfied incumbent customer to switch today**, given reproduced defects and unproven commercial advantage.
- All score values are assumptions; neutral unknown pain/economics/reach must not be presented as measured customer research.

## Segment scorecard and sensitivity

Weights total 100: pain/frequency 20, economic value 20, founder reach 15, low friction 15, defensible difference 10, proof within 14 days 10, existing-code/regulatory fit 10. `segment_scorecard.csv` preserves every 1–5 input. Formula `sum(score/5 * weight)` is reproducible in `scripts/audit/v5_stage10.py`.

| Rank code | Segment | Assumed score /100 | Key uncertainty |
|---|---|---: |---|
| A | India: 10–50-agent CP/mandate brokerage | 63.0 | Provisional: team visit-volume and decision-maker access unvalidated; current INR/CSV assets are concrete |
| C | India: 1–10-agent brokerage | 61.0 | Lead cohort volume/budget/support economics unknown; do not infer low WTP as fact |
| J | WhatsApp + spreadsheet brokerage | 59.0 | No CRM migration but poor data/consent structure may increase onboarding burden |
| D | UAE: off-plan brokerage | 56.0 | Permit, provider, multilingual, FX and inventory-feed proof unresolved |
| B | India: developer presales/CP team | 53.0 | Enterprise procurement, inventory and partner rights unresolved |
| G | UK/EEA: agency branch | 53.0 | Countries differ; estate/letting progression and permissions need fit testing |
| H | SEA/Australia: project marketer | 53.0 | Research grouping only, not one legal market; countries split in Stage 15 |
| E | US/Canada: ISA/buyer team | 51.0 | Countries differ; MLS/consent/carrier/representation contracts unverified |
| F | US: wholesaler/investor | 49.0 | Different acquisition, compliance and economics; existing investor alternatives |
| I | Cross-border investor/advisory team | 46.0 | Licensing, source rights, FX and multi-jurisdiction advice complexity |

`segment_sensitivity.json` varies weights ±20% and all input scores ±1 for 1,000 seeded artificial scenarios. First-rank counts: `{'C': 271, 'A': 491, 'J': 145, 'D': 48, 'G': 17, 'H': 9, 'B': 14, 'E': 5}`. **These are not empirical country-win probabilities.** Small assumed score differences and unmeasured access/WTP can reverse the ranking. If UAE has warm paid buyers and permissioned fresh inventory, or a UK agency has a clear paid verification job, that evidence outweighs the base prior. Do not infer founder nationality, network, available cash or sales ability from the repository or timezone.

## Wedge alternatives

`wedge_scorecard.csv` compares all eight requested postures. Full replacement loses on migration/parity burden and proof time; AI ISA faces visible incumbent feature parity and communications reliability/cost; inventory truth depends on authoritative access; CP ledger needs dispute/attribution contracts; cross-border concierge compounds licensing/support complexity. Attendance and holdout proof form part of the companion, not three separate products.

**Chosen hypothesis:** narrowly supervised lead/visit-recovery companion, initially CSV/read-only import plus one explicit approval and evidence workflow. A manager can select verified inventory; AI drafting is optional. Do not build autonomous outreach, global voice, a new CRM or a prediction feature just to use an LLM. If the buyer problem is staff accountability/configuration rather than missing software, a bounded implementation/service experiment may beat product development.

| Strategy | Sales/adoption | Revenue/margin | First five buyers | Risk |
|---|---|---|---|---|
| Full replacement | INFERRED high retraining/integration/parity burden | UNKNOWN; broad feature/support costs | No verified channel/commitments | Switch before proof, loss of history/trust |
| Companion | INFERRED lower migration; adds integration and another bill | UNKNOWN; must cap setup/support/provider usage | Paid workflow test possible, not observed | Incumbent can copy/bundle; weak data quality |
| Narrow standalone | INFERRED simple task, but duplicate data work | UNKNOWN; narrow benefit may limit price | Observe a buyer owning this specific job | Orphaned workflow, weak recurring usage |

## Strong honest response to “my Sell.Do already does this”

**Safe today:** “Your current CRM may already solve this. We have not proved that replacing it or adding our tool creates value.”

**Conditional pilot response, safe only after technical/legal gates:** “Keep your CRM. We will test one supervised follow-through workflow against your normal process, preserve approvals and independent visit evidence, and reconcile results and total operating cost. If the result does not justify another tool, export the evidence and stop.”

No guarantee of incremental lift, customer switching, exclusivity or globally unique feature. Sell.Do/Buildesk already describe site visits and partner workflows; Reapit describes viewing bookings; Lofty describes AI ISA; FUB describes integrated follow-up. We must beat a properly configured alternative on a specific task and observable economic benefit, not a feature checklist.

## Displacement and win/loss logic

| Incumbent/substitute | Why customer stays | Valid trigger to investigate | Proof needed / honest response | Likely counterattack |
|---|---|---|---|---|
| Sell.Do/LeadSquared/Buildesk/Farvision | Existing staff, property/CP workflows, records and support | Actual observed handoff/evidence gap after configuration review | Reproduce the same failing task; prove value without replacing core records | Configure/bundle workflow or assign implementer |
| FUB/Lofty/BoldTrail/CINC | Lead sources, calling/IDX ecosystem, training and habits | Permissioned missing outcome evidence at matched cost | Run identical eligible cohort and receipt audit; do not assume missing features | Bundle AI/attendance/reporting; improve onboarding |
| PropSpace/Reapit/Alto | Portal/local listing and agency progression | Named buyer can show a recurring unresolved process | Verify licensed connector/export and role/task parity | Extend local ecosystem/app marketplace |
| Zoho/HubSpot/Pipedrive/HighLevel | Flexible automation and existing integrators | Configuration burden repeatedly costs more than narrow service | Compare a correctly configured incumbent, including its implementation cost | Integrator template or cheaper bundled automation |
| Spreadsheet/WhatsApp/human coordinator | Familiar, flexible, low visible subscription cost | Authorized observed duplication/error/accountability problem | Include data entry, consent, staff time and support; no invented wage savings | Better SOP/template/coordinator without new software |

Win only when the buyer owns a costly recurring gap, grants lawful data/integration access, a supervised proof works and paid renewal covers support/COGS. Lose when current CRM setup solves the job, lead volume is too small, data rights are missing, or another bill adds no net benefit.

## Moat and hypotheses

No existing defensible moat is established by this audit. Prompts, model access, generic dashboards and connectors are copyable. Potential future assets: legally permissioned freshness history, independent attendance labels, trustworthy event lineage, repeated workflow adoption and channel partnerships. Each needs ownership/consent rights, acquisition cost, reproducible customer benefit and measured retention; no network effect is assumed.

H1 VisitRescue demand: `UNTESTABLE-WITHOUT-CUSTOMERS`. H2 companion beats replacement: `PARTIALLY SUPPORTED` as implementation-risk reasoning, not demand evidence. H3 independent attendance/holdout is credible: `PARTIALLY SUPPORTED` as measurement design, not buyer preference. H4 four-screen narrowing: `PARTIALLY SUPPORTED` by existing routes, usability and complete workflow untested. H5 price acceptance: `UNTESTABLE-WITHOUT-CUSTOMERS`. Evidence that changes verdicts: observed paid offers/deposits, activation, independent outcomes, support costs and renewal at stated price; failure or incumbent parity can reject H1.
