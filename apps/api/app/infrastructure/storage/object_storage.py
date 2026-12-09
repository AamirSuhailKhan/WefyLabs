"""
Canonical Enterprise Object Storage Service
============================================
Enforces:
1. Tenant Isolation: Every object key starts with `organizations/{organization_id}/...`.
2. Secure Object Key Standard: `organizations/{org_id}/{resource_type}/{resource_id}/{file_id}_{safe_filename}`.
3. Strict File Security: MIME verification, magic-byte inspection, extension allowlists, size limits via FileSecurityScanner.
4. Signed URLs: Time-limited, HMAC-signed download URLs for private customer documents.
5. Durable Cloud Storage: Supports S3-compatible providers (AWS S3, Cloudflare R2, MinIO, Backblaze B2, GCS) for production.
6. Zero Fake Success: Failed storage operations raise or return truthful error contracts, never silent success.
"""
from __future__ import annotations

import abc
import asyncio
import base64
import hashlib
import hmac
import logging
import os
import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union
from urllib.parse import urlencode

import httpx

from app.config import settings
from app.infrastructure.tenancy.scope import require_organization_id
from app.modules.security.services.file_security import FileSecurityScanner

logger = logging.getLogger("wefylabs.storage.object_storage")


@dataclass
class StorageObjectMetadata:
    object_key: str
    organization_id: uuid.UUID
    resource_type: str
    resource_id: str
    filename: str
    content_type: str
    size_bytes: int
    etag: str
    created_at: datetime
    is_private: bool = True
    signed_url: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "object_key": self.object_key,
            "organization_id": str(self.organization_id),
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "filename": self.filename,
            "content_type": self.content_type,
            "size_bytes": self.size_bytes,
            "etag": self.etag,
            "created_at": self.created_at.isoformat(),
            "is_private": self.is_private,
            "signed_url": self.signed_url,
        }


# ─────────────────────────────────────────────────────────────────────────────
# 1. STORAGE BACKEND ABSTRACTION & IMPLEMENTATIONS
# ─────────────────────────────────────────────────────────────────────────────

class BaseStorageBackend(abc.ABC):
    """Abstract interface for durable object storage backends."""

    @abc.abstractmethod
    async def write(self, key: str, content: bytes, content_type: str) -> None:
        """Writes bytes to durable storage."""
        pass

    @abc.abstractmethod
    async def read(self, key: str) -> bytes:
        """Reads bytes from storage. Raises FileNotFoundError if missing."""
        pass

    @abc.abstractmethod
    async def delete(self, key: str) -> bool:
        """Deletes object from storage. Returns True if deleted."""
        pass

    @abc.abstractmethod
    async def exists(self, key: str) -> bool:
        """Returns True if object exists."""
        pass

    @abc.abstractmethod
    async def get_stat(self, key: str) -> Dict[str, Any]:
        """Returns metadata: size_bytes, etag, created_at, content_type."""
        pass


class LocalStorageBackend(BaseStorageBackend):
    """Local filesystem adapter for development and testing."""

    def __init__(self, base_dir: Union[str, Path]):
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        resolved = (self.base_dir / Path(key)).resolve()
        if not resolved.is_relative_to(self.base_dir):
            raise PermissionError("Path traversal violation detected in storage key.")
        return resolved

    async def write(self, key: str, content: bytes, content_type: str) -> None:
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    async def read(self, key: str) -> bytes:
        target = self._resolve(key)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"Storage object '{key}' not found.")
        return target.read_bytes()

    async def delete(self, key: str) -> bool:
        target = self._resolve(key)
        if target.exists() and target.is_file():
            target.unlink()
            return True
        return False

    async def exists(self, key: str) -> bool:
        try:
            target = self._resolve(key)
            return target.exists() and target.is_file()
        except PermissionError:
            return False

    async def get_stat(self, key: str) -> Dict[str, Any]:
        target = self._resolve(key)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"Storage object '{key}' not found.")
        def inspect_file():
            with target.open("rb") as handle:
                st = os.fstat(handle.fileno())
                digest = hashlib.file_digest(handle, "sha256").hexdigest()
            return st, digest
        st, digest = await asyncio.to_thread(inspect_file)
        return {
            "size_bytes": st.st_size,
            "etag": digest,
            "created_at": datetime.fromtimestamp(st.st_ctime, tz=timezone.utc),
            "content_type": "application/octet-stream",
        }


