"""Unknown usage/prices are not zero or measured profit. SDK responses are explicit doubles."""
import sys
import types
import unittest
import uuid
from datetime import UTC,datetime,timedelta
from decimal import Decimal
from unittest.mock import AsyncMock,MagicMock,patch

from sqlalchemy import func,select
from v6_fixtures import TenantFixture
from app.infrastructure.ai_gateway.gateway import AIGateway,AIGatewayResult,OperationStatus
from app.models.ai_foundation_models import AIRequestRecord
from app.models.audit_log import AuditLog
from app.models.billing_models import CostEvent,CanonicalInvoice
from app.modules.ai_agent.llm_router.base_adapter import LLMResponse
from app.modules.ai_agent.llm_router.adapters.openai_adapter import OpenAIAdapter
from app.modules.ai_agent.monitoring.tracker import AgentMonitoringTracker
from app.modules.billing.services.cost_ledger_service import CostLedgerService
from app.modules.billing.services.subscription_engine import SubscriptionEngine
from app.modules.billing.services.unit_economics_service import UnitEconomicsService
from app.models.agent_models import LLMUsage,AgentSession
from app.models.broker import Broker
from app.config import settings


class CostEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=TenantFixture(transactional=False,separate_organizations=True)
        self.addAsyncCleanup(self.f.teardown);await self.f.setup()

    def test_absent_usage_and_cost_have_no_zero_defaults(self):
        response=LLMResponse(content='',success=False)
        for value in [response.cost_usd,response.prompt_tokens,response.completion_tokens,response.total_tokens]:
            self.assertIsNone(value)
        self.assertIsNone(AIGatewayResult(status=OperationStatus.FAILED).cost)

    async def test_gateway_configuration_failure_records_unknown_cost_and_usage(self):
        gateway=AIGateway(self.f.db)
        with patch.object(gateway,'_build_router',return_value=None):
            result=await gateway.complete(organization_id=self.f.org_a,actor_id=str(self.f.a),
                feature='synthetic_cost_evidence',messages=[])
        self.assertIsNone(result.cost)
        await self.f.db.commit()
        row=await self.f.db.scalar(select(AIRequestRecord).where(AIRequestRecord.request_id==result.request_id))
        self.assertIsNotNone(row)
        self.assertIsNone(row.cost)
        self.assertIsNone(row.input_tokens)
        self.assertIsNone(row.output_tokens)
        self.assertEqual(row.cost_status,'UNKNOWN')
        self.assertEqual(row.usage_status,'UNKNOWN')

    async def sdk_result(self,usage):
        response=types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(
            content='Synthetic recorded provider text',tool_calls=[]),finish_reason='stop')],usage=usage)
        client=types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(
            create=AsyncMock(return_value=response))),close=AsyncMock())
        constructor=MagicMock(return_value=client)
        module=types.ModuleType('openai');module.AsyncOpenAI=constructor
        # SDK parser isolation only; durable handoff issuance has separate real-PG tests.
        with patch.dict(sys.modules,{'openai':module}),patch(
                'app.modules.ai_agent.llm_router.adapters.openai_adapter.consume_model_handoff'):
            result=await OpenAIAdapter('synthetic-offline-key',model='operator-selected-model').complete(
                [{'role':'user','content':'Synthetic parser fixture'}])
        self.assertEqual(constructor.call_args.kwargs['max_retries'],0)
        self.assertEqual(client.close.await_count,1)
        self.assertEqual(client.chat.completions.create.call_args.kwargs['model'],'operator-selected-model')
        return result

    async def test_provider_token_usage_does_not_supply_a_vendor_tariff(self):
        result=await self.sdk_result(types.SimpleNamespace(prompt_tokens=10,completion_tokens=3,total_tokens=13))
        self.assertTrue(result.success)
        self.assertIsNone(result.cost_usd)
        self.assertEqual(result.prompt_tokens,10)
        self.assertEqual(result.completion_tokens,3)
        self.assertEqual(result.total_tokens,13)
        self.assertEqual(result.usage_status,'PROVIDER_REPORTED')

    async def test_missing_provider_usage_remains_unknown_when_text_exists(self):
        result=await self.sdk_result(None)
        self.assertTrue(result.success)
        self.assertIsNone(result.prompt_tokens)
        self.assertIsNone(result.completion_tokens)
        self.assertIsNone(result.total_tokens)
        self.assertEqual(result.usage_status,'UNKNOWN')
        self.assertIsNone(result.cost_usd)

    async def test_empty_agent_metrics_cannot_claim_free_usage_or_met_latency_target(self):
        result=await AgentMonitoringTracker().get_summary_stats(self.f.db,str(self.f.org_a))
        for key in ['total_cost_usd','avg_latency_ms','performance_target_met','qualification_rate_pct','escalation_rate_pct']:
            self.assertIsNone(result[key],key)

    async def test_unpriced_ai_event_has_no_guessed_rate_currency_or_vendor(self):
        row=await CostLedgerService(self.f.db).log_ai_cost(self.f.org_a,'gpt-compatible-unverified',1000,1000)
        self.assertIsNone(row.unit_cost)
        self.assertIsNone(row.total_cost)
        self.assertIsNone(row.currency)
        self.assertEqual(row.vendor,'UNKNOWN')
        self.assertEqual(row.cost_status,'UNKNOWN')

    async def test_unpriced_sms_event_does_not_inherit_a_whatsapp_rate(self):
        row=await CostLedgerService(self.f.db).log_messaging_cost(self.f.org_a,50,channel='SMS')
        self.assertIsNone(row.unit_cost)
        self.assertIsNone(row.total_cost)
        self.assertIsNone(row.currency)
        self.assertEqual(row.cost_status,'UNKNOWN')

    async def test_explicit_estimate_is_labelled_and_metadata_cannot_override_evidence(self):
        row=await CostLedgerService(self.f.db).log_ai_cost(self.f.org_a,'synthetic-model',1000,500,
            estimated_cost_usd=Decimal('.05'),metadata={'cost_evidence_status':'RECONCILED','input_tokens':0})
        self.assertEqual(row.cost_status,'ESTIMATED')
        self.assertEqual(row.total_cost,Decimal('.05'))
        self.assertEqual(row.metadata_payload['cost_evidence_status'],'ESTIMATED')
        self.assertEqual(row.metadata_payload['input_tokens'],1000)

    async def test_invalid_usage_and_nonfinite_estimates_never_append_cost_events(self):
        service=CostLedgerService(self.f.db)
        for operation in [lambda:service.log_ai_cost(self.f.org_a,'synthetic',True,1),
            lambda:service.log_ai_cost(self.f.org_a,'synthetic',-1,1),
            lambda:service.log_ai_cost(self.f.org_a,'synthetic',1,1,estimated_cost_usd=Decimal('NaN')),
            lambda:service.log_messaging_cost(self.f.org_a,-1)]:
            with self.subTest(operation=operation),self.assertRaises(ValueError):await operation()
        count=await self.f.db.scalar(select(func.count()).select_from(CostEvent).where(CostEvent.organization_id==self.f.org_a))
        self.assertEqual(count,0)

    async def invoice(self,currency,amount):
        account=await SubscriptionEngine(self.f.db).ensure_billing_account(self.f.org_a,'synthetic@example.invalid')
        now=datetime.now(UTC)
        self.f.db.add(CanonicalInvoice(organization_id=self.f.org_a,billing_account_id=account.id,
            invoice_number='SYNTH-'+uuid.uuid4().hex,status='PAID',currency=currency,subtotal=amount,total=amount,
            amount_paid=amount,amount_due=Decimal(0),due_date=now,paid_at=now))
        await self.f.db.commit()

    async def snapshot(self):
        now=datetime.now(UTC)
        return await UnitEconomicsService(self.f.db).compute_snapshot(self.f.org_a,now-timedelta(days=1),
            now+timedelta(days=1),reporting_currency='INR')

    async def test_mixed_invoice_currencies_are_not_added_without_fx_evidence(self):
        await self.invoice('INR',Decimal(100));await self.invoice('EUR',Decimal(50))
        result=await self.snapshot()
        self.assertIsNone(result.gross_revenue)
        self.assertIsNone(result.net_revenue)
        self.assertIsNone(result.gross_profit)
        self.assertTrue(result.data_quality_notes['missing_fx'])

    async def test_unpriced_costs_cannot_produce_a_measured_profit_or_run_rate(self):
        await self.invoice('INR',Decimal(100))
        await CostLedgerService(self.f.db).log_ai_cost(self.f.org_a,'synthetic',100,100)
        await self.f.db.commit()
        result=await self.snapshot()
        self.assertEqual(result.gross_revenue,Decimal(100))
        for value in [result.ai_cost,result.total_variable_cost,result.gross_profit,result.gross_margin_pct,result.mrr,result.arr]:
            self.assertIsNone(value)
        self.assertEqual(result.evidence_status,'RECORDED_ONLY')
        self.assertEqual(result.data_quality_notes['cost_coverage'],'UNVERIFIED')

    async def test_cost_append_does_not_commit_an_unrelated_business_write(self):
        marker='synthetic.pending_business_change'
        self.f.db.add(AuditLog(organization_id=self.f.org_a,actor_id=self.f.a,action=marker,
            resource_type='synthetic',resource_id='not-committed'))
        await CostLedgerService(self.f.db).log_ai_cost(self.f.org_a,'synthetic',1,1)
        await self.f.db.rollback()
        count=await self.f.db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.organization_id==self.f.org_a,AuditLog.action==marker))
        self.assertEqual(count,0)

    async def test_usage_http_preserves_unknown_totals_with_a_real_record(self):
        session=AgentSession(session_token=uuid.uuid4().hex,organization_id=str(self.f.org_a),
            lead_id=str(uuid.uuid4()),channel='SYNTHETIC')
        self.f.db.add(session);await self.f.db.flush()
        self.f.db.add(LLMUsage(session_id=session.id,turn_index=1,organization_id=str(self.f.org_a),provider='synthetic',model='synthetic',
            prompt_tokens=None,completion_tokens=None,total_tokens=None,cost_usd=None))
        await self.f.db.commit()
        response=await self.f.client.get('/api/v1/ai-agent/v1/llm/usage')
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        self.assertEqual(data['sample_count'],1)
        self.assertEqual(data['unknown_usage_rows'],1)
        self.assertIsNone(data['total_tokens']);self.assertIsNone(data['total_cost_usd'])

    async def test_admin_report_requires_currency_and_returns_null_unverified_profit(self):
        broker=await self.f.db.get(Broker,self.f.a)
        with patch.object(settings,'SUPER_ADMIN_EMAILS',[broker.email]):
            base=f'/api/v1/billing/admin/unit-economics/{self.f.org_a}'
            missing=await self.f.client.get(base)
            self.assertEqual(missing.status_code,422,missing.text)
            response=await self.f.client.get(base+'?currency=INR')
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.headers.get('cache-control'),'no-store')
            self.assertIsNone(response.json()['gross_profit'])
            self.assertEqual(response.json()['evidence_status'],'RECORDED_ONLY')
            unavailable=await self.f.client.get(f'/api/v1/billing/admin/unit-economics/{uuid.uuid4()}?currency=INR')
            self.assertEqual(unavailable.status_code,404,unavailable.text)


