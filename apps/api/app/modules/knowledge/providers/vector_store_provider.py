"""
Vector Store Provider Abstraction
==================================
Abstract interface for all vector database backends.
Default: PostgreSQL + pgvector (no new infrastructure needed).
Future: Pinecone, Qdrant, Weaviate, OpenSearch.

CRITICAL:
  - Vector index is a RETRIEVAL LAYER, not the source of truth.
  - Business logic must never depend on vector-only data for facts.
  - Tenant isolation enforced by organization_id in every query.
"""
from __future__ import annotations

import json
import logging
import math
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


# ─── Data Classes ─────────────────────────────────────────────────────────────

@dataclass
class ChunkVector:
    """A knowledge chunk ready for vector indexing."""
    chunk_id: str
    organization_id: str
    document_id: str
    embedding: List[float]
    metadata: Dict[str, Any] = field(default_factory=dict)
    # metadata includes: knowledge_type, language, country, project_id,
    #                    visibility, ai_allowed, customer_facing_allowed,
    #                    expires_at, is_expired


@dataclass
class VectorHit:
    """A vector search result."""
    chunk_id: str
    document_id: str
    organization_id: str
    score: float                  # Cosine similarity (0-1) or distance
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class VectorSearchFilters:
    """Filters applied to vector search (pre-filter, not post-filter)."""
    organization_id: str
    knowledge_types: Optional[List[str]] = None
    project_id: Optional[str] = None
    property_id: Optional[str] = None
    language: Optional[str] = None
    country: Optional[str] = None
    visibility_levels: Optional[List[str]] = None
    ai_allowed: bool = True
    exclude_expired: bool = True
    exclude_chunk_ids: Optional[List[str]] = None


# ─── Abstract Interface ────────────────────────────────────────────────────────

class VectorStoreProvider(ABC):
    """
    Abstract vector store provider.
    Tenant isolation is enforced by every concrete implementation.
    Organization A can never retrieve Organization B vectors.
    """
    provider_name: str = "abstract"

    @abstractmethod
    async def upsert(self, chunks: List[ChunkVector]) -> int:
        """
        Insert or update chunk vectors.
        Returns the number of chunks successfully upserted.
        """
        ...

    @abstractmethod
    async def search(
        self,
        organization_id: str,
        embedding: List[float],
        top_k: int,
        filters: Optional[VectorSearchFilters] = None,
    ) -> List[VectorHit]:
        """
        Nearest-neighbor search scoped strictly to organization_id.
        Returns at most top_k results, filtered and sorted by score descending.
        """
        ...

    @abstractmethod
    async def delete(
        self,
        organization_id: str,
        chunk_ids: List[str],
    ) -> int:
        """
        Delete vectors for the given chunk IDs.
        Returns the number of vectors deleted.
        CRITICAL: Only deletes within the specified organization_id.
        """
        ...

    @abstractmethod
    async def delete_by_document(
        self,
        organization_id: str,
        document_id: str,
    ) -> int:
        """Delete all chunk vectors for a document."""
        ...


# ─── pgvector Provider ────────────────────────────────────────────────────────

