"""Build existing provider adapters from validated operator configuration."""
from app.modules.ai_agent.llm_router.adapters.google_adapter import GoogleAdapter
from app.modules.ai_agent.llm_router.adapters.openai_adapter import OpenAIAdapter
from app.modules.ai_agent.llm_router.adapters.anthropic_adapter import AnthropicAdapter


def configured_adapter(settings, provider, model=None):
    provider = (provider or "").lower()
    key_name = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}.get(provider)
    key = (getattr(settings, key_name, None) or "").strip() if key_name else ""
    if not key or "placeholder" in key.lower() or key.startswith("mock-"):
        return None
    if provider == "gemini":
        return GoogleAdapter(api_key=key, model=model or settings.GEMINI_MODEL)
    # Operators choose an available model explicitly; no guessed vendor model.
    if not model:
        return None
    adapter = {"openai": OpenAIAdapter, "anthropic": AnthropicAdapter}[provider]
    return adapter(api_key=key, model=model)


def configured_router(settings, model=None):
    from app.modules.ai_agent.llm_router.router import LLMRouter
    primary = configured_adapter(settings, settings.AI_PROVIDER, model or settings.AI_MODEL)
    if primary is None:
        return None
    fallback = configured_adapter(settings, settings.AI_FALLBACK_PROVIDER, settings.AI_FALLBACK_MODEL)
    return LLMRouter(primary=primary, fallback=fallback,
                     timeout_seconds=settings.AI_TIMEOUT_SECONDS, max_retries=settings.AI_MAX_RETRIES)
