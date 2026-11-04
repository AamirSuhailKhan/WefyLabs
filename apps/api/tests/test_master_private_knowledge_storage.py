"""Behavioral checks for private bytes, parent policies, and tenant roles."""
import time
import uuid
from urllib.parse import parse_qs, urlencode, urlsplit
from types import SimpleNamespace
import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from app.infrastructure.storage.object_storage import ObjectStorageService
from app.presentation.api.v1.storage import router as storage_router, get_object_storage_service
from app.modules.knowledge.retrieval.permission_service import KnowledgePermissionService


@pytest.mark.asyncio
async def test_private_download_http_returns_real_bytes_and_rejects_modified_capabilities(tmp_path):
    storage = ObjectStorageService(backend="local", base_dir=tmp_path / "objects")
    org, other = uuid.uuid4(), uuid.uuid4()
    content = b"Synthetic confidential attachment bytes."
    meta = await storage.upload(organization_id=org, resource_type="media", resource_id="message",
                                filename="private report.txt", content=content, content_type="text/plain")
    app = FastAPI(); app.include_router(storage_router, prefix="/api/v1")
    app.dependency_overrides[get_object_storage_service] = lambda: storage
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(meta.signed_url)
        assert response.status_code == 200 and response.content == content
        assert response.headers["cache-control"] == "private, no-store"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert "attachment" in response.headers["content-disposition"]
        params = {k: v[0] for k, v in parse_qs(urlsplit(meta.signed_url).query).items()}
        for changes in ({"org": str(other)}, {"key": meta.object_key + "changed"},
                        {"expires": str(int(time.time()) - 2)}, {"sig": "0" * 64}):
            denied = await client.get("/api/v1/storage/download?" + urlencode({**params, **changes}))
            assert denied.status_code == 403
            assert content not in denied.content
        assert (await client.get("/api/v1/storage/download", params={"key": meta.object_key, "org": str(org), "expires": 1})).status_code == 422
        await storage.delete(organization_id=org, object_key=meta.object_key)
        assert (await client.get(meta.signed_url)).status_code == 404


@pytest.mark.asyncio
async def test_storage_traversal_cannot_reach_other_tenant_or_sibling(tmp_path):
    from app.infrastructure.storage.object_storage import LocalStorageBackend
    backend = LocalStorageBackend(tmp_path / "storage")
    outside = tmp_path / "storage-secret"; outside.mkdir()
    protected = outside / "secret.txt"; protected.write_bytes(b"Protected sentinel")
    with pytest.raises(PermissionError): await backend.read("../storage-secret/secret.txt")
    storage = ObjectStorageService(backend=backend)
    org, other = uuid.uuid4(), uuid.uuid4()
    for key in (f"organizations/{org}/../{other}/documents/x.txt", f"organizations/{org}/media/../../x.txt",
                f"organizations/{org}/media\\outside.txt"):
        with pytest.raises(PermissionError): storage.generate_signed_url(org, key)
        with pytest.raises(PermissionError): await storage.download(organization_id=org, object_key=key)
    assert protected.read_bytes() == b"Protected sentinel"


@pytest.mark.asyncio
async def test_retrieval_fails_closed_without_org_or_ai_policy_and_respects_customer_access():
    permission = KnowledgePermissionService(None)
    good = {"organization_id": "tenant-a", "metadata": {"visibility": "INTERNAL", "ai_allowed": True, "customer_facing_allowed": False}}
    denied = [{"metadata": good["metadata"]}, {**good, "organization_id": "tenant-b"},
              {**good, "metadata": {"visibility": "INTERNAL"}},
              {**good, "metadata": {"visibility": "UNKNOWN", "ai_allowed": True}}]
    assert await permission.filter_results([good, *denied], "tenant-a", role="OWNER") == [good]
    assert await permission.filter_results([good], "tenant-a", role="not-a-role") == []
    assert await permission.filter_results([good], "tenant-a", channel="whatsapp", role="OWNER") == []
    customer = {**good, "metadata": {"visibility": "PUBLIC", "ai_allowed": True, "customer_facing_allowed": True}}
    assert await permission.filter_results([customer], "tenant-a", channel="whatsapp", role="CUSTOMER") == [customer]


