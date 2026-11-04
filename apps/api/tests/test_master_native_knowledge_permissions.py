"""Actual PostgreSQL full-text/vector hydration policies, with rolled back data."""
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
import uuid
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.config import settings
from app.models.knowledge_models import KnowledgeDocument, KnowledgeChunk
from app.modules.knowledge.retrieval.hybrid_search_service import HybridSearchService
from app.modules.knowledge.providers.provider_registry import ProviderRegistry


@pytest.mark.asyncio
async def test_native_retrieval_hydration_respects_current_parent_policy(monkeypatch):
    from sqlalchemy.engine import make_url
    url = make_url(settings.DATABASE_URL)
    if url.host not in ("localhost", "127.0.0.1") or url.port != 55432 or url.database != "wefylabs_master_test":
        pytest.skip("Requires explicitly isolated local PostgreSQL fixture")
    engine = create_async_engine(settings.DATABASE_URL)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    org, other = str(uuid.uuid4()), str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    async with Session() as db:
        try:
            docs = []
            chunks = []
            for name, changes in [
                ("allowed", {}), ("archived", {"status": "ARCHIVED"}),
                ("revoked", {"ai_allowed": False}),
                ("foreign", {"organization_id": other}),
                ("expired", {"expires_at": now - timedelta(days=1)}),
                ("future", {"effective_at": now + timedelta(days=1)}),
            ]:
                values = dict(organization_id=org, title=name, knowledge_type="POLICY", status="PUBLISHED", visibility="PUBLIC", ai_allowed=True, customer_facing_allowed=True)
                doc = KnowledgeDocument(**{**values, **changes}); db.add(doc); await db.flush()
                chunk = KnowledgeChunk(document_id=doc.id, organization_id=org, chunk_index=0, chunk_type="paragraph", content="Syntheticpolicy searchable verification text", knowledge_type="POLICY", visibility="PUBLIC", ai_allowed=True)
                db.add(chunk); docs.append(doc); chunks.append(chunk)
            await db.flush()
            class VectorBoundary:
                async def search(self, **kwargs):
                    return [SimpleNamespace(chunk_id=c.id, document_id="untrusted-document-id", score=0.9, metadata={}) for c in chunks]
            monkeypatch.setattr(ProviderRegistry, "get_vector_store_provider", lambda **kwargs: VectorBoundary())
            service = HybridSearchService(db)
            keyword = await service._keyword_search("Syntheticpolicy", org, 30)
            vector = await service._vector_search(org, [0.0] * 768, 30)
            for hits in (keyword, vector):
                assert [h["chunk_id"] for h in hits] == [chunks[0].id]
                assert hits[0]["document_id"] == docs[0].id
                assert hits[0]["organization_id"] == org
                allowed = await service.permission_service.filter_results(hits, org, channel="whatsapp", role="CUSTOMER")
                assert allowed == hits
            docs[0].customer_facing_allowed = False
            docs[0].visibility = "ADMIN_ONLY"
            await db.flush()
            for hits in (await service._keyword_search("Syntheticpolicy", org, 30), await service._vector_search(org, [0.0] * 768, 30)):
                assert len(hits) == 1
                assert await service.permission_service.filter_results(hits, org, role="AGENT") == []
                assert await service.permission_service.filter_results(hits, org, channel="whatsapp", role="OWNER") == []
                assert len(await service.permission_service.filter_results(hits, org, role="OWNER")) == 1
        finally:
            await db.rollback()
    await engine.dispose()


@pytest.mark.asyncio
async def test_native_embedding_worker_writes_vectors_for_all_chunks_before_indexing(monkeypatch):
    from contextlib import asynccontextmanager
    from sqlalchemy import text
    from sqlalchemy.engine import make_url
    import app.database as database
    from app.modules.knowledge.providers.embedding_provider import MockEmbeddingProvider
    from app.modules.knowledge.workers import knowledge_tasks
    url = make_url(settings.DATABASE_URL)
    if url.host not in ("localhost", "127.0.0.1") or url.port != 55432 or url.database != "wefylabs_master_test":
        pytest.skip("Requires explicitly isolated local PostgreSQL fixture")
    engine = create_async_engine(settings.DATABASE_URL)
    org = str(uuid.uuid4())
    async with engine.connect() as connection:
        transaction = await connection.begin()
        Session = async_sessionmaker(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint")
        async with Session() as db:
            @asynccontextmanager
            async def session(): yield db
            monkeypatch.setattr(database, "AsyncSessionLocal", session)
            async def provider(*args): return MockEmbeddingProvider()
            monkeypatch.setattr(ProviderRegistry, "get_embedding_provider", provider)
            monkeypatch.setattr(knowledge_tasks.index_document, "apply_async", lambda **kwargs: None)
            doc = KnowledgeDocument(organization_id=org, title="Synthetic native embedding pipeline", knowledge_type="POLICY", status="PARSED")
            db.add(doc); await db.flush()
            chunks = [KnowledgeChunk(document_id=doc.id, organization_id=org, chunk_index=i, chunk_type="paragraph", content="Repeated synthetic native embedding content", knowledge_type="POLICY") for i in range(2)]
            db.add_all(chunks); await db.commit()
            await knowledge_tasks._async_generate_embeddings(None, doc.id, org)
            await knowledge_tasks._async_generate_embeddings(None, doc.id, org)
            rows = (await db.execute(text("SELECT chunk_id, vector_dims(embedding) AS dims FROM knowledge_embeddings WHERE organization_id=:org"), {"org": org})).all()
            assert {row.chunk_id for row in rows} == {chunk.id for chunk in chunks}
            assert len(rows) == 2 and all(row.dims == 768 for row in rows)
            await knowledge_tasks._async_index_document(None, doc.id, org)
            await db.refresh(doc)
            assert doc.status == "INDEXED"
        await transaction.rollback()
    await engine.dispose()
