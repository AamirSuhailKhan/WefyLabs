"""
Embedding Provider Abstraction
==============================
Abstract interface for all embedding providers.
Primary: Google Gemini (text-embedding-004, 768 dims).
Also supports: Local, Mock.

Design principles:
  - Provider can be replaced without changing business logic.
  - Embeddings are deduplicated by content hash.
  - Cost is tracked per call.
  - Dimensions are validated per model.
"""
from __future__ import annotations

import hashlib
import logging
import math
import time
from abc import ABC, abstractmethod
from typing import Dict, List, Optional
import httpx

logger = logging.getLogger(__name__)


# ─── Data Classes ─────────────────────────────────────────────────────────────

class EmbeddingResult:
    """Result of a single embedding request."""
    def __init__(
        self,
        text: str,
        embedding: List[float],
        provider: str,
        model: str,
        token_count: int,
        text_hash: str,
    ):
        self.text = text
        self.embedding = embedding
        self.provider = provider
        self.model = model
        self.token_count = token_count
        self.text_hash = text_hash
        self.dimensions = len(embedding)


class BatchEmbeddingResult:
    """Result of a batch embedding request."""
    def __init__(
        self,
        results: List[EmbeddingResult],
        provider: str,
        model: str,
        total_tokens: int,
        latency_ms: int,
    ):
        self.results = results
        self.provider = provider
        self.model = model
        self.total_tokens = total_tokens
        self.latency_ms = latency_ms


# ─── Abstract Interface ────────────────────────────────────────────────────────

class EmbeddingProvider(ABC):
    """
    Abstract embedding provider interface.
    All implementations must be injectable and replaceable.
    """
    provider_name: str = "abstract"

    @abstractmethod
    async def embed_texts(
        self,
        texts: List[str],
        model: Optional[str] = None,
    ) -> BatchEmbeddingResult:
        """
        Generate embeddings for a list of texts.
        Implementations must handle rate limits, retries, and batching.
        """
        ...

    @abstractmethod
    def get_dimensions(self, model: Optional[str] = None) -> int:
        """Return the embedding dimensions for the given model."""
        ...

    @abstractmethod
    def get_default_model(self) -> str:
        """Return the default model name."""
        ...

    async def embed_query(self, query: str) -> BatchEmbeddingResult:
        return await self.embed_texts([query])

    @staticmethod
    def compute_text_hash(text: str) -> str:
        """Stable SHA-256 hash of text content for deduplication."""
        return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


# ─── Google Gemini Embedding Provider ─────────────────────────────────────────

def require_embedding_budget():
    """Legacy embedding API lacks actor/operation context; activation is unavailable."""
    raise RuntimeError('Scoped durable embedding budgets are unavailable; no external embedding was attempted.')


