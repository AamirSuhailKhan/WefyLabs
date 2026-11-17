"""
Google Gemini Adapter — google-genai SDK with native function calling support.

Uses the modern google-genai SDK (v2+) which supports:
- Native tool/function calling with structured inputs/outputs
- System instructions as a first-class parameter
- Async API for non-blocking FastAPI integration

Migrated from deprecated google-generativeai 0.8.x to google-genai 2.x.
"""
from __future__ import annotations

import time
import logging
import os
from typing import Any, Dict, List, Optional

from app.modules.ai_agent.llm_router.base_adapter import BaseLLMAdapter, LLMResponse
from app.infrastructure.ai_gateway.model_budget import consume_model_handoff,ModelHandoffDenied

logger = logging.getLogger("wefylabs.llm.google")


def _convert_tools_to_genai(tools: List[Dict[str, Any]]) -> List[Any]:
    """
    Convert OpenAI-style tool definitions to google-genai FunctionDeclaration objects.

    Input format (OpenAI/standard):
      [{"type": "function", "function": {"name": ..., "description": ..., "parameters": ...}}]

    Output: list of google.genai.types.Tool wrapping FunctionDeclarations.
    """
    if not tools:
        return []
    try:
        from google.genai import types as gtypes  # type: ignore

        declarations = []
        for t in tools:
            fn = t.get("function", t)  # handle both {function: ...} and flat dict
            declarations.append(
                gtypes.FunctionDeclaration(
                    name=fn["name"],
                    description=fn.get("description", ""),
                    parameters=fn.get("parameters", {}),
                )
            )
        return [gtypes.Tool(function_declarations=declarations)]
    except Exception as exc:
        logger.warning(f"[GoogleAdapter] Tool conversion failed: {exc}")
        return []


def _extract_tool_calls(response: Any) -> List[Dict[str, Any]]:
    """
    Extract function call(s) from a google-genai response object.

    The new SDK returns function calls in candidate.content.parts[].function_call.
    Each function_call has .name and .args (a dict-like object).
    """
    tool_calls: List[Dict[str, Any]] = []
    try:
        candidates = getattr(response, "candidates", []) or []
        for candidate in candidates:
            content = getattr(candidate, "content", None)
            if content is None:
                continue
            parts = getattr(content, "parts", []) or []
            for part in parts:
                fc = getattr(part, "function_call", None)
                if fc is not None:
                    name = getattr(fc, "name", None) or ""
                    args = getattr(fc, "args", {}) or {}
                    # args is a MapComposite — convert to plain dict
                    if hasattr(args, "items"):
                        args = dict(args)
                    if name:
                        tool_calls.append({"name": name, "arguments": args})
    except Exception as exc:
        logger.warning(f"[GoogleAdapter] Tool call extraction error: {exc}")
    return tool_calls


def _extract_text(response: Any) -> str:
    """
    Extract text from a google-genai response.
    Falls back gracefully if the response is a function call (no text part).
    """
    try:
        # Primary: response.text property
        text = getattr(response, "text", None)
        if text:
            return text.strip()
        # Fallback: iterate parts
        candidates = getattr(response, "candidates", []) or []
        for candidate in candidates:
            content = getattr(candidate, "content", None)
            if content is None:
                continue
            parts = getattr(content, "parts", []) or []
            for part in parts:
                text = getattr(part, "text", None)
                if text:
                    return text.strip()
    except Exception:
        pass
    return ""