class PgVectorStoreProvider(VectorStoreProvider):
    """
    PostgreSQL pgvector implementation.
    Uses knowledge_embeddings table (embedding_json column for JSON fallback,
    or native vector type when pgvector extension is installed).

    Index: IVFFlat or HNSW created via Alembic migration in production.
    Fallback: JSON array linear scan (for development / SQLite tests).
    """
    provider_name = "pgvector"

    def __init__(self, db: AsyncSession):
        self.db = db

    async def upsert(self, chunks: List[ChunkVector]) -> int:
        """
        Upsert embeddings into knowledge_embeddings.
        Uses ON CONFLICT (chunk_id) DO UPDATE for idempotency.
        """
        import math
        from sqlalchemy import select
        from app.models.knowledge_models import KnowledgeEmbedding, KnowledgeChunk
        native = self.db.get_bind().dialect.name == "postgresql"
        dimensions = None
        if native:
            dimensions = await self.db.scalar(text("SELECT atttypmod FROM pg_attribute WHERE attrelid = 'knowledge_embeddings'::regclass AND attname = 'embedding' AND NOT attisdropped"))
            if dimensions is None:
                raise RuntimeError("Native vector schema is unavailable; apply reviewed migrations")
        for chunk in chunks:
            if not chunk.organization_id or not chunk.embedding or not all(isinstance(v, (float, int)) and math.isfinite(v) for v in chunk.embedding):
                raise ValueError("Tenant context and finite embedding values are required")
            if native and dimensions > 0 and len(chunk.embedding) != dimensions:
                raise ValueError("Embedding dimension does not match the native vector column")
            parent = await self.db.scalar(select(KnowledgeChunk).where(
                KnowledgeChunk.id == chunk.chunk_id, KnowledgeChunk.organization_id == chunk.organization_id,
            ).with_for_update())
            if parent is None or parent.document_id != chunk.document_id:
                raise ValueError("Knowledge chunk is not available in this organization/document")
            existing = await self.db.scalar(select(KnowledgeEmbedding).where(
                KnowledgeEmbedding.chunk_id == chunk.chunk_id,
                KnowledgeEmbedding.organization_id == chunk.organization_id,
                KnowledgeEmbedding.is_active.is_(True),
            ))
            if existing is None:
                existing = KnowledgeEmbedding(chunk_id=chunk.chunk_id, organization_id=chunk.organization_id)
                self.db.add(existing)
            existing.provider = chunk.metadata.get("provider", "pgvector")
            existing.model_name = chunk.metadata.get("model_name", "gemini-embedding-001")
            existing.embedding_dim = len(chunk.embedding)
            existing.text_hash = chunk.metadata.get("text_hash", "")
            existing.token_count = chunk.metadata.get("token_count", 0)
            existing.embedding_json = chunk.embedding
            existing.is_active = True
            await self.db.flush()
            if native:
                await self.db.execute(text("UPDATE knowledge_embeddings SET embedding = CAST(:vec AS vector) WHERE id = :id AND organization_id = :org"),
                    {"vec": json.dumps(chunk.embedding), "id": existing.id, "org": chunk.organization_id})
        await self.db.commit()
        return len(chunks)

    async def search(
        self,
        organization_id: str,
        embedding: List[float],
        top_k: int,
        filters: Optional[VectorSearchFilters] = None,
    ) -> List[VectorHit]:
        """
        Cosine similarity search.

        Strategy:
          1. Try native pgvector <=> operator (fast, uses HNSW index).
          2. Fall back to JSON array linear scan (SQLite / dev, no extension).

        TENANT ISOLATION: organization_id always included in WHERE clause.
        """
        import math
        from sqlalchemy import bindparam
        if not organization_id or not 1 <= top_k <= 1000 or not embedding or not all(isinstance(v, (float, int)) and math.isfinite(v) for v in embedding):
            raise ValueError("Tenant, bounded result count and finite query vector are required")
        start = time.monotonic()
        f = filters or VectorSearchFilters(organization_id=organization_id)
        if f.organization_id != organization_id:
            raise ValueError("Vector filter organization does not match the query")
        clauses = ["kc.organization_id = :org_id"]
        filter_params = {}
        expanding = []
        for field, column in (("knowledge_types", "knowledge_type"), ("visibility_levels", "visibility"), ("exclude_chunk_ids", "id")):
            values = getattr(f, field)
            if values is not None:
                clauses.append(f"kc.{column} {'NOT IN' if field == 'exclude_chunk_ids' else 'IN'} :{field}")
                filter_params[field] = values
                expanding.append(bindparam(field, expanding=True))
        for field in ("project_id", "property_id", "language", "country"):
            value = getattr(f, field)
            if value is not None:
                clauses.append(f"kc.{field} = :{field}")
                filter_params[field] = value
        extra_where = " AND " + " AND ".join(clauses)
        def filtered_query(sql):
            sql = sql.replace("WHERE ke.organization_id = :org_id", "WHERE ke.organization_id = :org_id" + extra_where)
            return text(sql).bindparams(*expanding)

        params = {"org_id": organization_id, "top_k": top_k, **filter_params}
        rows = None
        if self.db.get_bind().dialect.name != "sqlite":
            try:
                async with self.db.begin_nested():
                    result = await self.db.execute(filtered_query("""
                        SELECT ke.chunk_id, ke.organization_id, kc.document_id,
                               kc.knowledge_type, kc.language, kc.visibility,
                               1 - (ke.embedding <=> CAST(:query_vec AS vector)) AS score
                        FROM knowledge_embeddings ke
                        JOIN knowledge_chunks kc ON ke.chunk_id = kc.id
                        WHERE ke.organization_id = :org_id
                          AND ke.is_active = TRUE AND ke.embedding IS NOT NULL
                          AND kc.is_expired = FALSE AND kc.ai_allowed = TRUE
                        ORDER BY ke.embedding <=> CAST(:query_vec AS vector)
                        LIMIT :top_k
                    """), {**params, "query_vec": json.dumps(embedding)})
                    rows = result.fetchall()
            except Exception as exc:
                from app.config import settings
                message = str(exc).lower()
                if settings.ENV in ("production", "prod", "staging") or not any(reason in message for reason in ("does not exist", "no such column", "undefined column")):
                    raise
                logger.info("[VECTOR SEARCH] Native index unavailable; using development JSON scan (%s)", type(exc).__name__)
        native = rows is not None
        if rows is None:
            result = await self.db.execute(filtered_query("""
                SELECT ke.chunk_id, ke.organization_id, ke.embedding_json,
                       kc.document_id, kc.knowledge_type, kc.language, kc.visibility
                FROM knowledge_embeddings ke
                JOIN knowledge_chunks kc ON ke.chunk_id = kc.id
                WHERE ke.organization_id = :org_id
                  AND ke.is_active = TRUE AND kc.is_expired = FALSE AND kc.ai_allowed = TRUE
                LIMIT 1000
            """), params)
            rows = result.fetchall()
        hits = []
        for row in rows:
            if not native and not row.embedding_json:
                continue
            score = float(row.score) if native else self._cosine_similarity(embedding, row.embedding_json)
            hits.append(VectorHit(chunk_id=row.chunk_id, document_id=row.document_id,
                organization_id=row.organization_id, score=score,
                metadata={"knowledge_type": row.knowledge_type, "language": row.language, "visibility": row.visibility}))
        hits.sort(key=lambda hit: hit.score, reverse=True)
        return hits[:top_k]

    async def delete(
        self,
        organization_id: str,
        chunk_ids: List[str],
    ) -> int:
        """Delete embeddings. ALWAYS scoped to organization_id."""
        if not chunk_ids:
            return 0
        result = await self.db.execute(
            text(
                "DELETE FROM knowledge_embeddings "
                "WHERE organization_id = :org_id "
                "AND chunk_id = ANY(:chunk_ids)"
            ),
            {"org_id": organization_id, "chunk_ids": chunk_ids},
        )
        await self.db.commit()
        deleted = result.rowcount or 0
        logger.info(
            f"[VECTOR DELETE] org={organization_id} deleted={deleted} chunks"
        )
        return deleted

    async def delete_by_document(
        self,
        organization_id: str,
        document_id: str,
    ) -> int:
        """Delete all embeddings for a document scoped to organization."""
        result = await self.db.execute(
            text(
                "DELETE FROM knowledge_embeddings ke "
                "USING knowledge_chunks kc "
                "WHERE ke.chunk_id = kc.id "
                "AND ke.organization_id = :org_id "
                "AND kc.document_id = :doc_id"
            ),
            {"org_id": organization_id, "doc_id": document_id},
        )
        await self.db.commit()
        deleted = result.rowcount or 0
        logger.info(
            f"[VECTOR DELETE DOC] org={organization_id} doc={document_id} "
            f"deleted={deleted} embeddings"
        )
        return deleted

    @staticmethod
    def _cosine_similarity(a: List[float], b: List[float]) -> float:
        """Compute cosine similarity between two vectors."""
        if len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(y * y for y in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)


