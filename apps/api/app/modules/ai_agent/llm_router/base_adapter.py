"""
Base LLM Adapter — abstract interface all provider adapters must implement.

Ensures the LLM Router can swap providers without touching any business logic.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional


@dataclass
class LLMResponse:
    """Normalized response from any LLM provider."""
    content: str                          # Text response from model
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)  # List of {name, arguments}
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    cost_usd: Optional[float] = None
    latency_ms: Optional[int] = None
    provider: str = ""
    model: str = ""
    finish_reason: str = "stop"
    success: bool = True
    error: Optional[str] = None
    cost_status: str = "UNKNOWN"
    usage_status: str = "UNKNOWN"
    attempt_status: str = "UNKNOWN"
    retryable: bool = False

    def __post_init__(self):
        known=0
        for name in ('prompt_tokens','completion_tokens','total_tokens'):
            value=getattr(self,name)
            if type(value) is int and 0<=value<=2**31-1:
                known+=1
            else:
                setattr(self,name,None)
        self.usage_status='PROVIDER_REPORTED' if known==3 else 'PARTIAL_PROVIDER_REPORTED' if known else 'UNKNOWN'
        if known==3 and self.prompt_tokens+self.completion_tokens!=self.total_tokens:
            self.usage_status='INCONSISTENT_PROVIDER_REPORTED'
        # Older callers may supply an estimate. Presence is not reconciliation.
        try:valid=self.cost_usd is not None and not isinstance(self.cost_usd,bool) and 0<=float(self.cost_usd)<=1e12 and math.isfinite(float(self.cost_usd))
        except (ValueError,TypeError,OverflowError):valid=False
        if not valid:
            self.cost_usd=None;self.cost_status='UNKNOWN'
        elif self.cost_status not in {'ESTIMATED','DECLARED_UNVERIFIED'}:
            self.cost_status='DECLARED_UNVERIFIED'
        if valid:self.cost_usd=float(self.cost_usd)


class BaseLLMAdapter(ABC):
    """
    Abstract base class for all LLM provider adapters.
    Every concrete adapter must implement complete().
    The LLMRouter calls only this interface — never provider SDKs directly.
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the provider identifier string."""
        ...

    @property
    @abstractmethod
    def supports_tool_calling(self) -> bool:
        """Return True if this provider/model supports function/tool calling."""
        ...

    @abstractmethod
    async def complete(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict[str, Any]]] = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> LLMResponse:
        """
        Send messages to the LLM and return a normalized LLMResponse.
        Never raises; returns LLMResponse(success=False, error=...) on failure.
        """
        ...

    @abstractmethod
    async def is_available(self) -> bool:
        """
        Check if this provider is currently reachable (used by circuit breaker).
        Returns True/False; never raises.
        """
        ...
