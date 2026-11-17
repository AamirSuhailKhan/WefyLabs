"""Real PG allowance/actor transactions with explicit non-network model doubles."""
import asyncio
import json
import unittest
import uuid
import httpx
from datetime import UTC,datetime,timedelta
from unittest.mock import AsyncMock,patch

from sqlalchemy import func,select
from sqlalchemy.ext.asyncio import async_sessionmaker
from v6_fixtures import POSTGRES,TenantFixture
from app.config import settings
from app.infrastructure.ai_gateway.gateway import AIGateway,OperationStatus
from app.models.audit_log import AuditLog
from app.models.ai_foundation_models import AIRequestRecord
from app.models.billing_models import EntitlementGrant,EntitlementReservation,EntitlementConsumption
from app.models.organization import OrganizationMember
from app.modules.ai_agent.llm_router.base_adapter import LLMResponse
from app.modules.ai_agent.llm_router.router import LLMRouter,_CircuitBreaker
from app.modules.ai_agent.llm_router.adapters.openai_adapter import OpenAIAdapter
from app.modules.ai_agent.llm_router.adapters.google_adapter import GoogleAdapter


@unittest.skipUnless(POSTGRES,'Durable model budgets require actual PostgreSQL')
class ModelBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()
        _CircuitBreaker._failures.clear();_CircuitBreaker._open_until.clear()
        self.operation=str(uuid.uuid4());self.calls=0
        self.policy={'version':'synthetic-reviewed-v1','provider':'openai','model':'synthetic-budget-model',
            'currency':'USD','max_charge_microunits':10,'max_input_bytes':4096,'max_output_tokens':100,
            'expires_at':(datetime.now(UTC)+timedelta(hours=1)).isoformat(),
            'evidence_reference':'SYNTHETIC_LOCAL_POLICY; NOT_VENDOR_TARIFF',
            'account_scope':'synthetic-offline-account','review_status':'OPERATOR_APPROVED_ESTIMATE'}
        self.config=patch.dict(settings.__dict__,{'AI_PROVIDER':'openai','AI_MODEL':'synthetic-budget-model',
            'AI_EXTERNAL_GENERATION_ENABLED':True,'LIVE_EXTERNAL_ACTIONS_ENABLED':True,
            'AI_BUDGET_POLICY_JSON':json.dumps(self.policy)})
        self.config.start();self.addCleanup(self.config.stop)
        self.adapter=AsyncMock();self.adapter.provider_name='openai';self.adapter._model='synthetic-budget-model'
        self.adapter.complete.side_effect=self.provider
        self.router=LLMRouter(self.adapter)
        self.gateway=AIGateway(self.f.db)
        self.gateway._build_router=lambda model:self.router

    async def provider(self,messages,tools,max_tokens,temperature):
        try:from app.infrastructure.ai_gateway.model_budget import consume_model_handoff
        except ImportError:pass  # Before implementation, expose the unguarded call using only a double.
        else:consume_model_handoff('openai','synthetic-budget-model',messages,tools,max_tokens,temperature)
        self.calls+=1
        return LLMResponse(content='Synthetic model text; no external I/O',provider='openai',
            model='synthetic-budget-model',prompt_tokens=2,completion_tokens=3,total_tokens=5)

    async def grants(self,requests=2,cost=20):
        now=datetime.now(UTC)
        for key,limit in [('model_request_attempts',requests),('model_cost_usd_microunits',cost)]:
            if limit is None:continue
            self.f.db.add(EntitlementGrant(organization_id=self.f.org_a,entitlement_key=key,limit_value=limit,
                valid_from=now-timedelta(minutes=1),valid_to=now+timedelta(hours=1),source='SYNTHETIC_MODEL_TEST'))
        await self.f.db.commit()

    async def call(self,gateway=None,**changes):
        args={'organization_id':self.f.org_a,'actor_id':str(self.f.a),'feature':'synthetic_model_budget',
            'messages':[{'role':'user','content':'Synthetic request'}],'operation_id':self.operation,'max_tokens':20}
        args.update(changes);return await (gateway or self.gateway).complete(**args)

    async def rows(self,model):
        return (await self.f.db.execute(select(model).where(model.organization_id==self.f.org_a))).scalars().all()

    async def test_disabled_model_generation_cannot_reach_an_adapter(self):
        settings.AI_EXTERNAL_GENERATION_ENABLED=False
        result=await self.gateway.complete(organization_id=self.f.org_a,actor_id=str(self.f.a),
            feature='synthetic',messages=[])
        self.assertFalse(result.success);self.assertEqual(self.calls,0)

    async def test_operation_reference_is_required_before_any_model_call(self):
        await self.grants()
        result=await self.call(operation_id=None)
        self.assertEqual(result.status,OperationStatus.VALIDATION_ERROR)
        self.assertEqual(self.calls,0);self.assertEqual(await self.rows(EntitlementReservation),[])

    async def test_foreign_actor_and_viewer_cannot_reserve_or_submit(self):
        await self.grants()
        foreign=await self.call(actor_id=str(self.f.b))
        self.assertEqual(foreign.status,OperationStatus.UNAUTHORIZED)
        member=await self.f.db.scalar(select(OrganizationMember).where(
            OrganizationMember.organization_id==self.f.org_a,OrganizationMember.broker_id==self.f.a))
        member.role='viewer';await self.f.db.commit()
        viewer=await self.call()
        self.assertEqual(viewer.status,OperationStatus.UNAUTHORIZED)
        self.assertEqual(self.calls,0);self.assertEqual(await self.rows(EntitlementReservation),[])

    async def test_missing_currency_allowance_cannot_leave_partial_hold_or_call(self):
        await self.grants(cost=None)
        result=await self.call()
        self.assertEqual(result.status,OperationStatus.RATE_LIMITED)
        self.assertEqual(self.calls,0);self.assertEqual(await self.rows(EntitlementReservation),[])

    async def test_owned_operation_consumes_one_attempt_and_holds_unknown_charge(self):
        await self.grants()
        result=await self.call()
        self.assertTrue(result.success,result.to_dict())
        self.assertEqual(self.calls,1);self.assertIsNone(result.cost)
        reservations={r.entitlement_key:r for r in await self.rows(EntitlementReservation)}
        self.assertEqual(reservations['model_request_attempts'].status,'COMMITTED')
        self.assertEqual(reservations['model_request_attempts'].actual_quantity,1)
        self.assertEqual(reservations['model_cost_usd_microunits'].status,'UNKNOWN')
        self.assertEqual(reservations['model_cost_usd_microunits'].quantity,10)

    async def test_identical_retry_never_submits_again_and_changed_payload_conflicts(self):
        await self.grants()
        self.assertTrue((await self.call()).success)
        replay=await self.call()
        self.assertEqual(replay.status,OperationStatus.PENDING)
        changed=await self.call(messages=[{'role':'user','content':'Changed synthetic request'}])
        self.assertEqual(changed.status,OperationStatus.VALIDATION_ERROR)
        self.assertEqual(self.calls,1)

    async def test_last_capacity_race_has_one_transport_handoff(self):
        await self.grants(requests=1,cost=10)
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async def attempt(operation):
            async with factory() as db:
                gateway=AIGateway(db);gateway._build_router=lambda model:self.router
                return await self.call(gateway,operation_id=operation)
        result=await asyncio.gather(attempt(str(uuid.uuid4())),attempt(str(uuid.uuid4())))
        self.assertCountEqual([r.status for r in result],[OperationStatus.SUCCESS,OperationStatus.RATE_LIMITED])
        self.assertEqual(self.calls,1)

    async def test_same_operation_race_has_only_one_transport_handoff(self):
        await self.grants()
        factory=async_sessionmaker(self.f.engine,expire_on_commit=False)
        async def attempt():
            async with factory() as db:
                gateway=AIGateway(db);gateway._build_router=lambda model:self.router
                return await self.call(gateway)
        result=await asyncio.gather(attempt(),attempt())
        self.assertEqual(sum(r.success for r in result),1)
        self.assertEqual(self.calls,1)

    async def test_ambiguous_transport_keeps_currency_hold_and_is_not_retried(self):
        await self.grants()
        async def uncertain(*args):
            await self.provider(*args)
            raise TimeoutError('Synthetic response was lost')
        self.adapter.complete.side_effect=uncertain
        result=await self.call()
        self.assertFalse(result.success);self.assertEqual(self.calls,1)
        self.assertEqual((await self.call()).status,OperationStatus.PENDING)
        reservations={r.entitlement_key:r for r in await self.rows(EntitlementReservation)}
        self.assertEqual(reservations['model_cost_usd_microunits'].status,'UNKNOWN')
        self.assertEqual(reservations['model_request_attempts'].actual_quantity,1)

    async def test_expired_policy_and_oversized_input_cannot_reserve_or_call(self):
        await self.grants()
        oversized=await self.call(messages=[{'role':'user','content':'x'*5000}])
        self.assertEqual(oversized.status,OperationStatus.VALIDATION_ERROR)
        self.policy['expires_at']=(datetime.now(UTC)-timedelta(seconds=1)).isoformat()
        settings.AI_BUDGET_POLICY_JSON=json.dumps(self.policy)
        expired=await self.call()
        self.assertEqual(expired.status,OperationStatus.CONFIGURATION_REQUIRED)
        self.assertEqual(self.calls,0);self.assertEqual(await self.rows(EntitlementReservation),[])

    async def test_budget_durability_does_not_commit_unrelated_caller_mutations(self):
        await self.grants()
        self.f.db.add(AuditLog(organization_id=self.f.org_a,actor_id=self.f.a,action='synthetic.pending_model',
            resource_type='synthetic',resource_id='rollback'))
        self.assertTrue((await self.call()).success)
        await self.f.db.rollback()
        count=await self.f.db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.organization_id==self.f.org_a,AuditLog.action=='synthetic.pending_model'))
        self.assertEqual(count,0)
        self.assertEqual(len(await self.rows(EntitlementConsumption)),1)

    async def test_installed_openai_sdk_uses_one_mock_http_attempt_and_closes_client(self):
        # Actual installed SDK, synthetic key, in-process HTTP transport; no DNS/account I/O.
        import openai
        await self.grants()
        observed=[];clients=[];real_client=openai.AsyncOpenAI
        def boundary(request):
            observed.append(json.loads(request.content))
            return httpx.Response(200,json={'id':'synthetic-response','object':'chat.completion','created':0,
                'model':'synthetic-budget-model','choices':[{'index':0,'message':{'role':'assistant',
                    'content':'Synthetic SDK response'},'finish_reason':'stop'}],
                'usage':{'prompt_tokens':2,'completion_tokens':3,'total_tokens':5}})
        def constructor(**kwargs):
            self.assertEqual(kwargs['max_retries'],0)
            client=real_client(**kwargs,http_client=httpx.AsyncClient(transport=httpx.MockTransport(boundary)))
            clients.append(client);return client
        self.gateway._build_router=lambda model:LLMRouter(OpenAIAdapter('synthetic-offline-key',model=model))
        with patch.object(openai,'AsyncOpenAI',side_effect=constructor):result=await self.call()
        self.assertTrue(result.success,result.to_dict())
        self.assertEqual(result.input_tokens,2);self.assertEqual(len(observed),1)
        self.assertEqual(observed[0]['model'],'synthetic-budget-model')
        self.assertTrue(clients[0].is_closed())

    async def test_installed_google_sdk_does_not_retry_mock_500_or_read_timeout(self):
        await self.grants()
        self.policy['provider']='google'
        settings.AI_PROVIDER='gemini';settings.AI_BUDGET_POLICY_JSON=json.dumps(self.policy)
        self.gateway._build_router=lambda model:LLMRouter(GoogleAdapter('synthetic-offline-key',model=model))
        for failure in ['status500','readtimeout']:
            observed=[]
            def boundary(request):
                observed.append(request)
                if failure=='readtimeout':raise httpx.ReadTimeout('Synthetic private failure')
                return httpx.Response(500,json={'error':{'code':500,'status':'INTERNAL','message':'Synthetic private failure'}})
            with self.subTest(failure=failure),patch('httpx.AsyncHTTPTransport',return_value=httpx.MockTransport(boundary)):
                result=await self.call(operation_id=str(uuid.uuid4()))
            self.assertFalse(result.success)
            self.assertEqual(len(observed),1)
            self.assertNotIn('Synthetic private failure',result.error_message or '')

    async def test_capability_cannot_be_reused_for_a_second_transport(self):
        from app.infrastructure.ai_gateway.model_budget import consume_model_handoff,ModelHandoffDenied
        await self.grants()
        async def twice(messages,tools,max_tokens,temperature):
            result=await self.provider(messages,tools,max_tokens,temperature)
            with self.assertRaises(ModelHandoffDenied):
                consume_model_handoff('openai','synthetic-budget-model',messages,tools,max_tokens,temperature)
            return result
        self.adapter.complete.side_effect=twice
        self.assertTrue((await self.call()).success);self.assertEqual(self.calls,1)

    async def test_capability_rejects_changed_payload_before_consumption(self):
        from app.infrastructure.ai_gateway.model_budget import consume_model_handoff,ModelHandoffDenied
        await self.grants()
        async def changed(messages,tools,max_tokens,temperature):
            with self.assertRaises(ModelHandoffDenied):
                consume_model_handoff('openai','synthetic-budget-model',[{'role':'user','content':'Changed'}],tools,max_tokens,temperature)
            return await self.provider(messages,tools,max_tokens,temperature)
        self.adapter.complete.side_effect=changed
        self.assertTrue((await self.call()).success);self.assertEqual(self.calls,1)

    async def test_revoked_role_between_reservation_and_claim_cannot_submit(self):
        from app.modules.billing.services.entitlement_service import EntitlementService
        await self.grants()
        original=EntitlementService.reserve_bundle
        async def revoke(service,*args,**kwargs):
            rows=await original(service,*args,**kwargs)
            member=await self.f.db.scalar(select(OrganizationMember).where(
                OrganizationMember.organization_id==self.f.org_a,OrganizationMember.broker_id==self.f.a))
            member.role='viewer';await self.f.db.commit()
            return rows
        with patch.object(EntitlementService,'reserve_bundle',new=revoke):result=await self.call()
        self.assertEqual(result.status,OperationStatus.UNAUTHORIZED)
        self.assertEqual(self.calls,0)
        self.assertTrue(all(row.status=='RESERVED' for row in await self.rows(EntitlementReservation)))

    async def test_lost_settlement_acknowledgement_keeps_holds_without_another_call(self):
        from app.modules.billing.services.entitlement_service import EntitlementService
        await self.grants()
        with patch.object(EntitlementService,'settle_bundle',side_effect=RuntimeError('Synthetic unavailable acknowledgement')):
            result=await self.call()
        self.assertEqual(result.status,OperationStatus.PENDING)
        self.assertEqual(result.request_id,self.operation)
        self.assertEqual(result.attempt_status,'UNKNOWN')
        self.assertTrue(all(row.status=='SUBMITTED' for row in await self.rows(EntitlementReservation)))
        self.assertEqual((await self.call()).status,OperationStatus.PENDING)
        self.assertEqual(self.calls,1)

    async def test_foreign_actor_configuration_failure_cannot_append_tenant_trace(self):
        self.gateway._build_router=lambda model:None
        result=await self.call(actor_id=str(self.f.b))
        self.assertEqual(result.status,OperationStatus.CONFIGURATION_REQUIRED)
        self.assertEqual(await self.rows(AIRequestRecord),[])

    async def test_copied_context_cannot_use_a_capability_after_the_scope_closes(self):
        from app.infrastructure.ai_gateway.model_budget import consume_model_handoff,ModelHandoffDenied
        await self.grants()
        ready=asyncio.Event();tasks=[]
        async def unused(messages,tools,max_tokens,temperature):
            async def late():
                await ready.wait()
                with self.assertRaises(ModelHandoffDenied):
                    consume_model_handoff('openai','synthetic-budget-model',messages,tools,max_tokens,temperature)
            tasks.append(asyncio.create_task(late()))
            return LLMResponse(content='',success=False,attempt_status='NOT_SUBMITTED')
        self.adapter.complete.side_effect=unused
        result=await self.call()
        self.assertFalse(result.success)
        ready.set();await asyncio.gather(*tasks)
        self.assertTrue(all(row.actual_quantity==0 for row in await self.rows(EntitlementReservation)))
