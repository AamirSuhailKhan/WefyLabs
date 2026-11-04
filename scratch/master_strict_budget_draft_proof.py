"""Verify isolated draft behavior without importing the application or touching DB."""
from decimal import Decimal
import json
from pathlib import Path
from master_strict_budget_draft import parse_budget, resolve_budget_currency

valid = [
    (None, None), (' ', None), (0, 0), ('0', 0), (2500000, 2500000),
    ('1.5 Cr', 15000000), ('50L', 5000000), ('50 lakhs', 5000000),
    ('₹5,000,000', 5000000), ('50,00,000', 5000000), ('AED 2.5M', 2500000),
    ('250k', 250000), ('1 million', 1000000), (Decimal('9007199254740993'), 9007199254740993),
    ('500000.00', 500000), ('+500000', 500000),
]
invalid = ['-500000', '-50L', 'garbage500000', '1e3', True, False, float('nan'), float('inf'),
           Decimal('NaN'), Decimal('Infinity'), -1, Decimal('-0.1'), '1,23,4', '5,,000',
           'USD -500000', '(500000)', '500000 or 600000', '500000foo', '1.25', 1.25,
           2**63, '9' * 97, {}, [], '50 L Cr']
for value, expected in valid:
    actual = parse_budget(value)
    assert actual == expected, (value, actual, expected)
for value in invalid:
    try:
        parse_budget(value)
    except ValueError:
        pass
    else:
        raise AssertionError(('invalid value accepted', value))
currency_cases = [(['AED 2.5M', '3M'], None, 'AED'), (['₹50L'], None, 'INR'),
                 (['$500k'], 'CAD', 'CAD'), (['$500k', 'USD1M'], None, 'USD'),
                 (['€1M'], None, 'EUR'), ([None, '500000'], None, None),
                 (['GBP500k', '£1M'], 'GBP', 'GBP')]
for values, currency, expected in currency_cases:
    assert resolve_budget_currency(values, currency) == expected
currency_denials = [(['$500k'], None), (['$500k'], 'INR'), (['AED2.5M'], 'INR'),
                    (['USD1M', 'AED2M'], None), (['₹1M'], 'USD')]
for values, currency in currency_denials:
    try:
        resolve_budget_currency(values, currency)
    except ValueError:
        pass
    else:
        raise AssertionError(('currency conflict accepted', values, currency))
result = {'valid_cases': len(valid), 'invalid_cases_rejected': len(invalid),
          'currency_cases': len(currency_cases), 'currency_conflicts_rejected': len(currency_denials), 'application_imported': False,
          'database_used': False, 'production_applied': False,
          'remaining': ['native bigint capacity confirmation', 'DTO and intake integration', 'parent scope checks', 'native HTTP regression']}
Path(__file__).with_name('master-strict-budget-draft-proof.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result))
