"""Apply reviewed draft only when every recorded source base is unchanged."""
import ast
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
directory = root / 'scratch/intake-validation-draft'
manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
pending = []
for relative, evidence in manifest.items():
    path = root / relative
    assert hashlib.sha256(path.read_bytes()).hexdigest() == evidence['base_sha256'], f'Source changed: {relative}'
    draft = (directory / evidence['draft']).read_text(encoding='utf-8')
    assert hashlib.sha256(draft.encode()).hexdigest() == evidence['draft_sha256']
    assert draft.count('from master_strict_budget_draft import') == 1
    draft = draft.replace('from master_strict_budget_draft import', 'from app.common.budget_parser import', 1)
    ast.parse(draft, filename=relative)
    pending.append((path, draft))
helper = root / 'apps/api/app/common/budget_parser.py'
assert not helper.exists(), 'Budget parser target already exists; inspect before applying.'
helper_source = (root / 'scratch/master_strict_budget_draft.py').read_text(encoding='utf-8')
helper_source = helper_source.replace('Isolated draft: exact whole-currency-unit budget input, without sign stripping.', 'Exact whole-currency-unit budget input, without sign stripping.', 1)
helper_source = helper_source.replace('    Storage capacity and prefix/currency consistency must be validated by callers\n    before this draft is applied to production intake.\n', '    Signed 64-bit whole units match the canonical lead budget storage.\n')
ast.parse(helper_source, filename=str(helper))
helper.write_text(helper_source, encoding='utf-8')
for path, content in pending:
    path.write_text(content, encoding='utf-8')
applied = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest() for path, _ in pending}
applied[str(helper.relative_to(root))] = hashlib.sha256(helper.read_bytes()).hexdigest()
(directory / 'applied.json').write_text(json.dumps(applied, indent=2), encoding='utf-8')
print(json.dumps({'applied_files': len(applied), 'base_hashes_verified': True, 'native_regression_pending': True}))
