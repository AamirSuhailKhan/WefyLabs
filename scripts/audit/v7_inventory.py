"""Reproduce V7 static discovery without importing the app or reading private envs.

Surface IDs identify declarations, not independently accepted business features.
Runtime profile membership is joined from the separate mounted-route extraction.
"""
import argparse
import ast
import collections
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/audit/v7-20261209'


def write_csv(name, rows):
    if not rows:
        return
    with (OUT / name).open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--routes', type=Path)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location('local_inventory', ROOT / 'scripts/audit/local_repository_audit.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.OUT = OUT
    module.inventory()
    document = json.loads((OUT / 'surface-inventory.json').read_text(encoding='utf-8'))
    routes = json.loads(args.routes.read_text(encoding='utf-8'))['routes'] if args.routes else []
    endpoints = {r['endpoint']: r for r in routes}
    features = []
    qualifications = {}
    occurrences = collections.Counter()
    for row in document['surfaces']:
        if row['source'].endswith('.py') and row.get('line'):
            if row['source'] not in qualifications:
                names_by_line = {}
                def visit(node, prefix=()):
                    if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                        prefix = prefix + (node.name,)
                        names_by_line[node.lineno] = '.'.join(prefix)
                    for child in ast.iter_child_nodes(node):
                        visit(child, prefix)
                visit(ast.parse((ROOT / row['source']).read_text(encoding='utf-8-sig')))
                qualifications[row['source']] = names_by_line
            row['qualified_symbol'] = qualifications[row['source']].get(row['line'], row['symbol'])
        else:
            row['qualified_symbol'] = row['symbol']
        identity = '\0'.join(str(row.get(k, '')) for k in ('kind', 'source', 'qualified_symbol', 'decorator'))
        occurrences[identity] += 1
        # Repeated definitions in the same scope are separate declarations.
        identity += '\0' + str(occurrences[identity])
        row['id'] = 'SURFACE-' + hashlib.sha256(identity.encode()).hexdigest()[:16]
        module_name = row['source'].removeprefix('apps/api/').removesuffix('.py').replace('/', '.')
        endpoint = endpoints.get(module_name + '.' + row['symbol'])
        availability = 'UNKNOWN'
        status = 'NOT TESTED'
        if endpoint:
            availability = 'PREVIEW' if endpoint['preview_included'] else 'FEATURE_GATED'
        elif row['kind'].startswith('frontend_'):
            availability = 'UNKNOWN'
        features.append({
            'feature_id': row['id'], 'kind': row['kind'], 'intended_behavior': row['symbol'],
            'availability': availability,
            'frontend_entry': row['source'] if row['kind'].startswith('frontend_') else '',
            'api_endpoint': (endpoint['method'] + ' ' + endpoint['path']) if endpoint else row.get('decorator', ''),
            'backend_implementation': row['source'] + ':' + str(row.get('line', '')),
            'database_dependencies': row.get('table', 'NOT TRACED'),
            'required_permissions': ';'.join(endpoint['dependencies']) if endpoint else 'NOT TRACED',
            'existing_tests': 'See backend/Recovery/Chrome evidence; declaration-level attribution NOT TRACED',
            'missing_tests': 'Individual semantic acceptance pending',
            'known_defects': 'See BUG_REGISTER.csv; absence is not proof of correctness',
            'verification_status': status,
        })
    assert len({r['feature_id'] for r in features}) == len(features), 'Stable surface IDs collide'
    document['basis'] += '; stable source/symbol/decorator hashes; not exhaustive user-interaction acceptance'
    (OUT / 'surface-inventory.json').write_text(json.dumps(document, indent=2) + '\n', encoding='utf-8')
    write_csv('FEATURE_INVENTORY.csv', features)
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
    records = []
    private = []
    for name in sorted(set(names)):
        path = ROOT / name
        if not name or not path.is_file():
            continue
        if path.name.startswith('.env') and not ('example' in path.name):
            private.append(name)
            continue
        section = ('BACKEND' if name.startswith('apps/api/app/') else
                   'FRONTEND' if name.startswith('apps/web/src/') else
                   'MIGRATION' if name.startswith('apps/api/alembic/') else
                   'TEST' if '/tests/' in name or name.startswith('tests/') else
                   'TOOL' if name.startswith('scripts/') else
                   'CI' if name.startswith('.github/') else
                   'DOCUMENT_OR_ARTIFACT' if path.suffix in {'.md', '.json', '.csv', '.xml', '.png', '.txt'} else
                   'OTHER_REVIEW_REQUIRED')
        records.append({'path': name, 'category': section, 'bytes': path.stat().st_size,
                        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                        'availability': 'UNKNOWN', 'semantic_review': 'NOT TESTED'})
    write_csv('REPOSITORY_FILES.csv', records)
    summary = {'tracked_file_count': len(records), 'private_tracked_names_excluded': private,
               'file_categories': dict(collections.Counter(r['category'] for r in records)),
               'discovered_declaration_surfaces': len(features),
               'surface_counts': dict(collections.Counter(r['kind'] for r in features)),
               'availability_counts': dict(collections.Counter(r['availability'] for r in features)),
               'parse_failures': document['parse_failures'],
               'runtime_route_file': str(args.routes) if args.routes else None,
               'limits': ['Static discovery is not exhaustive semantic feature verification.',
                          'Nested functions/import registrations and UI interactions require human tracing.',
                          'Every row stays NOT TESTED until individually attributed runtime evidence exists.',
                          'Dependency names do not certify permissions; generated/historical files are inventoried without activation.']}
    (OUT / 'INVENTORY_SUMMARY.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
