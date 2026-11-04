"""Actual local PG/HTTP/storage/ClamD and worker-function persistence proof.

Queue publication is an explicit recorded boundary here, not a real worker claim.
"""
import asyncio
import hashlib
import io
import os
from unittest.mock import MagicMock

import app.modules.knowledge.ingestion.knowledge_ingestion_service as ingestion_module
import httpx
import pytest
from app.config import settings
from app.database import Base, get_db
from app.infrastructure.events.event_bus import event_bus
from app.infrastructure.tenancy.scope import TenantIsolationError
from app.models.broker import Broker
from app.models.knowledge_models import (
    KnowledgeDocument,
    KnowledgeDocumentVersion,
    KnowledgeProcessingJob,
)
from app.models.organization import Organization, OrganizationMember
from app.models.outbox_models import OutboxEvent
from app.modules.auth.service import create_access_token
from app.modules.knowledge.ingestion.knowledge_ingestion_service import (
    KnowledgeIngestionService,
)
from app.modules.knowledge.ingestion.storage_service import get_storage_provider
from app.modules.knowledge.parsing.document_parsing_service import (
    DocumentParsingService,
)
from app.modules.knowledge.workers import knowledge_tasks
from app.modules.security.controller.security_controller import (
    router as security_router,
)
from app.modules.security.tests.test_local_clamav_engine import SYNTHETIC_CLAM_MARKER
from app.presentation.api.v1.knowledge import router as knowledge_router
from fastapi import FastAPI
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.master_native_fixture import is_master_postgres_fixture
from tests.test_master_commitment_integrity import fixture