class S3StorageBackend(BaseStorageBackend):
    """Private S3-compatible storage using authenticated SigV4 SDK requests."""

    def __init__(self, bucket_name: str, endpoint_url: Optional[str] = None,
                 region: str = "us-east-1", access_key_id: Optional[str] = None,
                 secret_access_key: Optional[str] = None):
        import threading
        if not bucket_name:
            raise ValueError("A configured storage bucket is required")
        self.bucket = bucket_name
        self.endpoint_url = endpoint_url
        self.region = region
        self.access_key = access_key_id or ""
        self.secret_key = secret_access_key or ""
        self._s3 = None
        self._client_lock = threading.Lock()

    def _client(self):
        if self._s3 is None:
            with self._client_lock:
                if self._s3 is None:
                    if not self.access_key or not self.secret_key:
                        raise RuntimeError("Storage access credentials are not configured")
                    import boto3
                    from botocore.config import Config
                    self._s3 = boto3.client("s3", endpoint_url=self.endpoint_url,
                        region_name=self.region, aws_access_key_id=self.access_key,
                        aws_secret_access_key=self.secret_key,
                        config=Config(signature_version="s3v4", connect_timeout=3,
                            read_timeout=20, retries={"total_max_attempts": 1},
                            max_pool_connections=10, s3={"addressing_style": "path"}))
        return self._s3

    async def _call(self, operation, key, **kwargs):
        import asyncio
        def execute():
            try:
                result = getattr(self._client(), operation)(Bucket=self.bucket, Key=key, **kwargs)
                if operation == "get_object":
                    body = result["Body"]
                    try:
                        return body.read()
                    finally:
                        body.close()
                return result
            except Exception as exc:
                code = str(getattr(exc, "response", {}).get("Error", {}).get("Code", ""))
                if operation in ("get_object", "head_object") and code in ("NoSuchKey", "NotFound", "404"):
                    raise FileNotFoundError("Storage object not found") from None
                raise RuntimeError(f"Storage {operation} failed ({type(exc).__name__})") from None
        return await asyncio.to_thread(execute)

    async def write(self, key: str, content: bytes, content_type: str) -> None:
        await self._call("put_object", key, Body=content, ContentType=content_type)

    async def read(self, key: str) -> bytes:
        return await self._call("get_object", key)

    async def delete(self, key: str) -> bool:
        await self._call("delete_object", key)
        return True

    async def exists(self, key: str) -> bool:
        try:
            await self._call("head_object", key)
            return True
        except FileNotFoundError:
            return False

    async def get_stat(self, key: str) -> Dict[str, Any]:
        response = await self._call("head_object", key)
        if response.get("LastModified") is None:
            raise RuntimeError("Storage modification timestamp is unavailable")
        return {"size_bytes": response["ContentLength"], "etag": response.get("ETag", "").strip('"'),
                "created_at": response["LastModified"], "content_type": response.get("ContentType", "application/octet-stream")}


