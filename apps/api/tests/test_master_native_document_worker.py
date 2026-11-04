"""Opt-in real Redis/Celery parser proof, with no downstream/model consumer."""
import asyncio
import base64
import hashlib
import json
import os
from urllib.parse import urlsplit

import pytest
from app.celery_app import celery_app
from app.config import settings
from app.database import Base
from app.infrastructure.events.event_bus import event_bus
from app.models.broker import Broker
from app.models.knowledge_models import KnowledgeDocument, KnowledgeProcessingJob
from app.models.organization import Organization, OrganizationMember
from app.models.outbox_models import OutboxEvent
from app.modules.knowledge.ingestion.knowledge_ingestion_service import (
    KnowledgeIngestionService,
)
from app.modules.knowledge.ingestion.storage_service import get_storage_provider
from app.modules.knowledge.workers.knowledge_tasks import (
    chunk_document_task,
    extract_facts,
    process_document,
)
from redis.asyncio import Redis
from sqlalchemy import delete, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.master_native_fixture import is_master_postgres_fixture
from tests.test_master_commitment_integrity import fixture


@pytest.mark.asyncio
async def test_real_parser_worker_commits_parse_and_publishes_actual_stage_messages(monkeypatch):
    if os.getenv('MASTER_DOCUMENT_WORKER_VERIFICATION') != '1' or not is_master_postgres_fixture(make_url(settings.DATABASE_URL)):
        pytest.skip('Requires explicitly enabled exact local PostgreSQL/Redis parser worker')
    for endpoint in [celery_app.conf.broker_url, celery_app.conf.result_backend]:
        parsed = urlsplit(endpoint)
        assert (parsed.hostname, parsed.port, parsed.path) == ('wefylabs-master-redis', 6379, '/11')
    assert os.getenv('KNOWLEDGE_STORAGE_ROOT') == '/verification/master-knowledge-worker-storage'
    assert settings.CLAMAV_HOST == 'wefylabs-master-antivirus'
    assert celery_app.conf.task_always_eager is False
    monkeypatch.setattr(event_bus, '_handlers', {})
    monkeypatch.setattr(event_bus, '_wildcard_handlers', [])
    redis = Redis.from_url(settings.REDIS_URL)
    queues = ['knowledge-extraction', 'knowledge-chunking']
    expected_tasks = {'knowledge-extraction': extract_facts.name, 'knowledge-chunking': chunk_document_task.name}
    for queue in [*queues, 'master_document_parser_verification']:
        assert await redis.llen(queue) == 0, 'Refusing a parser proof with preexisting queued work'
    original_publish = process_document.apply_async
    publications = []

    def publish_to_isolated_queue(**kwargs):
        assert kwargs['queue'] == 'knowledge-parser'
        kwargs['queue'] = 'master_document_parser_verification'
        publications.append(dict(kwargs))
        return original_publish(**kwargs)

    monkeypatch.setattr(process_document, 'apply_async', publish_to_isolated_queue)
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    org_id = broker_id = storage_key = result = None
    owned_messages = []
    content = b'Synthetic native worker brochure; actual stored and parsed bytes.'
    try:
        async with factory() as db:
            org, broker, _, _ = await fixture(db)
            org_id, broker_id = org.id, broker.id
            (await db.get(OrganizationMember, (org_id, broker_id))).role = 'owner'
            await db.commit()
            accepted = await KnowledgeIngestionService(db).ingest_document(
                str(org_id), 'worker.txt', content, 'text/plain', 'PROJECT', 'Synthetic actual parser worker', str(broker_id),
            )
        assert len(publications) == 1 and publications[0]['task_id'] == accepted['job_id']
        result = celery_app.AsyncResult(accepted['job_id'])
        assert await asyncio.to_thread(result.get, timeout=45, disable_sync_subtasks=False) is None
        assert result.successful()
        async with factory() as independent:
            doc = await independent.get(KnowledgeDocument, accepted['document_id'])
            job = await independent.get(KnowledgeProcessingJob, accepted['job_id'])
            storage_key = doc.storage_key
            assert doc.organization_id == str(org_id) and doc.status == 'PARSED' and doc.total_pages == 1
            assert job.status == 'completed' and job.completed_at is not None
            assert job.result_summary['malware_scan']['sha256'] == hashlib.sha256(content).hexdigest()
            assert await get_storage_provider(doc.storage_provider).retrieve(storage_key) == content
        for queue in queues:
            messages = await redis.lrange(queue, 0, -1)
            matching = []
            for raw in messages:
                envelope = json.loads(raw)
                payload = json.loads(base64.b64decode(envelope['body'], validate=True))
                arguments = payload[1]
                if arguments.get('document_id') == accepted['document_id'] and arguments.get('organization_id') == str(org_id):
                    owned_messages.append((queue, raw))
                    assert envelope['headers']['task'] == expected_tasks[queue]
                    matching.append(arguments)
            assert len(messages) == len(matching) == 1
            assert matching[0]['parsed_text'] == content.decode()
        print({'real_worker_state': result.state, 'document_status': 'PARSED', 'actual_downstream_messages': len(owned_messages)})
    finally:
        for queue, raw in owned_messages:
            await redis.lrem(queue, 0, raw)
        if result is not None:
            await asyncio.to_thread(result.forget)
        if storage_key:
            await get_storage_provider('local').delete(storage_key)
        if org_id:
            async with factory() as cleanup:
                for table in reversed(Base.metadata.sorted_tables):
                    if 'organization_id' in table.c:
                        quoted = '"' + table.name.replace('"', '""') + '"'
                        await cleanup.execute(text(f'DELETE FROM public.{quoted} WHERE organization_id::text=:org'), {'org': str(org_id)})
                await cleanup.execute(delete(OutboxEvent).where(OutboxEvent.tenant_id == str(org_id)))
                await cleanup.execute(delete(Organization).where(Organization.id == org_id))
                await cleanup.execute(delete(Broker).where(Broker.id == broker_id))
                await cleanup.commit()
        await redis.aclose()
        await engine.dispose()