@pytest.mark.asyncio
async def test_knowledge_api_visibility_and_policy_revocation(db_session, test_broker):
    from app.dependencies import get_db, get_current_broker, get_current_tenant, current_tenant_ctx, TenantContext
    from app.presentation.api.v1.knowledge import router
    from app.models.knowledge_models import KnowledgeDocument, KnowledgeChunk
    org, other = str(uuid.uuid4()), str(uuid.uuid4())
    role = {"value": "AGENT"}
    async def tenant():
        ctx = TenantContext(organization_id=org, broker_id=test_broker.id, role=role["value"])
        current_tenant_ctx.set(ctx)
        return ctx
    async def database(): yield db_session
    app = FastAPI(); app.include_router(router, prefix="/api/v1")
    app.dependency_overrides.update({get_db: database, get_current_broker: lambda: test_broker, get_current_tenant: tenant})
    public = KnowledgeDocument(organization_id=org, title="Internal synthetic policy", knowledge_type="POLICY", status="PUBLISHED", visibility="INTERNAL")
    private = KnowledgeDocument(organization_id=org, title="Admin synthetic policy", knowledge_type="POLICY", status="PUBLISHED", visibility="ADMIN_ONLY")
    foreign = KnowledgeDocument(organization_id=other, title="Foreign synthetic policy", knowledge_type="POLICY", status="PUBLISHED")
    db_session.add_all([public, private, foreign]); await db_session.flush()
    chunk = KnowledgeChunk(document_id=public.id, organization_id=org, chunk_index=0, chunk_type="paragraph", content="Synthetic knowledge", knowledge_type="POLICY")
    secret = KnowledgeChunk(document_id=private.id, organization_id=org, chunk_index=0, chunk_type="paragraph", content="Synthetic secret", knowledge_type="POLICY")
    db_session.add_all([chunk, secret]); await db_session.commit()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        listing = await client.get("/api/v1/knowledge/documents")
        assert listing.status_code == 200, listing.text
        assert [d["id"] for d in listing.json()["documents"]] == [public.id]
        for doc in (private, foreign):
            assert (await client.get(f"/api/v1/knowledge/documents/{doc.id}")).status_code == 404
        assert (await client.get(f"/api/v1/knowledge/chunks/{private.id}")).json() == []
        assert (await client.patch(f"/api/v1/knowledge/documents/{public.id}", json={"ai_allowed": False})).status_code == 403
        role["value"] = "OWNER"
        changed = await client.patch(f"/api/v1/knowledge/documents/{public.id}", json={"ai_allowed": False, "visibility": "MANAGER_ONLY"})
        assert changed.status_code == 200, changed.text
        await db_session.refresh(chunk)
        assert chunk.ai_allowed is False and chunk.visibility == "MANAGER_ONLY"
        role["value"] = "AGENT"
        assert (await client.get(f"/api/v1/knowledge/documents/{public.id}")).status_code == 404


@pytest.mark.asyncio
async def test_attachment_requires_real_parent_and_persists_bytes(db_session, tmp_path):
    from app.models.communication_models import OmnichannelConversation, ChannelMessage, MessageAttachment
    from app.modules.communication.media_handler.media_service import MediaHandler
    org, other, lead = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    convo = OmnichannelConversation(organization_id=org, lead_id=lead)
    db_session.add(convo); await db_session.flush()
    message = ChannelMessage(conversation_id=convo.id, organization_id=org, lead_id=lead, channel="webchat", direction="inbound", sender_identifier="synthetic-session")
    db_session.add(message); await db_session.commit()
    storage = ObjectStorageService(backend="local", base_dir=tmp_path / "attachments")
    handler = MediaHandler(storage_backend="local", object_storage=storage)
    content = b"Actual synthetic attachment data."
    for tenant, parent in ((other, message.id), (org, str(uuid.uuid4()))):
        with pytest.raises(ValueError):
            await handler.upload(content, "text/plain", "report.txt", tenant, parent, db_session)
    attachment = await handler.upload(content, "text/plain", "report.txt", org, message.id, db_session)
    await db_session.commit()
    saved = await db_session.scalar(select(MessageAttachment).where(MessageAttachment.id == attachment.id))
    assert saved.storage_provider == "local" and saved.file_size_bytes == len(content)
    assert not saved.is_virus_scanned and saved.is_safe is None
    assert await handler.download(saved.storage_key, org) == content
    with pytest.raises(PermissionError): await handler.download(saved.storage_key, other)


@pytest.mark.asyncio
@pytest.mark.parametrize("worker_name,extra", [
    ("_async_process_document", ["job"]), ("_async_run_ocr", []),
    ("_async_extract_facts", ["text", []]), ("_async_chunk_document", ["text", [], []]),
    ("_async_generate_embeddings", []),
    ("_async_index_document", []), ("_async_reindex_document", []),
    ("_async_delete_document", ["job", "user", "test"]),
])
async def test_knowledge_workers_deny_foreign_document_before_any_write(db_session, monkeypatch, worker_name, extra):
    from contextlib import asynccontextmanager
    import app.database as database
    from app.models.knowledge_models import KnowledgeDocument
    from app.modules.knowledge.workers import knowledge_tasks
    org, other = str(uuid.uuid4()), str(uuid.uuid4())
    doc = KnowledgeDocument(organization_id=org, title="Protected worker document", knowledge_type="POLICY", status="PUBLISHED")
    db_session.add(doc); await db_session.commit()
    @asynccontextmanager
    async def session(): yield db_session
    monkeypatch.setattr(database, "AsyncSessionLocal", session)
    with pytest.raises(ValueError, match="not available"):
        await getattr(knowledge_tasks, worker_name)(None, doc.id, other, *extra)
    await db_session.refresh(doc)
    assert doc.status == "PUBLISHED"


