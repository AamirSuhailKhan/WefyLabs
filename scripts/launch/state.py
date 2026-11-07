"""Durable V6 local engineering checkpoint; preserves the prior audit."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/launch'
BASE = '1179b24e2ea2613fcfe72837b809bbd1c41879a6'


def initialize():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/'evidence').mkdir(exist_ok=True)
    if not (OUT/'TASKS.csv').exists():
        with (ROOT/'docs/audit/v5/top30_issues_final.csv').open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            row.update(current_state='UNKNOWN', owner='V6 engineering', changed_paths='',
                       test_status='Prior V5 evidence only; recheck required', next_dependency='Current reproduction')
        with (OUT/'TASKS.csv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    files = {
        'WORKLOG.md': '# V6 implementation worklog\n\n8 November 2026: user explicitly adopted V6 and authorized continuous local implementation. Base '+BASE+'. Created launch/v6-hardening; retained pre-existing settings/audit/scratch changes. Remote remains BeetleLabs; no push/deploy. First task: replay tenant and trust failures, fix business-layer scope, verify negative and authorized controls.\n',
        'BLOCKERS.md': '# Current blockers\n\nL0 RED: P0 repairs and current full-stack tests pending. Docker engine previously unavailable; recheck local PostgreSQL/Redis options.\n\nL1 BLOCKED: depends on local gates and operational rehearsal.\n\nL2 EXTERNAL_BLOCKED: no deployment/provider/customer data/payment/legal approval. Keep live communications and chargeable services disabled; use synthetic local tests.\n',
        'QUALITY_GATES.md': '# V6 quality gates\n\nNo gate inherited PASS from V5. G01 current source verified at base '+BASE+'; unrelated tracked change .vscode/settings.json preserved. G02 tenant, G03 matching/FX, G04 trust/erasure, G05 STOP, G06 receipts, G07 PostgreSQL bootstrap, G08 races, G09 billing, G10 evidence, G11 browser/build, G12 honest controls, G13 privacy/import/export, G14 accessibility, G15 restore, G16 security, G17 setup, G18 costs: UNKNOWN pending current execution. G19 legal/provider rights and G20 authorized live launch: EXTERNAL_BLOCKED.\n',
    }
    for name, value in files.items():
        if not (OUT/name).exists():
            (OUT/name).write_text(value, encoding='utf-8')
    checkpoint = {'base_sha': BASE, 'branch': 'launch/v6-hardening', 'release': 'L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED',
                  'current_task': 'Reproduce and repair tenant/trust P0s', 'next_command': 'python scripts/launch/run_tests.py --pattern test_v6_security.py --label security-before',
                  'authorization': 'V6 local implementation adopted by user; external actions excluded'}
    if not (OUT/'checkpoint.json').exists():
        (OUT/'checkpoint.json').write_text(json.dumps(checkpoint, indent=2), encoding='utf-8')


if __name__ == '__main__':
    initialize()
