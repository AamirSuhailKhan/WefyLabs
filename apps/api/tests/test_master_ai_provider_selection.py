"""Offline provider selection, failure boundaries and truthful fallback results."""
import asyncio
import uuid
from unittest.mock import AsyncMock

import pytest
from app.config import settings
from app.infrastructure.ai_gateway.gateway import AIGateway, OperationStatus, ModelRouter
from app.modules.ai_agent.llm_router.provider_factory import configured_router
from app.modules.ai_agent.llm_router.base_adapter import LLMResponse
from app.modules.ai_agent.llm_router.router import LLMRouter, _CircuitBreaker


@pytest.mark.parametrize("provider,key_field", [("openai", "OPENAI_API_KEY"), ("anthropic", "ANTHROPIC_API_KEY"), ("gemini", "GEMINI_API_KEY")])
def test_selected_provider_uses_existing_adapter_and_explicit_model(monkeypatch, provider, key_field):
    monkeypatch.setattr(settings, "AI_PROVIDER", provider)
    monkeypatch.setattr(settings, "AI_MODEL", "operator-selected-model")
    monkeypatch.setattr(settings, key_field, "synthetic-offline-key")
    router = configured_router(settings)
    assert router.primary.provider_name in {provider, "google" if provider == "gemini" else provider}
    assert router.primary._model == "operator-selected-model"
    assert ModelRouter().select("qualification") == "operator-selected-model"


def test_non_gemini_provider_without_model_fails_configuration(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "openai")
    monkeypatch.setattr(settings, "AI_MODEL", None)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "synthetic-offline-key")
    assert configured_router(settings) is None


@pytest.mark.asyncio
async def test_gateway_does_not_claim_rule_fallback_as_ai_success(monkeypatch):
    router = AsyncMock()
    router.route.return_value = LLMResponse(content="A rule-based greeting", provider="rule_fallback", model="deterministic", success=True)
    gateway = AIGateway()
    monkeypatch.setattr(gateway, "_build_router", lambda model: router)
    monkeypatch.setattr(gateway, "_dispatch", AsyncMock(return_value=router.route.return_value))
    result = await gateway.complete(organization_id=uuid.uuid4(), feature="summary", messages=[])
    assert result.status == OperationStatus.PROVIDER_UNAVAILABLE
    assert not result.success
    assert not result.content


@pytest.mark.asyncio
async def test_gateway_rejects_empty_provider_success(monkeypatch):
    router = AsyncMock()
    router.route.return_value = LLMResponse(content="", provider="openai", success=True)
    gateway = AIGateway()
    monkeypatch.setattr(gateway, "_build_router", lambda model: router)
    monkeypatch.setattr(gateway, "_dispatch", AsyncMock(return_value=router.route.return_value))
    result = await gateway.complete(organization_id=uuid.uuid4(), feature="summary", messages=[])
    assert result.status == OperationStatus.PROVIDER_UNAVAILABLE


@pytest.mark.asyncio
async def test_timeout_is_bounded_and_does_not_multiply_unknown_attempts():
    _CircuitBreaker._failures.clear()
    _CircuitBreaker._open_until.clear()
    primary, fallback = AsyncMock(), AsyncMock()
    primary.provider_name, fallback.provider_name = "slow-test-provider", "fallback-test-provider"
    async def slow(*args):
        await asyncio.sleep(10)
    primary.complete.side_effect = slow
    fallback.complete.return_value = LLMResponse(content="Actual adapter result", provider="fallback-test-provider")
    result = await LLMRouter(primary, fallback, timeout_seconds=0.01, max_retries=1).route([])
    assert not result.success
    assert result.attempt_status == 'UNKNOWN'
    assert primary.complete.await_count == 1
    fallback.complete.assert_not_awaited()