@pytest.mark.asyncio
async def test_ingestion_records_queue_failure_without_queued_success(db_session, tmp_path, monkeypatch):
    import hashlib
    from app.models.knowledge_models import KnowledgeDocument, KnowledgeProcessingJob
    from app.modules.knowledge.ingestion.knowledge_ingestion_service import KnowledgeIngestionService, KnowledgeQueueUnavailable
    from app.modules.knowledge.ingestion.storage_service import LocalStorageProvider
    from app.modules.knowledge.workers.knowledge_tasks import process_document
    from app.modules.security.services.malware_scanner import MalwareScanResult
    from tests.test_master_commitment_integrity import fixture
    org, broker, _, _ = await fixture(db_session)
    content = b"Actual synthetic policy content"
    scans = []
    async def clean_scanner_boundary(body):
        scans.append(body)
        return MalwareScanResult('CLEAN', hashlib.sha256(body).hexdigest())
    monkeypatch.setattr('app.modules.knowledge.ingestion.document_upload_validation.require_clean_scan', clean_scanner_boundary)
    def unavailable(**kwargs): raise RuntimeError("synthetic-queue-secret")
    monkeypatch.setattr(process_document, "apply_async", unavailable)
    storage = LocalStorageProvider(str(tmp_path / "knowledge"))
    service = KnowledgeIngestionService(db_session, storage=storage)
    with pytest.raises(KnowledgeQueueUnavailable) as error:
        await service.ingest_document(str(org.id), "policy.txt", content, "text/plain", "POLICY", "Synthetic", str(broker.id))
    doc = await db_session.scalar(select(KnowledgeDocument).where(KnowledgeDocument.id == error.value.document_id))
    job = await db_session.scalar(select(KnowledgeProcessingJob).where(KnowledgeProcessingJob.id == error.value.job_id))
    assert doc.status == "UPLOADED" and job.status == "failed"
    assert "synthetic-queue-secret" not in job.last_error
    assert scans == [content] and job.result_summary['malware_scan']['sha256'] == hashlib.sha256(content).hexdigest()
    assert await storage.retrieve(doc.storage_key) == content


@pytest.mark.asyncio
async def test_search_records_owned_query_and_feedback_rejects_inaccessible_sources(db_session, test_broker, monkeypatch):
    from app.dependencies import get_db, get_current_broker, get_current_tenant, current_tenant_ctx, TenantContext
    import app.presentation.api.v1.knowledge as api
    from app.models.knowledge_models import KnowledgeQuery, KnowledgeFeedback
    org = str(uuid.uuid4())
    async def tenant():
        ctx = TenantContext(organization_id=org, broker_id=test_broker.id, role="AGENT")
        current_tenant_ctx.set(ctx)
        return ctx
    async def database(): yield db_session
    async def search(self, **kwargs):
        assert kwargs["role"] == "AGENT" and kwargs["organization_id"] == org
        return SimpleNamespace(results=[], query=kwargs["query"], total_vector_hits=0, total_keyword_hits=0, retrieval_latency_ms=1, reranking_latency_ms=0)
    monkeypatch.setattr(api.HybridSearchService, "search", search)
    async def publish(event): pass
    monkeypatch.setattr(api.event_bus, "publish", publish)
    app = FastAPI(); app.include_router(api.router, prefix="/api/v1")
    app.dependency_overrides.update({get_db: database, get_current_broker: lambda: test_broker, get_current_tenant: tenant})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        result = await client.post("/api/v1/knowledge/search", json={"query": "Synthetic policy question"})
        assert result.status_code == 200, result.text
        query_id = result.json()["query_id"]
        query = await db_session.scalar(select(KnowledgeQuery).where(KnowledgeQuery.id == query_id))
        assert query.agent_id == str(test_broker.id) and query.organization_id == org
        feedback = {"query_id": query_id, "feedback_type": "POSITIVE"}
        assert (await client.post("/api/v1/knowledge/feedback", json={**feedback, "query_id": str(uuid.uuid4())})).status_code == 404
        assert (await client.post("/api/v1/knowledge/feedback", json={**feedback, "document_ids_flagged": [str(uuid.uuid4())]})).status_code == 404
        response = await client.post("/api/v1/knowledge/feedback", json=feedback)
        assert response.status_code == 201, response.text
        stored = await db_session.scalar(select(KnowledgeFeedback).where(KnowledgeFeedback.id == response.json()["feedback_id"]))
        assert stored.query_id == query_id and stored.organization_id == org
