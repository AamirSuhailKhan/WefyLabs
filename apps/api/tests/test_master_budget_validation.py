"""Monetary input invariants and all public/canonical DTO entry points."""
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.common.budget_parser import parse_budget, resolve_budget_currency
from app.modules.lead_acquisition.controller.public_capture_controller import PublicConversationLeadCaptureDTO
from app.modules.lead_acquisition.dto.acquisition_dto import CanonicalLeadIntakeDTO, PublicLeadCaptureDTO


@pytest.mark.parametrize('value,expected', [
    (None, None), (' ', None), (0, 0), ('0', 0), ('1.5 Cr', 15000000), ('50L', 5000000),
    ('50 lakhs', 5000000), ('₹5,000,000', 5000000), ('50,00,000', 5000000), ('AED2.5M', 2500000),
    ('250k', 250000), ('1 million', 1000000), ('500000.00', 500000),
    (Decimal('9007199254740993'), 9007199254740993),
])
def test_budget_preserves_exact_supported_whole_units(value, expected):
    assert parse_budget(value) == expected


@pytest.mark.parametrize('value', [
    '-500000', '-50L', 'garbage500000', '1e3', True, False, float('nan'), float('inf'),
    Decimal('NaN'), -1, '1,23,4', '5,,000', 'USD -500000', '(500000)', '500000foo',
    '1.25', 1.25, 2**63, '9' * 97,
    '1000000000000000000.00000000001', '0.00000000000000000000000000001M',
])
def test_invalid_budget_cannot_be_reinterpreted_as_positive_money(value):
    with pytest.raises(ValueError):
        parse_budget(value)


@pytest.mark.parametrize('dto_type', [PublicLeadCaptureDTO, CanonicalLeadIntakeDTO, PublicConversationLeadCaptureDTO])
def test_all_intake_contracts_enforce_budget_and_currency_before_service(dto_type):
    context = {'phone': '+971501234567'}
    if dto_type is PublicConversationLeadCaptureDTO:
        context['conversation_id'] = 'synthetic-conversation'
    for values in [{'budget': True}, {'budget': '-500000'}, {'budget': 'AED2.5M', 'currency': 'INR'},
                   {'budget_min': 2000000, 'budget_max': 1000000}]:
        with pytest.raises(ValidationError):
            dto_type(**context, **values)
    supplied = dto_type(**context, budget='AED2.5M')
    assert supplied.currency == 'AED'
    zero = dto_type(**context, budget=5000000, budget_min=0)
    assert zero.budget_min == 0


def test_currency_is_never_invented_from_ambiguous_dollar_sign_or_omission():
    assert resolve_budget_currency([None, '500000']) is None
    assert resolve_budget_currency(['$500k'], 'CAD') == 'CAD'
    with pytest.raises(ValueError):
        resolve_budget_currency(['$500k'])
    with pytest.raises(ValueError):
        resolve_budget_currency(['AED1M', 'USD2M'])
