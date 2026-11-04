"""
Media Handler — Secure Attachment Processing
=============================================
Handles upload, download, validation, and storage of message attachments.

Attachments persist through the canonical tenant-scoped object storage service.
An explicit in-memory provider is available only in the testing environment.
"""
from __future__ import annotations

import hashlib
import logging
import mimetypes
from typing import Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.communication_models import MessageAttachment

logger = logging.getLogger(__name__)

# Allowed MIME types per category
_ALLOWED_MIME_TYPES = {
    "image": {"image/jpeg", "image/png", "image/gif", "image/webp"},
    "video": {"video/mp4", "video/quicktime", "video/x-msvideo"},
    "audio": {"audio/mpeg", "audio/ogg", "audio/wav", "audio/aac"},
    "voice_note": {"audio/ogg", "audio/aac", "audio/mpeg"},
    "document": {
        "application/pdf",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",
        "text/plain",
        "text/csv",
    },
    "floor_plan": {"application/pdf", "image/png", "image/jpeg"},
    "brochure": {"application/pdf"},
}

# Max file sizes in bytes
_MAX_FILE_SIZES = {
    "image": 10 * 1024 * 1024,      # 10 MB
    "video": 100 * 1024 * 1024,     # 100 MB
    "audio": 25 * 1024 * 1024,      # 25 MB
    "voice_note": 5 * 1024 * 1024,  # 5 MB
    "document": 50 * 1024 * 1024,   # 50 MB
    "floor_plan": 50 * 1024 * 1024,
    "brochure": 50 * 1024 * 1024,
}


class MediaHandler:
    """Persist attachment bytes and metadata with tenant ownership validation."""

    def __init__(self, storage_backend: Optional[str] = None, object_storage=None):
        from app.config import settings
        self._storage_backend = storage_backend or settings.STORAGE_BACKEND
        if self._storage_backend == "mock" and settings.ENV not in ("testing", "test"):
            raise RuntimeError("Mock attachment storage is prohibited outside tests")
        self._service = object_storage
        self._mock_objects = {}

    def _storage_service(self):
        if self._service is None:
            from app.presentation.api.v1.storage import get_object_storage_service
            self._service = get_object_storage_service()
        return self._service

    async def upload(self, file_bytes: bytes, mime_type: str, file_name: str,
                     organization_id: str, message_id: str, db: AsyncSession,
                     file_type: Optional[str] = None) -> MessageAttachment:
        from sqlalchemy import select
        from app.models.communication_models import ChannelMessage
        from app.infrastructure.tenancy.scope import require_organization_id
        organization_id = str(require_organization_id(organization_id))
        parent = await db.scalar(select(ChannelMessage.id).where(
            ChannelMessage.id == message_id, ChannelMessage.organization_id == organization_id))
        if not parent:
            raise ValueError("Message is not available in this organization")
        verified_mime = mimetypes.guess_type(file_name)[0] or mime_type
        detected_type = file_type or self._detect_file_type(verified_mime)
        self._validate(file_bytes, verified_mime, detected_type)
        if self._storage_backend == "mock":
            from app.modules.security.services.file_security import FileSecurityScanner
            valid, error = FileSecurityScanner.scan_file(file_name, file_bytes)
            if not valid: raise ValueError(error)
            key = f"organizations/{organization_id}/media/{message_id}/{hashlib.sha256(file_bytes).hexdigest()}"
            self._mock_objects[key] = file_bytes
            url = "mock://media/" + key
        else:
            metadata = await self._storage_service().upload(organization_id=organization_id,
                resource_type="media", resource_id=message_id, filename=file_name,
                content=file_bytes, content_type=verified_mime, is_private=True)
            key, url = metadata.object_key, metadata.signed_url
        attachment = MessageAttachment(message_id=message_id, organization_id=organization_id,
            file_name=file_name, mime_type=verified_mime, file_size_bytes=len(file_bytes),
            file_type=detected_type, storage_provider=self._storage_backend,
            storage_key=key, public_url=url, is_virus_scanned=False, is_safe=None)
        try:
            async with db.begin_nested():
                db.add(attachment)
                await db.flush()
        except Exception:
            try: await self.delete(key, organization_id)
            except Exception as error: logger.warning("Attachment compensation failed (%s)", type(error).__name__)
            raise
        return attachment

    async def download(self, storage_key: str, organization_id: Optional[str] = None) -> bytes:
        if self._storage_backend == "mock":
            return self._mock_objects[storage_key]
        if not organization_id: raise ValueError("Organization context is required")
        content, _ = await self._storage_service().download(organization_id=organization_id, object_key=storage_key)
        return content

    async def delete(self, storage_key: str, organization_id: str) -> bool:
        if self._storage_backend == "mock":
            return self._mock_objects.pop(storage_key, None) is not None
        return await self._storage_service().delete(organization_id=organization_id, object_key=storage_key)

    async def get_public_url(self, storage_key: str, expires_seconds: int = 3600,
                             organization_id: Optional[str] = None) -> str:
        if self._storage_backend == "mock": return "mock://media/" + storage_key
        if not organization_id: raise ValueError("Organization context is required")
        return self._storage_service().generate_signed_url(organization_id, storage_key, expires_seconds)

    def _validate(self, file_bytes: bytes, mime_type: str, file_type: str) -> None:
        """Validate file size and MIME type."""
        if file_type not in _ALLOWED_MIME_TYPES or not file_bytes:
            raise ValueError("An allowed file type and nonempty content are required")
        allowed = _ALLOWED_MIME_TYPES[file_type]
        if allowed and mime_type not in allowed:
            raise ValueError(
                f"MIME type {mime_type!r} not allowed for file_type={file_type}. "
                f"Allowed: {allowed}"
            )

        max_size = _MAX_FILE_SIZES.get(file_type, 50 * 1024 * 1024)
        if len(file_bytes) > max_size:
            raise ValueError(
                f"File too large: {len(file_bytes)} bytes > max {max_size} bytes for {file_type}"
            )

    def _detect_file_type(self, mime_type: str) -> str:
        """Detect file_type category from MIME type."""
        if mime_type.startswith("image/"):
            return "image"
        if mime_type.startswith("video/"):
            return "video"
        if "pdf" in mime_type:
            return "document"
        if mime_type.startswith("audio/"):
            return "audio"
        if "zip" in mime_type:
            return "document"
        if "word" in mime_type or "excel" in mime_type or "sheet" in mime_type:
            return "document"
        return "document"
