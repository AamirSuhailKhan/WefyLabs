import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, AsyncMock, patch
import pytest
from app.modules.ai_agent.llm_router.adapters.openai_adapter import OpenAIAdapter
from app.modules.ai_agent.llm_router.adapters.anthropic_adapter import AnthropicAdapter


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["openai", "anthropic"])
@pytest.mark.parametrize("outcome", ["success", "error", "cancel"])
async def test_sdk_client_lifecycle_and_safe_errors(provider, outcome):
    """SDK lifecycle under an explicit offline admission double, not budget acceptance."""
    client = SimpleNamespace(close=AsyncMock())
    if provider == "openai":
        completion = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Synthetic answer", tool_calls=[]), finish_reason="stop")], usage=SimpleNamespace(prompt_tokens=4, completion_tokens=3))
        create = AsyncMock(return_value=completion)
        client.chat = SimpleNamespace(completions=SimpleNamespace(create=create))
        module = SimpleNamespace(AsyncOpenAI=MagicMock(return_value=client))
        factory = module.AsyncOpenAI
        adapter = OpenAIAdapter("synthetic-offline-key", "operator-selected-model")
    else:
        completion = SimpleNamespace(content=[SimpleNamespace(type="text", text="Synthetic answer")], usage=SimpleNamespace(input_tokens=4, output_tokens=3), stop_reason="end_turn")
        create = AsyncMock(return_value=completion)
        client.messages = SimpleNamespace(create=create)
        module = SimpleNamespace(AsyncAnthropic=MagicMock(return_value=client))
        factory = module.AsyncAnthropic
        adapter = AnthropicAdapter("synthetic-offline-key", "operator-selected-model")
    if outcome == "error":
        create.side_effect = RuntimeError("token=synthetic-do-not-expose")
    elif outcome == "cancel":
        create.side_effect = asyncio.CancelledError()
    admission_path = f"app.modules.ai_agent.llm_router.adapters.{provider}_adapter.consume_model_handoff"
    with patch.dict(sys.modules, {provider: module}), patch(admission_path) as admission:
        if outcome == "cancel":
            with pytest.raises(asyncio.CancelledError):
                await adapter.complete([{"role": "user", "content": "Synthetic request"}])
        else:
            response = await adapter.complete([{"role": "user", "content": "Synthetic request"}])
            assert response.success is (outcome == "success")
            assert "synthetic-do-not-expose" not in (response.error or "")
        client.close.assert_awaited_once()
        admission.assert_called_once_with(provider, "operator-selected-model",
            [{"role": "user", "content": "Synthetic request"}], None, 1024, 0.3)
        assert factory.call_args.kwargs["max_retries"] == 0
        assert factory.call_args.kwargs["timeout"] == 25.0
