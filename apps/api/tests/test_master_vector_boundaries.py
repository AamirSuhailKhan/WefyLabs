import uuid
import pytest
from sqlalchemy import select, text, delete
from app.config import settings
from app.models.knowledge_models import KnowledgeChunk, KnowledgeEmbedding
from app.modules.knowledge.providers.vector_store_provider import PgVectorStoreProvider, ChunkVector, VectorSearchFilters


async def exercise(db, dimensions):
    org, other = str(uuid.uuid4()), str(uuid.uuid4())
    document = str(uuid.uuid4())
    ids = [str(uuid.uuid4()) for _ in range(3)]
    vector = [1.0] + [0.0] * (dimensions - 1)
    for index, chunk_id in enumerate(ids):
        db.add(KnowledgeChunk(id=chunk_id, organization_id=other if index == 2 else org,
            document_id=document, chunk_index=index, chunk_type="paragraph", content="Synthetic vector verification",
            knowledge_type="PROJECT", visibility="PUBLIC" if index else "INTERNAL", language="en"))
    await db.commit()
    provider = PgVectorStoreProvider(db)
    try:
        for index, chunk_id in enumerate(ids):
            await provider.upsert([ChunkVector(chunk_id=chunk_id, organization_id=other if index == 2 else org,
                document_id=document, embedding=vector, metadata={"model_name": "synthetic-boundary-test"})])
        hits = await provider.search(org, vector, 1, VectorSearchFilters(organization_id=org, visibility_levels=["PUBLIC"], knowledge_types=["PROJECT"], language="en"))
        assert [hit.chunk_id for hit in hits] == [ids[1]]
        assert not await provider.search(org, vector, 5, VectorSearchFilters(organization_id=org, visibility_levels=["PUBLIC"], exclude_chunk_ids=[ids[1]]))
        with pytest.raises(ValueError, match="organization/document"):
            await provider.upsert([ChunkVector(chunk_id=ids[2], organization_id=org, document_id=document, embedding=vector)])
        await db.rollback()
        with pytest.raises(ValueError, match="does not match"):
            await provider.search(org, vector, 1, VectorSearchFilters(organization_id=other))
        return org, other, ids
    finally:
        await db.execute(delete(KnowledgeEmbedding).where(KnowledgeEmbedding.organization_id.in_([org, other])))
        await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.organization_id.in_([org, other])))
        await db.commit()


@pytest.mark.asyncio
async def test_json_vector_filtering_and_tenant_writes(db_session):
    await exercise(db_session, 3)


@pytest.mark.asyncio
async def test_native_vector_filtering_and_dimension_integrity():
    from sqlalchemy.engine import make_url
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from sqlalchemy.pool import NullPool
    url = make_url(settings.DATABASE_URL)
    if not url.drivername.startswith("postgresql"):
        pytest.skip("Requires dedicated local PostgreSQL vector acceptance")
    assert url.host == "127.0.0.1" and url.port == 55432 and url.database == "wefylabs_master_test"
    engine = create_async_engine(url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as db:
            assert await db.scalar(text("SELECT atttypmod FROM pg_attribute WHERE attrelid='knowledge_embeddings'::regclass AND attname='embedding'")) == 768
            await exercise(db, 768)
            # A failed dimension check occurs before SQL mutation and leaves the session usable.
            with pytest.raises(ValueError, match="dimension"):
                await PgVectorStoreProvider(db).upsert([ChunkVector(chunk_id="not-written", organization_id=str(uuid.uuid4()), document_id="none", embedding=[1.0, 0.0])])
            assert await db.scalar(text("SELECT 1")) == 1
    finally:
        await engine.dispose()
