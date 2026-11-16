"""One bounded primary model attempt with explicit uncertainty and local rules.

Configured paid fallbacks and legacy retry settings cannot authorize additional
requests. Invalid input/output bounds are rejected before an adapter is called.
"""
from __future__ import annotations

import logging
import asyncio
import time
from typing import Any, Dict, List, Optional

from app.modules.ai_agent.llm_router.base_adapter import BaseLLMAdapter, LLMResponse
from app.modules.ai_agent.prompt_engine.templates import FALLBACK_RULE_RESPONSE

logger = logging.getLogger("wefylabs.llm_router")

# ─── Cost Control ──────────────────────────────────────────────────────────────
MAX_TOKENS_CAP = 2048  # Hard ceiling on token budget per LLM call


# ─── Circuit Breaker State ──────────────────────────────────────────────────────────────

class _CircuitBreaker:
    """Per-provider lightweight circuit breaker."""
    _failures: Dict[str, int] = {}
    _open_until: Dict[str, float] = {}
    THRESHOLD = 3
    OPEN_SECONDS = 60.0

    @classmethod
    def record_failure(cls, provider: str) -> None:
        cls._failures[provider] = cls._failures.get(provider, 0) + 1
        if cls._failures[provider] >= cls.THRESHOLD:
            cls._open_until[provider] = time.monotonic() + cls.OPEN_SECONDS
            logger.warning(
                "[LLMRouter] circuit_breaker_opened",
                extra={"provider": provider, "failures": cls._failures[provider], "open_seconds": cls.OPEN_SECONDS},
            )

    @classmethod
    def record_success(cls, provider: str) -> None:
        was_open = provider in cls._open_until
        cls._failures[provider] = 0
        cls._open_until.pop(provider, None)
        if was_open:
            logger.info(
                "[LLMRouter] circuit_breaker_closed",
                extra={"provider": provider},
            )

    @classmethod
    def is_open(cls, provider: str) -> bool:
        until = cls._open_until.get(provider, 0)
        if until and time.monotonic() < until:
            return True
        if until and time.monotonic() >= until:
            # Reset after timeout
            cls._open_until.pop(provider, None)
            cls._failures[provider] = 0
            logger.info(
                "[LLMRouter] circuit_breaker_reset_after_timeout",
                extra={"provider": provider},
            )
        return False


# ─── LLM Router ───────────────────────────────────────────────────────────────

class LLMRouter:
    """One bounded primary attempt. Ambiguous outcomes never authorize a retry.

    The fallback constructor argument is retained for old callers, but a second
    paid provider requires its own explicit durable budget operation. Only a
    known NOT_SUBMITTED result can select the labelled local rule response.
    """
    def __init__(self,primary:BaseLLMAdapter,fallback:Optional[BaseLLMAdapter]=None,
                 timeout_seconds:float=25.0,max_retries:int=0):
        import math
        if isinstance(timeout_seconds,bool) or not isinstance(timeout_seconds,(int,float)) or not math.isfinite(timeout_seconds) or not 0<timeout_seconds<=120:
            raise ValueError('Provider deadline must be finite and within120seconds.')
        if type(max_retries) is not int or not 0<=max_retries<=2:
            raise ValueError('Invalid legacy retry configuration.')
        self.primary=primary;self.fallback=fallback;self.timeout_seconds=timeout_seconds
        self.max_retries=0  # Legacy configuration cannot multiply paid attempts.

    async def _complete(self,adapter,messages,tools,max_tokens,temperature):
        try:
            result=await asyncio.wait_for(adapter.complete(messages,tools,max_tokens,temperature),
                timeout=self.timeout_seconds)
            if not isinstance(result,LLMResponse):raise TypeError('Invalid normalized provider result')
            if result.success and result.provider!='rule_fallback':
                result.attempt_status='RESPONSE_RECEIVED'
                if not (result.content or result.tool_calls):
                    result.success=False;result.error='Provider returned no usable content or tool call'
            return result
        except (TimeoutError,ConnectionError):
            return LLMResponse(content='',success=False,provider=adapter.provider_name,
                attempt_status='UNKNOWN',error='Provider outcome is unknown; do not retry without reconciliation')
        except Exception:
            return LLMResponse(content='',success=False,provider=adapter.provider_name,
                attempt_status='UNKNOWN',error='Provider request failed with an unknown outcome')

    async def route(self,messages:List[Dict[str,str]],tools:Optional[List[Dict[str,Any]]]=None,
                    max_tokens:int=1024,temperature:float=.3,current_state:str='greeting')->LLMResponse:
        import json
        import math
        valid=(type(max_tokens) is int and 1<=max_tokens<=MAX_TOKENS_CAP
            and not isinstance(temperature,bool) and isinstance(temperature,(int,float))
            and math.isfinite(temperature) and 0<=temperature<=2
            and isinstance(messages,list) and len(messages)<=128
            and (tools is None or isinstance(tools,list) and len(tools)<=64))
        try:
            if not valid or len(json.dumps({'messages':messages,'tools':tools},ensure_ascii=False,
                    allow_nan=False).encode('utf-8'))>65536:raise ValueError('Invalid bounded model input')
        except (ValueError,TypeError,UnicodeError,OverflowError):
            return LLMResponse(content='',success=False,attempt_status='NOT_SUBMITTED',
                error='Model input or output bounds are invalid')
        if _CircuitBreaker.is_open(self.primary.provider_name):
            return self._rule_fallback(current_state)
        result=await self._complete(self.primary,messages,tools,max_tokens,temperature)
        if result.success:
            _CircuitBreaker.record_success(self.primary.provider_name)
            return result
        _CircuitBreaker.record_failure(self.primary.provider_name)
        if result.attempt_status=='NOT_SUBMITTED':return self._rule_fallback(current_state)
        # No SDK exception, refusal, empty response or missing usage is proof of
        # an unused request. Preserve the response/usage and uncertain cost.
        return result

    def _rule_fallback(self,current_state:str)->LLMResponse:
        return LLMResponse(content=FALLBACK_RULE_RESPONSE.get(current_state,FALLBACK_RULE_RESPONSE['greeting']),
            success=True,provider='rule_fallback',model='deterministic',attempt_status='NOT_SUBMITTED')


def build_router_from_env() -> LLMRouter:
    """
    Build an LLMRouter from environment variables.
    Used by ConversationManager when no AgentConfiguration is present.
    Primary: Google Gemini (via GEMINI_API_KEY).
    """
    from app.config import settings
    from app.modules.ai_agent.llm_router.provider_factory import configured_router
    configured = configured_router(settings)
    if configured:
        return configured
    # Keep the established explicit rule-based conversation fallback available
    # without pretending it is a successful AI Gateway generation.
    from app.modules.ai_agent.llm_router.adapters.google_adapter import GoogleAdapter
    return LLMRouter(primary=GoogleAdapter(api_key="", model=settings.GEMINI_MODEL))
