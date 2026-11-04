"""Exercise staged Pydantic DTOs and the actual staged pure intake range block."""
import ast
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import sys
import textwrap
from typing import Optional, Union

from pydantic import ValidationError
from master_strict_budget_draft import parse_budget

directory = Path(__file__).parent
spec = importlib.util.spec_from_file_location('master_budget_draft_dto', directory / 'intake-validation-draft/dto.py')
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
valid = invalid = 0
for dto_type in [module.PublicLeadCaptureDTO, module.CanonicalLeadIntakeDTO]:
    for values, currency in [({'budget': 'AED2.5M'}, 'AED'), ({'budget': '₹50L'}, 'INR'),
                             ({'budget': '$500k', 'currency': 'CAD'}, 'CAD'),
                             ({'budget': 'GBP500k', 'currency': 'gbp'}, 'GBP')]:
        dto = dto_type(phone='+971501234567', **values)
        assert dto.currency == currency
        valid += 1
    for values in [
        {'budget': '-500000'}, {'budget': '-50L'}, {'budget': 'garbage500000'}, {'budget': '1e3'},
        {'budget': True}, {'budget': float('nan')}, {'budget': float('inf')}, {'budget': 2**63},
        {'budget': '1.25'}, {'budget': '$500k'}, {'budget': 'AED2.5M', 'currency': 'INR'},
        {'budget_min': 2000000, 'budget_max': 1000000},
    ]:
        try:
            dto_type(phone='+971501234567', **values)
        except ValidationError:
            invalid += 1
        else:
            raise AssertionError(('Invalid DTO accepted', dto_type.__name__, values))

source = (directory / 'intake-validation-draft/intake.py').read_text(encoding='utf-8')
tree = ast.parse(source)
parser = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == '_parse_flexible_budget')
scope = {'_strict_budget': parse_budget, '_resolve_budget_currency': module._resolve_budget_currency,
         'Optional': Optional, 'Union': Union, 'Decimal': Decimal}
exec(compile(ast.get_source_segment(source, parser), '<actual-staged-parser>', 'exec'), scope)
scope['normalize_currency'] = lambda value: value.strip().upper() if value else None
start = source.index('        req_dict = dto.requirements')
end = source.index('        #', start)
block = textwrap.dedent(source[start:end])
exec('def parsed_values(dto):\n' + textwrap.indent(block, '    ') + '\n    return parsed_b_min, parsed_b_max, currency_norm\n', scope)
dto = module.CanonicalLeadIntakeDTO(phone='+971501234567', budget=5000000, budget_min=0,
                                  requirements={'budget_min': 1000000})
assert scope['parsed_values'](dto) == (0, 5000000, 'INR')
dto = module.CanonicalLeadIntakeDTO(phone='+971501234567', requirements={'budget_max': 'AED2.5M', 'currency': 'AED'})
assert scope['parsed_values'](dto) == (None, 2500000, 'AED')
large = 9007199254740993
dto = module.CanonicalLeadIntakeDTO(phone='+971501234567', budget='9,007,199,254,740,993')
assert scope['parsed_values'](dto)[:2] == (large, large)
dto = module.CanonicalLeadIntakeDTO(phone='+971501234567', requirements={'budget_max': '-500000'})
try:
    scope['parsed_values'](dto)
except ValueError:
    pass
else:
    raise AssertionError('Nested requirement bypassed the actual staged parser')
result = {'valid_dto_cases': valid, 'invalid_dto_cases_rejected': invalid,
          'actual_staged_range_cases': 4, 'explicit_zero_preserved': True,
          'big_integer_exact': True, 'database_used': False, 'production_applied': False}
(directory / 'master-intake-validation-dto-proof.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result))
