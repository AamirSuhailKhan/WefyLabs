"""Embedding network boundaries are mocked; persistence uses real SQLAlchemy."""
import json
import uuid
from contextlib import asynccontextmanager
import httpx
import pytest
from sqlalchemy import select
from app.config import settings
from app.modules.knowledge.providers.embedding_provider import GeminiEmbeddingProvider, MockEmbeddingProvider, get_embedding_provider


def test_production_embedding_factory_never_uses_mock_or_unknown_provider(monkeypatch):
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    for name in ("gemini", "mock"):
        with pytest.raises(RuntimeError): get_embedding_provider(name)
    with pytest.raises(ValueError): get_embedding_provider("typo")


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["incomplete", "short", "nan", "zero", "forbidden", "timeout"])
async def test_embedding_rejects_invalid_batches_without_secret_errors(monkeypatch, failure):
    # Isolate the legacy HTTP/vector contract using a non-network transport.
    # Actual production embedding access remains denied by the scope guard.
    monkeypatch.setattr('app.modules.knowledge.providers.embedding_provider.require_embedding_budget',lambda:None)
    real_client = httpx.AsyncClient
    def boundary(request):
        assert "synthetic-private-key" not in str(request.url)
        assert request.headers["x-goog-api-key"] == "synthetic-private-key"
        if failure == "timeout": raise httpx.ReadTimeout("synthetic-private-key")
        if failure == "forbidden": return httpx.Response(403, text="synthetic-private-key")
        if failure == "incomplete": return httpx.Response(200, json={"embeddings": []})
        vector = [0.2] * 768
        if failure == "short": vector.pop()
        if failure == "nan": return httpx.Response(200, content=b'{"embeddings":[{"values":[NaN]}]}')
        if failure == "zero": vector = [0.0] * 768
        return httpx.Response(200, json={"embeddings": [{"values": vector}]})
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(boundary), **kwargs))
    with pytest.raises(RuntimeError) as error:
        await GeminiEmbeddingProvider("synthetic-private-key").embed_texts(["Synthetic document"])
    assert "synthetic-private-key" not in str(error.value)


@pytest.mark.asyncio
async def test_embedding_query_and_document_use_correct_tasks(monkeypatch):
    # Isolate the legacy HTTP/vector contract using a non-network transport.
    # Actual production embedding access remains denied by the scope guard.
    monkeypatch.setattr('app.modules.knowledge.providers.embedding_provider.require_embedding_budget',lambda:None)
    real_client = httpx.AsyncClient
    observed = []
    def boundary(request):
        body = json.loads(request.content)
        observed.append(body["requests"][0])
        return httpx.Response(200, json={"embeddings": [{"values": [0.1] * 768}]})
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(boundary), **kwargs))
    provider = GeminiEmbeddingProvider("synthetic-private-key")
    assert len((await provider.embed_texts(["Synthetic document"])).results) == 1
    assert len((await provider.embed_query("Synthetic query")).results) == 1
    assert [item["taskType"] for item in observed] == ["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]
    assert all(item["outputDimensionality"] == 768 for item in observed)


@pytest.mark.asyncio
async def test_embedding_worker_persists_duplicate_chunk_links_and_retry_is_idempotent(db_session, monkeypatch):
    import app.database as database
    from app.models.knowledge_models import KnowledgeDocument, KnowledgeChunk, KnowledgeEmbedding
    from app.modules.knowledge.providers.provider_registry import ProviderRegistry
    from app.modules.knowledge.workers.knowledge_tasks import _async_generate_embeddings, index_document
    org = str(uuid.uuid4())
    doc = KnowledgeDocument(organization_id=org, title="Synthetic embed document", knowledge_type="POLICY")
    db_session.add(doc); await db_session.flush()
    chunks = [KnowledgeChunk(document_id=doc.id, organization_id=org, chunk_index=n, chunk_type="paragraph", content="Identical synthetic text", knowledge_type="POLICY") for n in range(2)]
    db_session.add_all(chunks); await db_session.commit()
    @asynccontextmanager
    async def session(): yield db_session
    monkeypatch.setattr(database, "AsyncSessionLocal", session)
    provider = MockEmbeddingProvider()
    calls = []
    original = provider.embed_texts
    async def observed(texts):
        calls.append(texts)
        return await original(texts)
    provider.embed_texts = observed
    async def resolve(*args): return provider
    monkeypatch.setattr(ProviderRegistry, "get_embedding_provider", resolve)
    monkeypatch.setattr(index_document, "apply_async", lambda **kwargs: None)
    await _async_generate_embeddings(None, doc.id, org)
    await _async_generate_embeddings(None, doc.id, org)
    rows = (await db_session.execute(select(KnowledgeEmbedding).where(KnowledgeEmbedding.organization_id == org))).scalars().all()
    assert {r.chunk_id for r in rows} == {chunk.id for chunk in chunks}
    assert len(rows) == 2 and len(calls) == 1 and len(calls[0]) == 1
    assert all(len(row.embedding_json) == 768 for row in rows)


@pytest.mark.asyncio
async def test_index_worker_refuses_unpersisted_vectors(db_session, monkeypatch):
    import app.database as database
    from app.models.knowledge_models import KnowledgeDocument, KnowledgeChunk
    from app.modules.knowledge.workers.knowledge_tasks import _async_index_document
    org = str(uuid.uuid4())
    doc = KnowledgeDocument(organization_id=org, title="Synthetic incomplete vectors", knowledge_type="POLICY", status="PARSED")
    db_session.add(doc); await db_session.flush()
    db_session.add(KnowledgeChunk(document_id=doc.id, organization_id=org, chunk_index=0, chunk_type="paragraph", content="Synthetic text", knowledge_type="POLICY"))
    await db_session.commit()
    @asynccontextmanager
    async def session(): yield db_session
    monkeypatch.setattr(database, "AsyncSessionLocal", session)
    with pytest.raises(ValueError, match="all vectors persist"):
        await _async_index_document(None, doc.id, org)
    await db_session.refresh(doc)
    assert doc.status == "PARSED"
