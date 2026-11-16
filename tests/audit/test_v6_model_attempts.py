"""Explicit adapter doubles prove one attempt and conservative ambiguous failure handling."""
import asyncio
import unittest
from unittest.mock import AsyncMock

from app.modules.ai_agent.llm_router.base_adapter import LLMResponse
from app.modules.ai_agent.llm_router.router import LLMRouter,_CircuitBreaker
from app.modules.ai_agent.llm_router.adapters.google_adapter import GoogleAdapter


class ModelAttemptTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        _CircuitBreaker._failures.clear();_CircuitBreaker._open_until.clear()
        self.primary=AsyncMock();self.primary.provider_name='synthetic-primary'
        self.fallback=AsyncMock();self.fallback.provider_name='synthetic-fallback'
        self.fallback.complete.return_value=LLMResponse(content='Second billable attempt',provider='synthetic-fallback')

    async def call(self):
        return await LLMRouter(self.primary,self.fallback,timeout_seconds=.01,max_retries=2).route(
            [{'role':'user','content':'Synthetic request'}])

    async def test_timeout_does_not_retry_or_fall_back_after_unknown_handoff(self):
        async def slow(*args):await asyncio.sleep(1)
        self.primary.complete.side_effect=slow
        result=await self.call()
        self.assertFalse(result.success)
        self.assertEqual(result.attempt_status,'UNKNOWN')
        self.assertEqual(self.primary.complete.await_count,1)
        self.fallback.complete.assert_not_awaited()
        self.assertIsNone(result.cost_usd)

    async def test_connection_error_does_not_prove_the_provider_was_unused(self):
        self.primary.complete.side_effect=ConnectionError('Synthetic ambiguous connection')
        result=await self.call()
        self.assertFalse(result.success);self.assertEqual(result.attempt_status,'UNKNOWN')
        self.assertEqual(self.primary.complete.await_count,1)
        self.fallback.complete.assert_not_awaited()

    async def test_failed_return_with_unknown_status_cannot_trigger_paid_fallback(self):
        self.primary.complete.return_value=LLMResponse(content='',success=False,error='Synthetic provider uncertainty')
        result=await self.call()
        self.assertFalse(result.success)
        self.fallback.complete.assert_not_awaited()
        self.assertEqual(result.attempt_status,'UNKNOWN')

    async def test_empty_provider_response_is_not_success_or_permission_for_second_call(self):
        self.primary.complete.return_value=LLMResponse(content='',success=True,prompt_tokens=10,
            completion_tokens=0,total_tokens=10,attempt_status='RESPONSE_RECEIVED')
        result=await self.call()
        self.assertFalse(result.success)
        self.assertEqual(result.prompt_tokens,10)
        self.assertEqual(result.attempt_status,'RESPONSE_RECEIVED')
        self.fallback.complete.assert_not_awaited()

    async def test_known_pre_submission_failure_can_use_labelled_local_rules(self):
        self.primary.complete.return_value=LLMResponse(content='',success=False,attempt_status='NOT_SUBMITTED')
        result=await self.call()
        self.assertEqual(result.provider,'rule_fallback')
        self.assertEqual(result.attempt_status,'NOT_SUBMITTED')
        self.fallback.complete.assert_not_awaited()

    async def test_invalid_output_bounds_never_reach_an_adapter(self):
        for value in [True,-1,0,2049,2.5]:
            with self.subTest(value=value):
                result=await LLMRouter(self.primary,self.fallback).route([],max_tokens=value)
                self.assertFalse(result.success)
                self.assertEqual(result.attempt_status,'NOT_SUBMITTED')
        self.primary.complete.assert_not_awaited();self.fallback.complete.assert_not_awaited()

    async def test_owned_success_has_exactly_one_primary_and_no_extra_attempt(self):
        self.primary.complete.return_value=LLMResponse(content='Synthetic response',provider='synthetic-primary')
        result=await self.call()
        self.assertTrue(result.success);self.assertEqual(result.attempt_status,'RESPONSE_RECEIVED')
        self.assertEqual(self.primary.complete.await_count,1);self.fallback.complete.assert_not_awaited()

    def test_operator_model_is_never_silently_replaced_by_an_alias(self):
        for model in ['gemini-1.5-flash','gemini-1.5-pro','gemini-2.0-flash','gemini-3.1-pro']:
            with self.subTest(model=model):self.assertEqual(GoogleAdapter('synthetic',model=model)._model,model)
