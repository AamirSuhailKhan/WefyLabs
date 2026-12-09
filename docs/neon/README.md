# Neon migration work

Start with the [readiness report](report.md). This work preserves the supervised Recovery preview and does not authorize a product launch, production cutover or real-data transfer.

- [Audit, architecture, compatibility and issue register](audit.md)
- [Read-only schema triage and preserved legacy fields](schema-triage.md)
- [Setup, migration, backup, restore and rollback runbook](runbook.md)
- [Verified provider limits and illustrative cost model](provider-and-cost.md)
- [Durable execution ledger](ledger.md)
- [Database call-site inventory](database-dependencies.csv)
- [Acceptance criteria and evidence](acceptance.md)
- [Raw local verification evidence](evidence/)

Neon credentials are pending by the founder's instruction. Local synthetic checks and hosted verification are reported separately. Skipped or interrupted tests never count as passes. Existing L0/L1/L2 release gates remain unchanged.

## Deliverable map

| Requested deliverable | Repository location |
| --- | --- |
| 1. Migration audit | audit.md |
| 2. Database dependencies | database-dependencies.csv; evidence/inventory-summary.json |
| 3. Target architecture | audit.md, architecture/discovery; report.md B |
| 4. Environment guide | runbook.md, local setup and Neon setup; .env.neon.example |
| 5. Neon setup | runbook.md, pending administrator setup |
| 6. Migration runbook | runbook.md, synthetic and populated-source procedures |
| 7. Data validation | report.md F; evidence/local-rehearsal-final-result.json |
| 8. Pool configuration | runbook.md, bounded settings and capacity formula |
| 9. Security review | audit.md; report.md G |
| 10. Performance comparison | report.md H; no controlled improvement claim |
| 11. Chrome report | report.md I; linked raw Chrome evidence |
| 12. Automated tests | report.md J; per-run XML/log/JSON |
| 13. Cost/free tier | provider-and-cost.md |
| 14. Backup/restore | runbook.md, recovery; local rehearsal evidence |
| 15. Rollback | runbook.md, recovery; report.md N |
| 16. Cutover checklist | runbook.md, authorized populated-source migration |
| 17. Issues/debt | audit.md issue register; report.md L |
| 18. Final readiness | report.md A–P; acceptance.md |