class GeminiEmbeddingProvider(EmbeddingProvider):
    """
    Google Gemini text-embedding-004 provider.
    Supports both direct async REST API calls (httpx) and google-generativeai SDK.
    Default dimensions: 768.
    """
    provider_name = "gemini"

    _MODEL_DIMS: Dict[str, int] = {
        "gemini-embedding-001": 768,
        "gemini-embedding-2": 768,
        "embedding-001": 768,
    }
    _DEFAULT_MODEL = "gemini-embedding-001"

    def __init__(self, api_key: str, default_model: Optional[str] = None, model: Optional[str] = None):
        self._api_key = api_key
        self._default_model = model or default_model or self._DEFAULT_MODEL

    async def embed_query(self, query: str) -> BatchEmbeddingResult:
        return await self.embed_texts([query], task_type="RETRIEVAL_QUERY")

    async def embed_texts(self, texts: List[str], model: Optional[str] = None,
                         task_type: str = "RETRIEVAL_DOCUMENT") -> BatchEmbeddingResult:
        model = model or self._default_model
        if model not in self._MODEL_DIMS:
            raise ValueError("Unsupported embedding model configuration")
        if task_type not in ("RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"):
            raise ValueError("Unsupported embedding task")
        require_embedding_budget()
        start = time.monotonic()
        results = []
        # One bounded async REST boundary; no blocking SDK retry or secret-bearing URL.
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=3.0)) as client:
            for offset in range(0, len(texts), 50):
                batch = texts[offset:offset + 50]
                requests = []
                for content in batch:
                    if model == "gemini-embedding-2":
                        content = ("task: search result | query: " + content if task_type == "RETRIEVAL_QUERY"
                                   else "title: none | text: " + content)
                    request = {"model": f"models/{model}", "content": {"parts": [{"text": content}]}, "outputDimensionality": 768}
                    if model != "gemini-embedding-2": request["taskType"] = task_type
                    requests.append(request)
                try:
                    response = await client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents",
                        headers={"x-goog-api-key": self._api_key}, json={"requests": requests})
                    response.raise_for_status()
                    embeddings = response.json().get("embeddings", [])
                    if len(embeddings) != len(batch): raise ValueError("Incomplete embedding batch")
                    for content, item in zip(batch, embeddings):
                        values = item.get("values", [])
                        if (len(values) != 768 or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values)
                                or not any(v != 0 for v in values)):
                            raise ValueError("Invalid embedding vector")
                        results.append(EmbeddingResult(content, values, self.provider_name, model,
                                                       len(content.split()), self.compute_text_hash(content)))
                except (httpx.HTTPError, ValueError, TypeError, AttributeError):
                    raise RuntimeError("Embedding provider failed or returned invalid vectors") from None
        return BatchEmbeddingResult(results, self.provider_name, model,
                                    sum(r.token_count for r in results), int((time.monotonic() - start) * 1000))

    def get_dimensions(self, model: Optional[str] = None) -> int:
        return self._MODEL_DIMS.get(model or self._default_model, 768)

    def get_default_model(self) -> str:
        return self._default_model


# ─── Mock Embedding Provider (Tests) ──────────────────────────────────────────

class MockEmbeddingProvider(EmbeddingProvider):
    """
    Deterministic mock provider for unit tests.
    Returns fixed-dimension zero vectors with hash-seeded first element.
    Never makes real API calls.
    """
    provider_name = "mock"
    _DIMS = 768
    _DEFAULT_MODEL = "mock-embedding-v1"

    def get_dimensions(self, model: Optional[str] = None) -> int:
        return self._DIMS

    def get_default_model(self) -> str:
        return self._DEFAULT_MODEL

    async def embed_texts(
        self,
        texts: List[str],
        model: Optional[str] = None,
    ) -> BatchEmbeddingResult:
        results = []
        for text in texts:
            h = self.compute_text_hash(text)
            first = int(h[:8], 16) / (16**8)
            embedding = [first] + [0.0] * (self._DIMS - 1)
            results.append(EmbeddingResult(
                text=text,
                embedding=embedding,
                provider=self.provider_name,
                model=self._DEFAULT_MODEL,
                token_count=len(text.split()),
                text_hash=h,
            ))
        return BatchEmbeddingResult(
            results=results,
            provider=self.provider_name,
            model=self._DEFAULT_MODEL,
            total_tokens=sum(len(t.split()) for t in texts),
            latency_ms=1,
        )


# ─── Provider Factory ─────────────────────────────────────────────────────────

def get_embedding_provider(provider_name: str = "gemini", api_key: Optional[str] = None,
                           model: Optional[str] = None) -> EmbeddingProvider:
    from app.config import settings
    is_test = settings.ENV in ("test", "testing")
    if provider_name == "mock":
        if not is_test: raise RuntimeError("Mock embeddings are prohibited outside tests")
        return MockEmbeddingProvider()
    if provider_name not in ("auto", None, "gemini"):
        raise ValueError("Unsupported embedding provider")
    key = api_key or settings.GEMINI_API_KEY
    if not key or key.startswith("AIzaSy_placeholder"):
        if is_test: return MockEmbeddingProvider()
        raise RuntimeError("Embedding provider is not configured")
    return GeminiEmbeddingProvider(key, default_model=model or settings.KNOWLEDGE_EMBEDDING_MODEL)