@pytest.mark.asyncio
async def test_native_document_gates_persist_evidence_and_stop_invalid_parser(monkeypatch, tmp_path):
    if not is_master_postgres_fixture(make_url(settings.DATABASE_URL)) or os.getenv('MASTER_CLAMAV_ENGINE_VERIFICATION') != '1':
        pytest.skip('Requires exact local PostgreSQL and isolated local ClamAV engine')
    assert settings.CLAMAV_HOST == 'wefylabs-master-antivirus' and settings.CLAMAV_PORT == 3310
    monkeypatch.setattr(event_bus, '_handlers', {})
    monkeypatch.setattr(event_bus, '_wildcard_handlers', [])
    monkeypatch.setenv('KNOWLEDGE_STORAGE_ROOT', str(tmp_path))
    monkeypatch.setattr(settings, 'KNOWLEDGE_STORAGE_PROVIDER', 'local')
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    import app.database as database_module
    monkeypatch.setattr(database_module, 'AsyncSessionLocal', factory)
    queue, downstream = [], []
    monkeypatch.setattr(knowledge_tasks.process_document, 'apply_async', lambda **kwargs: queue.append(kwargs))
    for task in [knowledge_tasks.extract_facts, knowledge_tasks.chunk_document_task, knowledge_tasks.run_ocr]:
        monkeypatch.setattr(task, 'apply_async', lambda **kwargs: downstream.append(kwargs))
    org_id = broker_id = None
    try:
        async with factory() as db:
            org, broker, _, _ = await fixture(db)
            org_id, broker_id = org.id, broker.id
            (await db.get(OrganizationMember, (org_id, broker_id))).role = 'owner'
            await db.commit()
        app = FastAPI()
        app.include_router(knowledge_router, prefix='/api/v1')
        app.include_router(security_router)

        async def database():
            async with factory() as db:
                yield db

        app.dependency_overrides[get_db] = database
        token = create_access_token(data={'sub': str(broker_id)})
        headers = {'Authorization': f'Bearer {token}', 'X-WefyLabs-Organization-Id': str(org_id)}
        content = b'Synthetic native brochure, actual stored UTF-8 text.'
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://synthetic.local', headers=headers) as client:
            with monkeypatch.context() as unavailable:
                unavailable.setattr(settings, 'CLAMAV_HOST', None)
                response = await client.post('/api/v1/knowledge/documents', data={'title': 'Synthetic', 'knowledge_type': 'PROJECT'},
                                             files={'file': ('brochure.txt', content, 'text/plain')})
                assert response.status_code == 503, response.text
                scan_response = await client.post('/v1/security/file-scan', files={'file': ('brochure.txt', content, 'text/plain')})
                assert scan_response.status_code == 503, scan_response.text
            rejected = await client.post('/api/v1/knowledge/documents', data={'title': 'Synthetic rejected', 'knowledge_type': 'PROJECT'},
                                         files={'file': ('marked.txt', SYNTHETIC_CLAM_MARKER, 'text/plain')})
            assert rejected.status_code == 422, rejected.text
            async with factory() as independent:
                assert await independent.scalar(select(func.count()).select_from(KnowledgeDocument).where(KnowledgeDocument.organization_id == str(org_id))) == 0
            assert not queue and not list(tmp_path.rglob('*'))

            accepted = await client.post('/api/v1/knowledge/documents', data={'title': 'Synthetic valid', 'knowledge_type': 'PROJECT'},
                                         files={'file': ('brochure.txt', content, 'text/plain')})
            assert accepted.status_code == 202, accepted.text
            result = accepted.json()
            document_id, job_id = result['document_id'], result['job_id']
            assert len(queue) == 1 and queue[0]['kwargs']['job_id'] == job_id
            scan_response = await client.post('/v1/security/file-scan', files={'file': ('brochure.txt', content, 'text/plain')})
            assert scan_response.status_code == 200, scan_response.text
            assert scan_response.json()['data']['malware_scan']['sha256'] == hashlib.sha256(content).hexdigest()
            async with factory() as independent:
                document = await independent.get(KnowledgeDocument, document_id)
                job = await independent.get(KnowledgeProcessingJob, job_id)
                assert document.organization_id == str(org_id) and document.status == 'UPLOADED'
                assert job.result_summary['malware_scan']['status'] == 'CLEAN'
                assert job.result_summary['malware_scan']['sha256'] == hashlib.sha256(content).hexdigest()
                assert job.result_summary['document_version_id'] == document.current_version_id
                parsed = await DocumentParsingService(independent).parse_document(
                    document_id, str(org_id), document.storage_key, document.storage_provider, document.mime_type, document.file_name,
                )
                assert parsed.full_text == content.decode()
                with pytest.raises(TenantIsolationError) as unavailable_document:
                    await DocumentParsingService(independent).parse_document(
                        document_id, str(org_id), 'knowledge/foreign/private.txt', document.storage_provider, document.mime_type, document.file_name,
                    )
                assert unavailable_document.value.status_code == 404
            task = MagicMock()
            await knowledge_tasks._async_process_document(task, document_id, str(org_id), job_id)
            task.retry.assert_not_called()
            assert len(downstream) == 2
            async with factory() as independent:
                assert (await independent.get(KnowledgeDocument, document_id)).status == 'PARSED'
                job = await independent.get(KnowledgeProcessingJob, job_id)
                assert job.status == 'completed' and job.result_summary['malware_scan']['status'] == 'CLEAN'

            async with factory() as db:
                original = await db.get(KnowledgeDocument, document_id)
                original_version = original.current_version_id
                with pytest.raises(ValueError, match='malware scanner'):
                    await KnowledgeIngestionService(db).create_new_version(str(org_id), document_id, 'marked.txt', SYNTHETIC_CLAM_MARKER,
                                                                         'text/plain', str(broker_id), 'Synthetic rejected version')
                assert original.current_version_id == original_version
                version = await KnowledgeIngestionService(db).create_new_version(str(org_id), document_id, 'updated.md', b'# Synthetic updated brochure',
                                                                                 'text/markdown', str(broker_id), 'Synthetic valid version')
            assert len(queue) == 2 and queue[-1]['kwargs']['job_id'] == version['job_id']
            async with factory() as independent:
                document = await independent.get(KnowledgeDocument, document_id)
                assert document.file_name == 'updated.md' and document.mime_type == 'text/markdown'
                assert document.current_version_id == version['version_id']
                assert (await independent.get(KnowledgeDocumentVersion, original_version)).is_active is False
                job = await independent.get(KnowledgeProcessingJob, version['job_id'])
                assert job.result_summary['document_version_id'] == version['version_id']

            downstream.clear()
            invalid = await client.post('/api/v1/knowledge/documents', data={'title': 'Synthetic malformed PDF', 'knowledge_type': 'PROJECT'},
                                        files={'file': ('invalid.pdf', b'%PDF-1.7\nnot a valid PDF', 'application/pdf')})
            assert invalid.status_code == 202, invalid.text
            invalid_result = invalid.json()
            task = MagicMock()
            await knowledge_tasks._async_process_document(task, invalid_result['document_id'], str(org_id), invalid_result['job_id'])
            task.retry.assert_not_called()
            assert not downstream
            async with factory() as independent:
                assert (await independent.get(KnowledgeDocument, invalid_result['document_id'])).status == 'FAILED'
                assert (await independent.get(KnowledgeProcessingJob, invalid_result['job_id'])).status == 'failed'
                foreign_parent = (await independent.get(KnowledgeDocument, invalid_result['document_id'])).current_version_id
            async with factory() as db:
                original = await db.get(KnowledgeDocument, document_id)
                original.current_version_id = foreign_parent
                await db.commit()
                with pytest.raises(ValueError, match='Current document version is unavailable'):
                    await KnowledgeIngestionService(db).create_new_version(str(org_id), document_id, 'invalid-parent.txt', content,
                                                                         'text/plain', str(broker_id), 'Must not archive another document version')
                await db.rollback()
            async with factory() as repair:
                (await repair.get(KnowledgeDocument, document_id)).current_version_id = version['version_id']
                assert (await repair.get(KnowledgeDocumentVersion, foreign_parent)).is_active is True
                await repair.commit()

            async def next_version(index):
                async with factory() as db:
                    return await KnowledgeIngestionService(db).create_new_version(
                        str(org_id), document_id, f'concurrent-{index}.txt', f'Synthetic concurrent brochure {index}'.encode(),
                        'text/plain', str(broker_id), 'Actual concurrent native version proof',
                    )
            concurrent = await asyncio.gather(next_version(1), next_version(2))
            assert sorted(item['version_number'] for item in concurrent) == [3, 4]
            async with factory() as independent:
                versions = list((await independent.scalars(select(KnowledgeDocumentVersion).where(
                    KnowledgeDocumentVersion.document_id == document_id, KnowledgeDocumentVersion.organization_id == str(org_id),
                ).order_by(KnowledgeDocumentVersion.version_number))).all())
                assert len(versions) == 4 and sum(item.is_active for item in versions) == 1
                assert versions[-1].is_active
                assert (await independent.get(KnowledgeDocument, document_id)).current_version_id == versions[-1].id

            downstream.clear()
            task = MagicMock()
            await knowledge_tasks._async_process_document(task, document_id, str(org_id), version['job_id'])
            task.retry.assert_not_called()
            assert not downstream
            async with factory() as independent:
                assert (await independent.get(KnowledgeProcessingJob, version['job_id'])).status == 'superseded'
                document = await independent.get(KnowledgeDocument, document_id)
                assert document.status == 'UPLOADED'
                latest_job = await independent.scalar(select(KnowledgeProcessingJob).where(
                    KnowledgeProcessingJob.document_id == document_id,
                    KnowledgeProcessingJob.organization_id == str(org_id),
                    KnowledgeProcessingJob.idempotency_key == f'parse:{document_id}:v4',
                ))
                latest_job_id = latest_job.id
                storage = get_storage_provider(document.storage_provider)
                await storage.store(b'Synthetic storage corruption after the scan', document.storage_key)
            task = MagicMock()
            await knowledge_tasks._async_process_document(task, document_id, str(org_id), latest_job_id)
            task.retry.assert_not_called()
            assert not downstream
            async with factory() as independent:
                assert (await independent.get(KnowledgeDocument, document_id)).status == 'FAILED'
                assert (await independent.get(KnowledgeProcessingJob, latest_job_id)).status == 'failed'

            actual_validator = ingestion_module.validate_document_upload
            async def delete_during_scanning(*args):
                validation = await actual_validator(*args)
                async with factory() as deleter:
                    (await deleter.get(KnowledgeDocument, invalid_result['document_id'])).status = 'DELETED'
                    await deleter.commit()
                return validation
            with monkeypatch.context() as scanning:
                scanning.setattr(ingestion_module, 'validate_document_upload', delete_during_scanning)
                async with factory() as db:
                    with pytest.raises(ValueError, match='not found or access denied'):
                        await KnowledgeIngestionService(db).create_new_version(str(org_id), invalid_result['document_id'], 'race.txt', content,
                                                                             'text/plain', str(broker_id), 'Deletion must win over awaited scan')
            async with factory() as db:
                deleted = await db.get(KnowledgeDocument, invalid_result['document_id'])
                deleted.status = 'DELETED'
                await db.commit()
                with pytest.raises(ValueError, match='not found or access denied'):
                    await KnowledgeIngestionService(db).create_new_version(str(org_id), deleted.id, 'restore.txt', content,
                                                                         'text/plain', str(broker_id), 'Must not resurrect a deleted document')
                assert deleted.status == 'DELETED'

            from PIL import Image, ImageDraw, ImageFont
            output = io.BytesIO()
            with Image.new('RGB', (500, 100), 'white') as image:
                ImageDraw.Draw(image).text((20, 20), 'WEFYLABS 12345', fill='black', font=ImageFont.load_default(size=36))
                image.save(output, format='PNG')
            image_upload = await client.post('/api/v1/knowledge/documents', data={'title': 'Synthetic OCR document', 'knowledge_type': 'PROJECT'},
                                             files={'file': ('ocr.png', output.getvalue(), 'image/png')})
            assert image_upload.status_code == 202, image_upload.text
            image_result = image_upload.json()
            downstream.clear()
            await knowledge_tasks._async_process_document(MagicMock(), image_result['document_id'], str(org_id), image_result['job_id'])
            assert len(downstream) == 1 and downstream[0]['queue'] == 'knowledge-ocr'
            async with factory() as independent:
                assert (await independent.get(KnowledgeDocument, image_result['document_id'])).ocr_used is False
            downstream.clear()
            await knowledge_tasks._async_run_ocr(MagicMock(), image_result['document_id'], str(org_id))
            assert {item['queue'] for item in downstream} == {'knowledge-extraction', 'knowledge-chunking'}
            assert all('WEFYLABS' in item['kwargs']['parsed_text'].upper() and '12345' in item['kwargs']['parsed_text'] for item in downstream)
            async with factory() as independent:
                image_document = await independent.get(KnowledgeDocument, image_result['document_id'])
                assert image_document.ocr_used and image_document.ocr_provider == 'tesseract' and image_document.status == 'PARSED'
    finally:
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
        await engine.dispose()
