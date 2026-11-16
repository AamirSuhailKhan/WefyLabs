"""Recorded billing components; missing FX/charge coverage never becomes measured profit."""
from __future__ import annotations

import uuid
from datetime import UTC,datetime,timedelta
from decimal import Decimal

from sqlalchemy import func,select

from app.models.billing_models import Invoice,CostEvent,CreditLedgerEntry,CreditEntryType,UnitEconomicsSnapshot
from app.models.organization import Organization
from app.models.payment_models import PaymentRefund,RefundStatus
from app.modules.billing.domain.money import CURRENCY_EXPONENTS


class UnitEconomicsService:
    def __init__(self,db):self.db=db

    async def compute_snapshot(self,organization_id,period_start,period_end,reporting_currency=None):
        org_id=uuid.UUID(str(organization_id))
        if any(not isinstance(x,datetime) or x.utcoffset() is None for x in (period_start,period_end)):
            raise ValueError('Financial periods require explicit timezone offsets.')
        start,end=period_start.astimezone(UTC),period_end.astimezone(UTC)
        if not start<end or end-start>timedelta(days=366):raise ValueError('Select a positive financial period of at most366days.')
        org=await self.db.scalar(select(Organization).where(Organization.id==org_id,Organization.deleted_at.is_(None)))
        if org is None:raise ValueError('Organization is unavailable.')
        currency=reporting_currency or org.reporting_currency_code
        if not isinstance(currency,str) or len(currency)!=3 or not currency.isascii() or not currency.isalpha():
            raise ValueError('An explicit three-letter reporting currency is required.')
        currency=currency.upper();missing_fx=[];invalid=0;components={}

        def native(rows,label,minor=False):
            nonlocal invalid
            total=Decimal(0);valid=True;original={}
            for code,amount,minimum,count in rows:
                try:
                    amount=Decimal(amount);minimum=Decimal(minimum)
                    if not amount.is_finite() or not minimum.is_finite() or minimum<0:raise ValueError('Invalid recorded amount')
                except (ValueError,TypeError,ArithmeticError):
                    invalid+=count;valid=False;continue
                if minor:
                    if code not in CURRENCY_EXPONENTS:
                        missing_fx.append({'component':label,'currency':code,'reason':'MINOR_UNIT_EXPONENT_UNVERIFIED'})
                        valid=False;continue
                    amount/=Decimal(10)**CURRENCY_EXPONENTS[code]
                original[code or 'UNKNOWN']=str(amount)
                if code!=currency:
                    missing_fx.append({'component':label,'currency':code,'reporting_currency':currency,'reason':'NO_DATED_FX_EVIDENCE'})
                    valid=False
                else:total+=amount
            components[label]=original
            return total if valid else None

        invoices=(await self.db.execute(select(Invoice.currency,func.sum(Invoice.amount_paid),func.min(Invoice.amount_paid),
            func.count(Invoice.id)).where(Invoice.organization_id==org_id,Invoice.status=='PAID',Invoice.paid_at>=start,
                Invoice.paid_at<end).group_by(Invoice.currency))).all()
        gross=native(invoices,'paid_invoice_amounts')
        undated=await self.db.scalar(select(func.count(Invoice.id)).where(Invoice.organization_id==org_id,
            Invoice.status=='PAID',Invoice.paid_at.is_(None))) or 0
        if undated:gross=None
        refunds=(await self.db.execute(select(PaymentRefund.currency,func.sum(PaymentRefund.amount),func.min(PaymentRefund.amount),
            func.count(PaymentRefund.id)).where(PaymentRefund.organization_id==str(org_id),
                PaymentRefund.status==RefundStatus.REFUNDED.value,PaymentRefund.created_at>=start,
                PaymentRefund.created_at<end).group_by(PaymentRefund.currency))).all()
        refund=native(refunds,'recorded_refunds',minor=True)
        credits=(await self.db.execute(select(CreditLedgerEntry.currency,func.sum(CreditLedgerEntry.amount),
            func.min(CreditLedgerEntry.amount),func.count(CreditLedgerEntry.id)).where(CreditLedgerEntry.organization_id==org_id,
                CreditLedgerEntry.entry_type==CreditEntryType.CREDIT_APPLIED.value,CreditLedgerEntry.created_at>=start,
                CreditLedgerEntry.created_at<end).group_by(CreditLedgerEntry.currency))).all()
        credit=native(credits,'recorded_credit_applications')
        # Credit applications may already be included in invoice amount_paid;
        # do not subtract the same allocation twice without cash/credit evidence.
        net=gross-refund if gross is not None and refund is not None and credit==0 else None
        costs=(await self.db.execute(select(CostEvent.cost_status,CostEvent.currency,func.count(CostEvent.id)).where(
            CostEvent.organization_id==org_id,CostEvent.occurred_at>=start,CostEvent.occurred_at<end)
            .group_by(CostEvent.cost_status,CostEvent.currency))).all()
        notes={'source':'RECORDED_BILLING_COMPONENTS; NOT_PAYMENT_OR_COST_RECONCILIATION',
            'original_currency_components':components,'missing_fx':missing_fx,'invalid_amount_records':invalid,
            'undated_paid_invoices':undated,'cash_reconciliation':'UNVERIFIED','cost_coverage':'UNVERIFIED',
            'cost_event_counts':[{'status':r[0],'currency':r[1],'count':r[2]} for r in costs],
            'refund_basis':'REFUNDED rows by record created_at; not independently verified settlement time',
            'credit_allocation_status':'UNRESOLVED' if credit!=0 else 'NO_RECORDED_CREDIT_APPLICATION',
            'limitations':['No default FX rate or cross-currency addition.',
                'Plan prices/registered users are not collected MRR or ARR.',
                'Missing, estimated or declared costs cannot establish total expenses, profit or margin.']}
        snapshot=UnitEconomicsSnapshot(organization_id=org_id,period_start=start,period_end=end,currency=currency,
            mrr=None,arr=None,gross_revenue=gross,net_revenue=net,refunds=refund,credits=credit,
            payment_fees=None,ai_cost=None,messaging_cost=None,storage_cost=None,other_cost=None,
            total_variable_cost=None,gross_profit=None,gross_margin_pct=None,evidence_status='RECORDED_ONLY',data_quality_notes=notes)
        self.db.add(snapshot);await self.db.flush()
        return snapshot
