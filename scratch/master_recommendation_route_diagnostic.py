"""Read actual static route declarations without loading app or any service."""
import ast
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sources = [
    ('apps/api/app/modules/recommendation/router.py', '/api'),
    ('apps/api/app/modules/property_recommendation/router.py', ''),
]
routes = []
for relative, mount in sources:
    tree = ast.parse((root / relative).read_text(encoding='utf-8-sig'))
    prefix = ''
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'router' for target in node.targets):
            if isinstance(node.value, ast.Call):
                for keyword in node.value.keywords:
                    if keyword.arg == 'prefix':
                        prefix = ast.literal_eval(keyword.value)
        if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
            for decorator in node.decorator_list:
                if (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
                        and isinstance(decorator.func.value, ast.Name) and decorator.func.value.id == 'router'
                        and decorator.func.attr in {'get', 'post', 'put', 'patch', 'delete'}):
                    routes.append({'path': mount + prefix + ast.literal_eval(decorator.args[0]),
                                   'method': decorator.func.attr.upper(), 'source': relative, 'line': node.lineno,
                                   'handler': node.name})
duplicates, shadows = [], []
for index, earlier in enumerate(routes):
    for later in routes[index + 1:]:
        if earlier['method'] != later['method']:
            continue
        if earlier['source'] != later['source'] and earlier['path'] == later['path']:
            duplicates.append([earlier, later])
        if '{' in earlier['path'] and '{' not in later['path']:
            pattern, actual = earlier['path'].split('/'), later['path'].split('/')
            if len(pattern) == len(actual) and all(a == b or (a.startswith('{') and a.endswith('}')) for a, b in zip(pattern, actual)):
                shadows.append([earlier, later])
result = {'static_cross_module_duplicates': duplicates, 'earlier_dynamic_route_shadows': shadows,
          'basis': 'Actual source declarations and current public mounts; no app, database or network loaded.'}
(root / 'scratch/master-recommendation-route-diagnostic.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result))
