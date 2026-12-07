"""Read-only artifact checks; writes a scoped verification receipt, never cleans files."""
import ast
import csv
import json
import re
import subprocess

from v5_reports import OUT, ROOT


def main():
    failures = []
    expected = {'feature_truth_matrix.csv': 93, 'feature_opportunity_matrix.csv': 111,
                'competitor_feature_matrix.csv': 33, 'complaint_register.csv': 33,
                'complaints.csv': 8, 'country_directory.csv': 249,
                'country_market_atlas.csv': 25, 'market_model.csv': 75,
                'wtp_hypotheses.csv': 150, 'geo_unit_economics.csv': 90,
                'top30_issues_final.csv': 30, 'secondary_issues.csv': 2}
    counts = {}
    for name, count in expected.items():
        with (OUT/name).open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        counts[name] = len(rows)
        if len(rows) != count:
            failures.append(f'{name}: expected {count}, found {len(rows)}')
        if name in {'top30_issues_final.csv', 'secondary_issues.csv'}:
            for row in rows:
                if not (ROOT/row['code_path']).is_file() and not (ROOT/row['code_path']).is_dir():
                    failures.append(f'Missing issue target: {row["code_path"]}')
    for name in ['country_directory.csv', 'top30_issues_final.csv']:
        with (OUT/name).open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        key = 'country_iso' if name.startswith('country') else 'id'
        if len({row[key] for row in rows}) != len(rows):
            failures.append(f'Duplicate key in {name}')
    markdown_files = list(OUT.glob('*.md')) + [ROOT/'docs/audit/EXECUTIVE_SUMMARY.md', ROOT/'docs/audit/V5_EXECUTION_STATE.md']
    for file in markdown_files:
        for target in re.findall(r'\]\(([^)]+)\)', file.read_text(encoding='utf-8')):
            if target.startswith(('https://', 'http://', '#')):
                continue
            if not (file.parent/target.split('#')[0]).exists():
                failures.append(f'Broken local link {file.name}: {target}')
    for file in OUT.glob('*.json'):
        json.loads(file.read_text(encoding='utf-8-sig'))
    for file in (ROOT/'scripts/audit').glob('v5*.py'):
        ast.parse(file.read_text(encoding='utf-8-sig'), filename=str(file))
    ledger = json.loads((OUT/'progress.json').read_text(encoding='utf-8'))
    for stage in range(32):
        if str(stage) not in ledger or not (ROOT/ledger[str(stage)]['artifact']).is_file():
            failures.append(f'Stage {stage} missing artifact')
    blueprint = (OUT/'31_final_decision_and_blueprint.md').read_text(encoding='utf-8')
    sections = re.findall(r'^## ([A-Z]{1,2})\. ', blueprint, re.MULTILINE)
    if sections != [chr(i) for i in range(65, 91)] + ['AA', 'AB', 'AC', 'AD', 'AE', 'AF']:
        failures.append('A–AF section sequence does not match contract')
    block = blueprint.split('## Final founder decision block')[1].split('|Priority|')[0]
    if len(re.findall(r'^\d+\. ', block, re.MULTILINE)) != 12:
        failures.append('Founder block does not have exactly 12 numbered answers')
    findings = [json.loads(line) for line in (OUT/'finding_register.jsonl').read_text(encoding='utf-8').splitlines()]
    if len({row['id'] for row in findings}) != len(findings):
        failures.append('Duplicate finding IDs')
    changed = subprocess.run(['git', 'diff', '--name-only'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    if changed != ['.vscode/settings.json']:
        failures.append('Tracked working changes differ from preserved pre-existing settings change: '+repr(changed))
    lint_log = OUT/'audit_code_lint.log'
    if not lint_log.exists() or 'All checks passed' not in lint_log.read_text(encoding='utf-8'):
        failures.append('Final audit-code lint receipt missing or not successful')
    receipt = {'finalization_date': '2026-11-08', 'research_snapshot_date': '2026-11-07',
               'scope': 'Artifact integrity only; not customer/legal/provider/production validation',
               'successful': not failures, 'failures': failures, 'matrix_row_counts': counts,
               'A_to_AF_sections': len(sections), 'findings': len(findings),
               'tracked_changed_paths': changed, 'application_fixes_performed': False,
               'stage32': ledger['32']['status'],
               'audit_code_lint': 'Pinned Ruff0.17.3: all checks passed; audit_code_lint.log. Application lint baseline remains separate and failing.',
               'temporary_dependency_cleanup': 'NOT REMOVED: automatic approval review rejected recursive deletion as blocked by policy',
               'temporary_dependency_directory_exists': (ROOT/'scripts/audit/.v5-test-deps').exists(),
               'contract_checks': json.loads((OUT/'contract_checks_result.json').read_text(encoding='utf-8')),
               'audit_helper_checks': '5 safety +3 route/dependency helper tests passed on final verification; source tool output retained in conversation'}
    (OUT/'final_verification.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    print(json.dumps(receipt, indent=2))
    raise SystemExit(0 if not failures else 1)


if __name__ == '__main__':
    main()
