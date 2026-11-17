"""
Anthropic Claude Adapter — Claude 3.5 Sonnet with tool use support.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from app.modules.ai_agent.llm_router.base_adapter import BaseLLMAdapter, LLMResponse
from app.infrastructure.ai_gateway.model_budget import consume_model_handoff,ModelHandoffDenied



class AnthropicAdapter(BaseLLMAdapter):
    def __init__(self, api_key: str, model: str = "claude-3-5-sonnet-20241022"):
        self._api_key = api_key
        self._model = model

    @property
    def provider_name(self) -> str:
        return "anthropic"

    @property
    def supports_tool_calling(self) -> bool:
        return True

    async def complete(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> LLMResponse:
        try:
            import anthropic  # type: ignore
        except ImportError:
            return LLMResponse(content="", success=False,
                               error="anthropic package not installed",
                               provider=self.provider_name, model=self._model,attempt_status='NOT_SUBMITTED')

        try:
            consume_model_handoff(self.provider_name,self._model,messages,tools,max_tokens,temperature)
        except ModelHandoffDenied as error:
            return LLMResponse(content='',success=False,provider=self.provider_name,model=self._model,
                attempt_status='NOT_SUBMITTED',error=str(error))

        client = anthropic.AsyncAnthropic(api_key=self._api_key, max_retries=0, timeout=25.0)

        # Anthropic separates system from messages
        system_content = ""
        user_messages = []
        for m in messages:
            if m["role"] == "system":
                system_content += m["content"] + "\n"
            else:
                user_messages.append(m)

        kwargs: Dict[str, Any] = {
            "model": self._model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": user_messages,
        }
        if system_content:
            kwargs["system"] = system_content.strip()
        if tools:
            # Convert OpenAI tool format to Anthropic tool format
            anthropic_tools = [
                {
                    "name": t["function"]["name"],
                    "description": t["function"].get("description", ""),
                    "input_schema": t["function"].get("parameters", {}),
                }
                for t in tools
            ]
            kwargs["tools"] = anthropic_tools

        t0 = time.monotonic()
        try:
            response = await client.messages.create(**kwargs)
        except Exception as exc:
            return LLMResponse(content="", success=False, error=f"Anthropic request failed ({type(exc).__name__})",
                               provider=self.provider_name, model=self._model)
        finally:
            await client.close()
        latency_ms = int((time.monotonic() - t0) * 1000)

        content = ""
        parsed_tools: List[Dict[str, Any]] = []
        for block in response.content:
            if block.type == "text":
                content += block.text
            elif block.type == "tool_use":
                parsed_tools.append({"name": block.name, "arguments": block.input})

        in_tok = getattr(response.usage,"input_tokens",None)
        out_tok = getattr(response.usage,"output_tokens",None)

        return LLMResponse(
            content=content,
            tool_calls=parsed_tools,
            prompt_tokens=in_tok,
            completion_tokens=out_tok,
            total_tokens=getattr(response.usage,"total_tokens",None),
            cost_usd=None,
            latency_ms=latency_ms,
            provider=self.provider_name,
            model=self._model,
            finish_reason=response.stop_reason or "stop",
            success=True,
            attempt_status="RESPONSE_RECEIVED",
        )

    async def is_available(self) -> bool:
        """No unbudgeted remote probe; this is not a provider health observation."""
        return False