class GoogleAdapter(BaseLLMAdapter):
    """
    Google Gemini adapter using google-genai SDK v2+.

    Supports:
    - System instructions (passed as system_instruction param, not in history)
    - Native function/tool calling with proper argument parsing
    - Async non-blocking API via generate_content_async
    - Cost tracking via usage_metadata
    - Circuit breaker friendly: never raises, always returns LLMResponse
    """

    def __init__(self, api_key: str, model: Optional[str] = None):
        self._api_key = api_key
        # Check environment variable overrides before default
        target_model = (
            model
            or os.getenv("GEMINI_MODEL_ID")
            or os.getenv("GEMINI_MODEL")
            or os.getenv("DEFAULT_LLM_MODEL")
            or "gemini-3.6-flash"
        )
        # Preserve the exact configured model. Availability is not inferred.
        self._model = target_model

    @property
    def provider_name(self) -> str:
        return "google"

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
        """
        Send messages to Gemini and return a normalized LLMResponse.

        System messages are extracted and passed as system_instruction.
        Tool calls are parsed from response function_call parts.
        Text and tool calls can both be present in one response.
        """
        if not self._api_key:
            return LLMResponse(
                content="",
                success=False,
                error="GEMINI_API_KEY not configured",
                attempt_status="NOT_SUBMITTED",
                provider=self.provider_name,
                model=self._model,
            )

        try:
            from google import genai  # type: ignore
            from google.genai import types as gtypes  # type: ignore
        except ImportError:
            return LLMResponse(
                content="",
                success=False,
                error="google-genai package not installed",
                attempt_status="NOT_SUBMITTED",
                provider=self.provider_name,
                model=self._model,
            )

        # ── Separate system messages from conversation history ────────────────
        try:
            consume_model_handoff(self.provider_name,self._model,messages,tools,max_tokens,temperature)
        except ModelHandoffDenied as error:
            return LLMResponse(content='',success=False,provider=self.provider_name,model=self._model,
                attempt_status='NOT_SUBMITTED',error=str(error))

        system_parts: List[str] = []
        history: List[gtypes.Content] = []

        for m in messages:
            role = m.get("role", "user")
            content = m.get("content", "")
            if role == "system":
                system_parts.append(content)
            elif role in ("user", "human"):
                history.append(gtypes.Content(role="user", parts=[gtypes.Part(text=content)]))
            elif role in ("assistant", "model"):
                history.append(gtypes.Content(role="model", parts=[gtypes.Part(text=content)]))

        system_instruction = "\n\n".join(system_parts) if system_parts else None

        # ── Extract the last user message as the actual prompt ────────────────
        # It must be sent via chat.send_message, not in history
        if history and history[-1].role == "user":
            last_user_content = history[-1]
            history = history[:-1]
        else:
            # No user message found — shouldn't happen, but handle gracefully
            last_user_content = gtypes.Content(role="user", parts=[gtypes.Part(text="")])

        # ── Build generation config ───────────────────────────────────────────
        gen_config = gtypes.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=max_tokens,
            system_instruction=system_instruction,
            automatic_function_calling=gtypes.AutomaticFunctionCallingConfig(disable=True),
        )

        # ── Wire tools if provided ────────────────────────────────────────────
        genai_tools = _convert_tools_to_genai(tools) if tools else None
        if genai_tools:
            gen_config.tools = genai_tools

        # ── Create client and send message ────────────────────────────────────
        import httpx
        t0 = time.monotonic()
        client=None
        transport=httpx.AsyncHTTPTransport(retries=0)
        try:
            client = genai.Client(api_key=self._api_key,http_options=gtypes.HttpOptions(timeout=25000,
                retry_options=gtypes.HttpRetryOptions(attempts=1),async_client_args={'transport':transport}))
            chat = client.aio.chats.create(
                model=self._model,
                history=history,
                config=gen_config,
            )
            response = await chat.send_message(last_user_content.parts)
        except Exception as exc:
            logger.warning("Google request failed (%s)",type(exc).__name__)
            return LLMResponse(
                content="",
                success=False,
                error=f"Google request failed ({type(exc).__name__})",
                provider=self.provider_name,
                model=self._model,
            )
        finally:
            if client is not None:
                try:await client.aio.aclose()
                except Exception:logger.warning('Google async client cleanup was unavailable')
                try:client.close()
                except Exception:logger.warning('Google sync client cleanup was unavailable')
            await transport.aclose()
        latency_ms = int((time.monotonic() - t0) * 1000)

        # ── Extract text and tool calls from response ─────────────────────────
        content_text = _extract_text(response)
        extracted_tool_calls = _extract_tool_calls(response)

        # ── Token usage + cost tracking ───────────────────────────────────────
        usage = getattr(response, "usage_metadata", None)
        in_tok = getattr(usage, "prompt_token_count", None)
        out_tok = getattr(usage, "candidates_token_count", None)

        # ── Determine finish reason ───────────────────────────────────────────
        candidates = getattr(response, "candidates", []) or []
        provider_finish_reason = getattr(candidates[0], "finish_reason", None) if candidates else None
        normalized_finish_reason = str(provider_finish_reason).lower() if provider_finish_reason else ""
        token_limited = normalized_finish_reason in {"max_tokens", "max_output_tokens", "length"}
        finish_reason = "tool_use" if extracted_tool_calls else ("length" if token_limited else "stop")

        # A response without text or a function call is not a usable successful
        # completion.  Keeping this explicit prevents empty provider replies from
        # being mistaken for deterministic local fallbacks by callers.
        if not content_text and not extracted_tool_calls:
            return LLMResponse(
                content="",
                prompt_tokens=in_tok,
                completion_tokens=out_tok,
                total_tokens=getattr(usage,"total_token_count",None),
                cost_usd=None,
                latency_ms=latency_ms,
                provider=self.provider_name,
                model=self._model,
                finish_reason=finish_reason,
                success=False,
                attempt_status="RESPONSE_RECEIVED",
                error="Gemini returned no text or tool call" + (" (output token limit reached)" if token_limited else ""),
            )

        logger.debug(
            f"[GoogleAdapter] model={self._model} in={in_tok} out={out_tok} "
            f"latency={latency_ms}ms tool_calls={len(extracted_tool_calls)}"
        )

        return LLMResponse(
            content=content_text,
            tool_calls=extracted_tool_calls,
            prompt_tokens=in_tok,
            completion_tokens=out_tok,
            total_tokens=getattr(usage,"total_token_count",None),
            cost_usd=None,
            latency_ms=latency_ms,
            provider=self.provider_name,
            model=self._model,
            finish_reason=finish_reason,
            success=True,
            attempt_status="RESPONSE_RECEIVED",
        )

    async def is_available(self) -> bool:
        """No unbudgeted remote probe; provider health remains unobserved."""
        return False