# ─── Mock Vector Store (Tests) ────────────────────────────────────────────────

class MockVectorStoreProvider(VectorStoreProvider):
    """
    In-memory mock vector store for unit tests.
    Strict tenant isolation enforced.
    """
    provider_name = "mock"

    def __init__(self):
        # {org_id: {chunk_id: ChunkVector}}
        self._store: Dict[str, Dict[str, ChunkVector]] = {}

    async def upsert(self, chunks: List[ChunkVector]) -> int:
        for chunk in chunks:
            if chunk.organization_id not in self._store:
                self._store[chunk.organization_id] = {}
            self._store[chunk.organization_id][chunk.chunk_id] = chunk
        return len(chunks)

    async def search(
        self,
        organization_id: str,
        embedding: List[float],
        top_k: int,
        filters: Optional[VectorSearchFilters] = None,
    ) -> List[VectorHit]:
        org_chunks = self._store.get(organization_id, {})
        results = []
        for chunk in org_chunks.values():
            if not chunk.embedding:
                continue
            score = PgVectorStoreProvider._cosine_similarity(
                embedding, chunk.embedding
            )
            results.append(VectorHit(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                organization_id=chunk.organization_id,
                score=score,
                metadata=chunk.metadata,
            ))
        results.sort(key=lambda h: h.score, reverse=True)
        return results[:top_k]

    async def delete(
        self, organization_id: str, chunk_ids: List[str]
    ) -> int:
        org_chunks = self._store.get(organization_id, {})
        count = 0
        for cid in chunk_ids:
            if cid in org_chunks:
                del org_chunks[cid]
                count += 1
        return count

    async def delete_by_document(
        self, organization_id: str, document_id: str
    ) -> int:
        org_chunks = self._store.get(organization_id, {})
        to_delete = [
            cid for cid, cv in org_chunks.items()
            if cv.document_id == document_id
        ]
        for cid in to_delete:
            del org_chunks[cid]
        return len(to_delete)
