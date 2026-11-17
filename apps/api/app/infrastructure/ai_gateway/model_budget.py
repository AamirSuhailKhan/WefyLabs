"""One scoped model handoff after atomic finite request/currency reservations.

Policy values are operator-declared bounds, never inferred vendor prices or
reconciled charges. All transports remain off by default. No browser parameter,
test environment name or caller boolean can mint the in-process capability.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import re
import threading
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass,field
from datetime import UTC,datetime

from sqlalchemy import select

from app.config import settings
from app.models.billing_models import EntitlementReservation
from app.models.broker import Broker
from app.models.organization import Organization,OrganizationMember
from app.modules.ai_agent.llm_router.base_adapter import LLMResponse
from app.modules.billing.services.budget_transactions import BudgetTransactions
from app.modules.billing.services.entitlement_service import EntitlementService,EntitlementExceededError

logger=logging.getLogger(__name__)


class ModelBudgetError(RuntimeError):
    def __init__(self,status,message):self.status=status;super().__init__(message)


class ModelHandoffDenied(RuntimeError):pass


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')


def _enabled():
    return settings.LIVE_EXTERNAL_ACTIONS_ENABLED is True and settings.AI_EXTERNAL_GENERATION_ENABLED is True


def _policy(provider,model):
    try:
        raw=settings.AI_BUDGET_POLICY_JSON
        if not isinstance(raw,str) or len(raw)>16384:raise ValueError()
        policy=json.loads(raw)
        fields={'version','provider','model','currency','max_charge_microunits','max_input_bytes',
            'max_output_tokens','expires_at','evidence_reference','account_scope','review_status'}
        if type(policy) is not dict or set(policy)!=fields:raise ValueError()
        if policy['provider']!=provider or policy['model']!=model:raise ValueError()
        if provider not in {'openai','anthropic','google','azure'}:raise ValueError()
        for name,limit in [('version',64),('model',120),('evidence_reference',512),('account_scope',100)]:
            value=policy[name]
            if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ValueError()
        if re.fullmatch('[A-Z]{3}',policy['currency']) is None:raise ValueError()
        for name,limit in [('max_charge_microunits',2**31-1),('max_input_bytes',65536),('max_output_tokens',2048)]:
            value=policy[name]
            if type(value) is not int or not 1<=value<=limit:raise ValueError()
        expires=datetime.fromisoformat(policy['expires_at'])
        if expires.utcoffset() is None or expires<=datetime.now(UTC):raise ValueError()
        if policy['review_status']!='OPERATOR_APPROVED_ESTIMATE':raise ValueError()
        return policy,expires
    except (ValueError,TypeError,KeyError,AttributeError):
        raise ModelBudgetError('CONFIGURATION_REQUIRED',
            'A current operator-reviewed provider/model/account/currency cost bound is required.') from None


def _payload(messages,tools,max_tokens,temperature):
    if (type(max_tokens) is not int or not 1<=max_tokens<=2048 or isinstance(temperature,bool)
        or not isinstance(temperature,(int,float)) or not math.isfinite(temperature) or not 0<=temperature<=2
        or type(messages) is not list or len(messages)>128
        or tools is not None and (type(tools) is not list or len(tools)>64)):
        raise ValueError('Invalid bounded model request')
    for message in messages:
        if (type(message) is not dict or message.get('role') not in {'system','user','assistant','tool'}
            or not isinstance(message.get('content'),str)):
            raise ValueError('Only explicit text messages are supported by the budgeted model path')
    value=canonical({'messages':messages,'tools':tools,'max_tokens':max_tokens,'temperature':temperature})
    if len(value)>65536:raise ValueError('Model input exceeds the transport bound')
    return value


async def _authorize(db,org,actor,*,lock=False):
    query=select(OrganizationMember.role).join(Organization,Organization.id==OrganizationMember.organization_id).join(
        Broker,Broker.id==OrganizationMember.broker_id).where(OrganizationMember.organization_id==org,
        OrganizationMember.broker_id==actor,Organization.deleted_at.is_(None),Broker.onboarding_status!='SUSPENDED')
    if lock:query=query.with_for_update(read=True,of=(OrganizationMember,Organization,Broker))
    role=await db.scalar(query)
    if not role or role.upper() not in {'OWNER','ADMIN','MANAGER','AGENT'}:
        raise ModelBudgetError('UNAUTHORIZED','A current authorized member is required for model usage.')


@dataclass
class _Handoff:
    provider:str
    model:str
    payload_sha256:str
    policy_sha256:str
    expires_at:datetime
    deadline:float
    consumed:bool=False
    open:bool=False
    lock:object=field(default_factory=threading.Lock)


_ACTIVE:ContextVar[_Handoff|None]=ContextVar('reserved_model_handoff',default=None)


@contextmanager
def _handoff_scope(capability):
    capability.open=True;token=_ACTIVE.set(capability)
    try:yield
    finally:
        with capability.lock:capability.open=False
        _ACTIVE.reset(token)


def consume_model_handoff(provider,model,messages,tools,max_tokens,temperature):
    """Synchronous one-use check immediately before constructing a network SDK client."""
    capability=_ACTIVE.get()
    if capability is None or not _enabled():
        raise ModelHandoffDenied('External model access requires an enabled durable operation budget.')
    try:
        policy,_=_policy(provider,model)
        payload=hashlib.sha256(_payload(messages,tools,max_tokens,temperature)).hexdigest()
        policy_hash=hashlib.sha256(canonical(policy)).hexdigest()
    except (ModelBudgetError,ValueError,TypeError,UnicodeError,OverflowError,RecursionError):
        raise ModelHandoffDenied('Current model policy or payload does not match the reserved handoff.') from None
    with capability.lock:
        if (not capability.open or capability.consumed or capability.provider!=provider or capability.model!=model
            or capability.payload_sha256!=payload or capability.policy_sha256!=policy_hash
            or datetime.now(UTC)>=capability.expires_at or time.monotonic()>=capability.deadline):
            raise ModelHandoffDenied('Model handoff is mismatched, expired or already consumed.')
        capability.consumed=True


async def bounded_model_call(db,org,actor_id,operation_id,feature,task_type,prompt_version,router,model,
                             messages,tools,max_tokens,temperature,expect_json):
    if not _enabled():
        raise ModelBudgetError('CONFIGURATION_REQUIRED','External model generation is disabled.')
    provider=router.primary.provider_name
    policy,expires=_policy(provider,model)
    try:
        actor=uuid.UUID(str(actor_id));operation=str(uuid.UUID(str(operation_id)))
        for value,limit in [(feature,100),(task_type,80),(prompt_version,50)]:
            if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ValueError()
        payload=_payload(messages,tools,max_tokens,temperature)
        if len(payload)>policy['max_input_bytes'] or max_tokens>policy['max_output_tokens']:raise ValueError()
        if type(expect_json) is not bool:raise ValueError()
    except (ValueError,TypeError,AttributeError,UnicodeError,OverflowError,RecursionError):
        raise ModelBudgetError('VALIDATION_ERROR','An actor, UUID operation reference and bounded model input are required.') from None
    if db is None:raise ModelBudgetError('CONFIGURATION_REQUIRED','Durable PostgreSQL model budgets are required.')
    try:budget=BudgetTransactions(db,org)
    except ValueError:
        raise ModelBudgetError('CONFIGURATION_REQUIRED','Durable PostgreSQL model budgets are required.') from None
    reference='model-operation:'+operation
    binding=hashlib.sha256(canonical({'organization_id':str(org),'actor_id':str(actor),'feature':feature,
        'task_type':task_type,'prompt_version':prompt_version,'expect_json':expect_json,'provider':provider,
        'model':model,'policy':policy,'payload_sha256':hashlib.sha256(payload).hexdigest()})).hexdigest()
    quantities={'model_request_attempts':1,'model_cost_'+policy['currency'].lower()+'_microunits':policy['max_charge_microunits']}
    args={'quantities':quantities,'action_reference':reference,'request_fingerprint':binding}
    try:
        async with budget.factory() as control:
            await _authorize(control,org,actor,lock=True)
            rows=await EntitlementService(control).reserve_bundle(org,**args)
    except EntitlementExceededError:
        raise ModelBudgetError('RATE_LIMITED','Finite model request and currency allowances are unavailable or exhausted.') from None
    except ValueError:
        async with budget.factory() as control:
            prior=await control.scalar(select(EntitlementReservation.id).where(
                EntitlementReservation.organization_id==org,EntitlementReservation.action_reference==reference).limit(1))
        if prior:raise ModelBudgetError('VALIDATION_ERROR','Operation reference is bound to another model request.') from None
        raise ModelBudgetError('RATE_LIMITED','Finite model request and currency allowances are required.') from None
    if any(row.status!='RESERVED' for row in rows.values()):
        raise ModelBudgetError('PENDING','This operation was already claimed or needs reconciliation; do not submit a fresh operation automatically.')
    try:
        async with budget.factory() as control:
            await _authorize(control,org,actor,lock=True)
            claims=await EntitlementService(control).claim_bundle(org,**args)
    except (ValueError,EntitlementExceededError):
        raise ModelBudgetError('PENDING','Model allowance or authorization changed before handoff; review this operation.') from None
    if not all(row.newly_submitted for row in claims.values()):
        raise ModelBudgetError('PENDING','This operation already has one handoff claim; do not submit it again.')
    capability=_Handoff(provider,model,hashlib.sha256(payload).hexdigest(),hashlib.sha256(canonical(policy)).hexdigest(),
        expires,time.monotonic()+min(router.timeout_seconds,120))
    # The caller retains its own mutable lists. Serialize a private copy so a
    # concurrent caller mutation cannot change SDK input after the one-use check.
    wire=json.loads(payload)

    async def settle():
        actual={key:(1 if key=='model_request_attempts' else None) if capability.consumed else 0 for key in quantities}
        async with budget.factory() as control:
            await EntitlementService(control).settle_bundle(org,**args,actual_quantities=actual)

    try:
        with _handoff_scope(capability):
            result=await router.route(messages=wire['messages'],tools=wire['tools'],
                max_tokens=wire['max_tokens'],temperature=wire['temperature'])
        if result.success and (not capability.consumed or result.provider!=provider or result.model!=model):
            result=LLMResponse(content='',success=False,provider=provider,model=model,attempt_status='UNKNOWN' if capability.consumed else 'NOT_SUBMITTED',
                error='Model response did not match the reserved transport handoff')
    except BaseException:
        try:await asyncio.shield(settle())
        except Exception as error:logger.warning('Interrupted model operation remains reserved/submitted (%s)',type(error).__name__)
        raise
    try:await settle()
    except Exception:
        raise ModelBudgetError('PENDING','Model settlement acknowledgement is uncertain; reconcile this operation before further usage.') from None
    return result
