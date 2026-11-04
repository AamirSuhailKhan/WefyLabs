"""Read and execute only the actual pure parser functions; no app/DB import."""
import ast
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
from typing import Optional, Union

root = Path(__file__).resolve().parents[1]
paths = [
    'apps/api/app/modules/lead_acquisition/services/universal_intake_service.py',
    'apps/api/app/modules/lead_acquisition/dto/acquisition_dto.py',
    'apps/api/app/modules/lead_acquisition/controller/public_capture_controller.py',
]
cases = {'negative_text': '-500000', 'negative_suffix': '-50L', 'garbage': 'garbage500000',
         'scientific_text': '1e3', 'boolean': True, 'valid_suffix': '1.5 Cr', 'valid_indian_grouping': '50,00,000'}
results = {}
for relative in paths:
    data = (root / relative).read_text(encoding='utf-8')
    node = next(node for node in ast.parse(data).body if isinstance(node, ast.FunctionDef) and node.name == '_parse_flexible_budget')
    segment = ast.get_source_segment(data, node)
    scope = {'Optional': Optional, 'Union': Union, 'Decimal': Decimal, 're': re}
    exec(compile(segment, relative, 'exec'), scope)
    outputs = {}
    for name, value in cases.items():
        try:
            parsed = scope['_parse_flexible_budget'](value)
            outputs[name] = None if parsed is None else str(parsed)
        except Exception as error:
            outputs[name] = {'error_type': type(error).__name__}
    results[relative] = {'source_sha256': hashlib.sha256(data.encode()).hexdigest(), 'outputs': outputs}
target = root / 'scratch/master-budget-input-diagnostic.json'
target.write_text(json.dumps(results, indent=2), encoding='utf-8')
print(json.dumps(results, indent=2))