class ObjectStorageService:
    """
    Canonical multi-tenant object storage service with built-in security gates.
    """

    def __init__(
        self,
        base_dir: Optional[str] = None,
        signing_secret: Optional[str] = None,
        backend: Optional[Union[str, BaseStorageBackend]] = None,
    ):
        self.signing_secret = (
            signing_secret
            or getattr(settings, "STORAGE_SIGNING_SECRET", "")
            or getattr(settings, "SECRET_KEY", "wefylabs_storage_secret")
        ).encode("utf-8")

        # ── Phase 0 P0.3: Fail-closed production storage gate ────────────────
        backend_name = (
            getattr(settings, "STORAGE_BACKEND", "local")
            if not isinstance(backend, str)
            else backend
        ).lower()

        is_prod = getattr(settings, "ENV", "").lower() in ("production", "prod", "staging")
        allow_local = getattr(settings, "ALLOW_LOCAL_STORAGE_IN_PROD", False)

        if is_prod and backend_name == "local" and not allow_local:
            raise RuntimeError(
                "STORAGE_BACKEND cannot be 'local' in production/staging! Ephemeral container filesystem "
                "will lose customer documents on redeploy. Configure 's3' or set ALLOW_LOCAL_STORAGE_IN_PROD=true."
            )

        if isinstance(backend, BaseStorageBackend):
            self.backend = backend
        elif backend_name == "s3":
            bucket = getattr(settings, "STORAGE_BUCKET_NAME", None)
            self.backend = S3StorageBackend(
                bucket_name=bucket,
                endpoint_url=getattr(settings, "STORAGE_ENDPOINT_URL", None),
                region=getattr(settings, "STORAGE_REGION", "us-east-1"),
                access_key_id=getattr(settings, "STORAGE_ACCESS_KEY_ID", None),
                secret_access_key=getattr(settings, "STORAGE_SECRET_ACCESS_KEY", None),
            )
        elif backend_name in ("local", "test"):
            if is_prod and backend_name == "test":
                raise RuntimeError("Test storage is prohibited in production")
            local_path = base_dir or getattr(settings, "STORAGE_LOCAL_DIR", "storage_data")
            self.backend = LocalStorageBackend(local_path)
        else:
            raise ValueError("Unsupported storage backend")

        self.base_dir = getattr(self.backend, "base_dir", Path("storage_data"))

    @staticmethod
    def sanitize_filename(filename: str) -> str:
        """Sanitize filename against path traversal and special characters."""
        clean = Path(filename).name
        clean = re.sub(r"[^\w\.-]", "_", clean)
        return clean[:128] or "unnamed_file"

    def build_object_key(
        self,
        organization_id: Union[str, uuid.UUID],
        resource_type: str,
        resource_id: str,
        filename: str,
    ) -> str:
        """
        Enforces Section 18: File Object Key Standard.
        Format: organizations/{org_id}/{resource_type}/{resource_id}/{file_id}_{filename}
        """
        org_uuid = require_organization_id(organization_id)
        clean_resource_type = re.sub(r"[^\w-]", "", resource_type.strip().lower()) or "documents"
        clean_resource_id = re.sub(r"[^\w-]", "", str(resource_id).strip()) or "general"
        safe_name = self.sanitize_filename(filename)
        file_uuid = uuid.uuid4().hex[:12]
        return f"organizations/{org_uuid}/{clean_resource_type}/{clean_resource_id}/{file_uuid}_{safe_name}"

    def _validate_tenant_containment(self, organization_id: Union[str, uuid.UUID], object_key: str) -> None:
        org_uuid = require_organization_id(organization_id)
        expected_prefix = f"organizations/{org_uuid}/"
        if (not object_key.startswith(expected_prefix) or "\\" in object_key
                or any(part in ("", ".", "..") for part in object_key.split("/"))):
            raise PermissionError(
                f"Cross-tenant access violation: key '{object_key}' does not belong to tenant '{org_uuid}'"
            )

    async def upload(
        self,
        *,
        organization_id: Union[str, uuid.UUID],
        resource_type: str,
        resource_id: str,
        filename: str,
        content: bytes,
        content_type: str = "application/octet-stream",
        is_private: bool = True,
    ) -> StorageObjectMetadata:
        """
        Uploads an object after running file security scans (magic-byte validation, extension whitelist, size check).
        """
        org_uuid = require_organization_id(organization_id)

        # 1. Security Gate: Validate MIME, extension, magic bytes, size
        valid, err = FileSecurityScanner.scan_file(filename, content)
        if not valid:
            logger.warning(f"[ObjectStorage:UploadRejected] Tenant: {org_uuid} | File: {filename} | Reason: {err}")
            raise ValueError(f"File upload security check failed: {err}")

        # 2. Build canonical tenant-scoped key
        object_key = self.build_object_key(org_uuid, resource_type, resource_id, filename)
        self._validate_tenant_containment(org_uuid, object_key)

        # 3. Write bytes to active storage backend
        await self.backend.write(object_key, content, content_type)
        size_bytes = len(content)
        etag = hashlib.sha256(content).hexdigest()
        now = datetime.now(timezone.utc)

        signed = self.generate_signed_url(org_uuid, object_key, expires_in_seconds=3600) if is_private else None

        logger.info(f"[ObjectStorage:Uploaded] Key: {object_key} | Size: {size_bytes} bytes | Tenant: {org_uuid}")

        return StorageObjectMetadata(
            object_key=object_key,
            organization_id=org_uuid,
            resource_type=resource_type,
            resource_id=resource_id,
            filename=self.sanitize_filename(filename),
            content_type=content_type,
            size_bytes=size_bytes,
            etag=etag,
            created_at=now,
            is_private=is_private,
            signed_url=signed,
        )

    async def download(
        self,
        *,
        organization_id: Union[str, uuid.UUID],
        object_key: str,
    ) -> Tuple[bytes, StorageObjectMetadata]:
        """Downloads an object belonging strictly to the requested tenant."""
        org_uuid = require_organization_id(organization_id)
        self._validate_tenant_containment(org_uuid, object_key)

        content = await self.backend.read(object_key)
        meta = await self.metadata(organization_id=org_uuid, object_key=object_key)
        return content, meta

    async def delete(
        self,
        *,
        organization_id: Union[str, uuid.UUID],
        object_key: str,
    ) -> bool:
        """Deletes an object belonging strictly to the requested tenant."""
        org_uuid = require_organization_id(organization_id)
        self._validate_tenant_containment(org_uuid, object_key)

        deleted = await self.backend.delete(object_key)
        if deleted:
            logger.info(f"[ObjectStorage:Deleted] Key: {object_key} | Tenant: {org_uuid}")
        return deleted

    async def exists(
        self,
        *,
        organization_id: Union[str, uuid.UUID],
        object_key: str,
    ) -> bool:
        """Checks if an object exists strictly within tenant boundaries."""
        org_uuid = require_organization_id(organization_id)
        try:
            self._validate_tenant_containment(org_uuid, object_key)
            return await self.backend.exists(object_key)
        except PermissionError:
            return False

    async def metadata(
        self,
        *,
        organization_id: Union[str, uuid.UUID],
        object_key: str,
    ) -> StorageObjectMetadata:
        """Retrieves metadata of a tenant-scoped object."""
        org_uuid = require_organization_id(organization_id)
        self._validate_tenant_containment(org_uuid, object_key)

        stat = await self.backend.get_stat(object_key)
        parts = object_key.split("/")
        resource_type = parts[2] if len(parts) > 2 else "general"
        resource_id = parts[3] if len(parts) > 3 else "unknown"
        filename = parts[-1] if len(parts) > 4 else "file"

        return StorageObjectMetadata(
            object_key=object_key,
            organization_id=org_uuid,
            resource_type=resource_type,
            resource_id=resource_id,
            filename=filename,
            content_type=stat.get("content_type", "application/octet-stream"),
            size_bytes=stat.get("size_bytes", 0),
            etag=stat.get("etag", ""),
            created_at=stat.get("created_at", datetime.now(timezone.utc)),
            is_private=True,
        )

    def generate_signed_url(
        self,
        organization_id: Union[str, uuid.UUID],
        object_key: str,
        expires_in_seconds: int = 3600,
    ) -> str:
        """
        Generates a secure HMAC time-limited signed URL for private documents.
        Never exposes permanent public URLs for private customer data.
        """
        org_uuid = require_organization_id(organization_id)
        self._validate_tenant_containment(org_uuid, object_key)

        if not 1 <= expires_in_seconds <= 3600:
            raise ValueError("Private file links must expire within one hour")
        expires_at = int(time.time()) + expires_in_seconds
        message = f"{org_uuid}:{object_key}:{expires_at}".encode("utf-8")
        signature = hmac.new(self.signing_secret, message, hashlib.sha256).hexdigest()

        return "/api/v1/storage/download?" + urlencode({"key": object_key, "org": str(org_uuid), "expires": expires_at, "sig": signature})

    def verify_signed_url(
        self,
        organization_id: Union[str, uuid.UUID],
        object_key: str,
        expires_at: int,
        signature: str,
    ) -> bool:
        """Verifies signature authenticity and timestamp liveness."""
        org_uuid = require_organization_id(organization_id)
        if int(time.time()) > expires_at:
            logger.warning(f"[ObjectStorage:ExpiredUrl] Key: {object_key} expired at {expires_at}")
            return False

        message = f"{org_uuid}:{object_key}:{expires_at}".encode("utf-8")
        expected_sig = hmac.new(self.signing_secret, message, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected_sig, signature)