class CostTelemetryTests(unittest.TestCase):
    def test_missing_cost_cannot_pass_evaluation_or_sum_to_free_usage(self):
        from app.modules.observability.ai_evaluator import AIEvaluator,GoldenSample,EvalOutcome
        evaluator=AIEvaluator(test_mode=True)
        result=evaluator.evaluate_response(GoldenSample('synthetic','text','text','text'),'text','synthetic',1,1,1,None)
        self.assertEqual(result.outcome,EvalOutcome.PENDING)
        report=evaluator.report()
        self.assertEqual(report['status'],'PENDING');self.assertIsNone(report['total_cost_usd'])
        self.assertEqual(report['evaluation_basis'],'SYNTHETIC_FIXED_SCORES')

    def test_unknown_metrics_have_unknown_counters_without_zero_cost_or_tokens(self):
        from app.modules.metrics.prometheus_collector import PrometheusMetricsCollector
        collector=PrometheusMetricsCollector()
        collector.record_ai_usage('synthetic',None,None,None)
        self.assertEqual(collector.ai_unknown_cost_requests_total['synthetic'],1)
        self.assertEqual(collector.ai_unknown_usage_requests_total['synthetic'],1)
        self.assertNotIn('synthetic',collector.ai_prompt_tokens_total)
        self.assertNotIn('synthetic',collector.ai_cost_usd_total)
        with self.assertRaises(ValueError):collector.record_ai_usage('synthetic',True,1,float('nan'))
        self.assertEqual(collector.ai_requests_total,1)

    def test_inconsistent_reported_token_counts_are_not_certified_as_complete(self):
        response=LLMResponse(content='synthetic',prompt_tokens=10,completion_tokens=3,total_tokens=999)
        self.assertEqual(response.usage_status,'INCONSISTENT_PROVIDER_REPORTED')
        self.assertEqual(response.total_tokens,999)
