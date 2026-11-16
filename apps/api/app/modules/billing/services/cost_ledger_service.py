"""Append declared usage and explicitly unverified cost evidence in the caller transaction.

No default vendor tariff, currency conversion or financial reconciliation is inferred.
"""
from __future__ import annotations

import uuid
from datetime import UTC,datetime
from decimal import Decimal,ROUND_HALF_UP
from typing import Optional

from app.models.billing_models import CostEvent


class CostLedgerService:
    def __init__(self,db):self.db=db

    @staticmethod
    def _units(value,*,optional=False):
        if optional and value is None:return None
        if type(value) is not int or not 0<=value<=2**31-1:
            raise ValueError('Usage must be a nonnegative bounded whole quantity.')
        return value

    @staticmethod
    def _amount(value):
        if value is None:return None
        if type(value) is not Decimal or not value.is_finite() or not 0<=value<Decimal('1e16'):
            raise ValueError('A finite nonnegative Decimal amount is required.')
        quantized=value.quantize(Decimal('.00000001'),rounding=ROUND_HALF_UP)
        if quantized!=value:raise ValueError('Declared cost exceeds eight-decimal ledger precision.')
        return value

    @staticmethod
    def _reference(value):
        if value is not None and (not isinstance(value,str) or not value.strip() or len(value)>255):
            raise ValueError('A bounded source reference is required.')
        return value

    async def _append(self,org,service,vendor,unit,quantity,amount,currency,status,reference,metadata):
        average=(amount/Decimal(quantity)).quantize(Decimal('.000000000001'),rounding=ROUND_HALF_UP) if amount is not None and quantity else None
        row=CostEvent(organization_id=uuid.UUID(str(org)),service=service,vendor=vendor,unit=unit,
            quantity=Decimal(quantity) if quantity is not None else None,unit_cost=average,total_cost=amount,
            currency=currency,cost_status=status,occurred_at=datetime.now(UTC),source_reference=self._reference(reference),
            metadata_payload={**metadata,'cost_evidence_status':status,'reconciled_vendor_charge':False})
        self.db.add(row);await self.db.flush()
        return row

    async def log_ai_cost(self,organization_id,model,input_tokens,output_tokens,
                          estimated_cost_usd:Optional[Decimal]=None,source_request_id=None,metadata=None):
        before=self._units(input_tokens,optional=True);after=self._units(output_tokens,optional=True)
        quantity=None if before is None or after is None else self._units(before+after)
        amount=self._amount(estimated_cost_usd)
        if not isinstance(model,str) or not model.strip() or len(model)>120:
            raise ValueError('An explicit bounded model identifier is required.')
        if metadata is not None and type(metadata) is not dict:raise ValueError('Cost metadata must be an object.')
        status='ESTIMATED' if amount is not None else 'UNKNOWN'
        return await self._append(organization_id,'AI','UNKNOWN','REPORTED_INPUT_PLUS_OUTPUT_TOKENS',quantity,
            amount,'USD' if amount is not None else None,status,source_request_id,
            {**(metadata or {}),'model':model,'input_tokens':before,'output_tokens':after,
             'usage_basis':'CALLER_REPORTED_COMPONENTS; NOT_ALL_VENDOR_BILLING_CATEGORIES'})

    async def log_messaging_cost(self,organization_id,messages_count,channel='WHATSAPP',cost_usd=None,source_reference=None):
        quantity=self._units(messages_count)
        if not isinstance(channel,str) or not channel.strip() or len(channel)>30:
            raise ValueError('An explicit bounded channel is required.')
        amount=self._amount(cost_usd);status='DECLARED_UNVERIFIED' if amount is not None else 'UNKNOWN'
        return await self._append(organization_id,'WHATSAPP' if channel.upper()=='WHATSAPP' else 'MESSAGING',
            'UNKNOWN','REPORTED_MESSAGES',quantity,amount,'USD' if amount is not None else None,status,source_reference,
            {'channel':channel.upper(),'usage_basis':'CALLER_REPORTED; NOT_PROVIDER_CHARGE_RECONCILIATION'})

    async def log_payment_fee(self,organization_id,fee_amount,currency=None,provider='RAZORPAY',source_payment_id=None):
        amount=self._amount(fee_amount)
        if amount is None:raise ValueError('A declared payment fee amount is required.')
        if not isinstance(currency,str) or len(currency)!=3 or not currency.isascii() or not currency.isalpha():
            raise ValueError('An explicit three-letter fee currency is required.')
        if not isinstance(provider,str) or not provider.strip() or len(provider)>50:
            raise ValueError('An explicit bounded provider is required.')
        return await self._append(organization_id,'PAYMENT_FEES',provider.upper(),'DECLARED_TRANSACTION',1,
            amount,currency.upper(),'DECLARED_UNVERIFIED',source_payment_id,{'provider':provider.upper()})
