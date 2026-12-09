import io
from datetime import datetime, timezone
import pytest
from app.config import settings
from app.infrastructure.storage.object_storage import S3StorageBackend, ObjectStorageService
from app.modules.knowledge.ingestion.storage_service import LocalStorageProvider, get_storage_provider


class ProviderError(Exception):
    def __init__(self, code):
        super().__init__("synthetic-secret-must-not-leak")
        self.response = {"Error": {"Code": code}}


class PrivateObjectClient:
    def __init__(self):
        self.objects = {}
        self.last_body = None
    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[(Bucket, Key)] = (Body, ContentType)
        return {}
    def get_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects: raise ProviderError("NoSuchKey")
        self.last_body = io.BytesIO(self.objects[(Bucket, Key)][0])
        return {"Body": self.last_body}
    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects: raise ProviderError("404")
        content, mime = self.objects[(Bucket, Key)]
        return {"ContentLength": len(content), "ContentType": mime, "ETag": '"actual-test-etag"', "LastModified": datetime(2026, 1, 1, tzinfo=timezone.utc)}
    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)
        return {}


@pytest.mark.asyncio
async def test_s3_roundtrip_metadata_and_body_cleanup():
    backend = S3StorageBackend("synthetic-private-bucket", access_key_id="synthetic", secret_access_key="synthetic")
    client = PrivateObjectClient(); backend._s3 = client
    key = "organizations/synthetic/documents/one/file.txt"
    await backend.write(key, b"Synthetic private bytes", "text/plain")
    assert await backend.exists(key)
    assert await backend.read(key) == b"Synthetic private bytes"
    assert client.last_body.closed
    stat = await backend.get_stat(key)
    assert stat["size_bytes"] == 23 and stat["created_at"].year == 2026
    assert await backend.delete(key)
    assert not await backend.exists(key)
    with pytest.raises(FileNotFoundError): await backend.read(key)


@pytest.mark.asyncio
async def test_s3_authorization_failure_is_not_missing_or_success():
    backend = S3StorageBackend("synthetic")
    class ForbiddenClient:
        def head_object(self, **kwargs): raise ProviderError("AccessDenied")
    backend._s3 = ForbiddenClient()
    with pytest.raises(RuntimeError) as error:
        await backend.exists("private")
    assert "synthetic-secret-must-not-leak" not in str(error.value)
    missing = S3StorageBackend("synthetic")
    with pytest.raises(RuntimeError): missing._client()


@pytest.mark.asyncio
async def test_local_knowledge_paths_cannot_escape_root(tmp_path):
    provider = LocalStorageProvider(str(tmp_path / "storage"))
    outside = tmp_path / "outside.txt"; outside.write_bytes(b"Synthetic protected sentinel")
    for key in ("../outside.txt", str(outside)):
        with pytest.raises(ValueError): await provider.store(b"Overwrite", key)
        with pytest.raises(ValueError): await provider.retrieve(key)
        with pytest.raises(ValueError): await provider.delete(key)
    assert outside.read_bytes() == b"Synthetic protected sentinel"
    await provider.store(b"Valid data", "knowledge/tenant/document.txt")
    assert await provider.retrieve("knowledge/tenant/document.txt") == b"Valid data"
    with pytest.raises(NotImplementedError): provider.generate_signed_url("knowledge/tenant/document.txt")


def test_unknown_and_test_storage_fail_closed_in_production(monkeypatch):
    with pytest.raises(ValueError): get_storage_provider("misspelled-provider")
    for env_name in ("production", "staging"):
        monkeypatch.setattr(settings, "ENV", env_name)
        monkeypatch.setattr(settings, "ALLOW_LOCAL_STORAGE_IN_PROD", False)
        with pytest.raises(ValueError): get_storage_provider("mock")
        with pytest.raises(ValueError): get_storage_provider("local")
        with pytest.raises(RuntimeError): ObjectStorageService(backend="local")
        with pytest.raises(RuntimeError): ObjectStorageService(backend="test")


@pytest.mark.asyncio
async def test_local_stat_etag_hashes_actual_bytes_not_only_path_and_mtime(tmp_path):
    import hashlib
    import os
    from app.infrastructure.storage.object_storage import LocalStorageBackend
    backend = LocalStorageBackend(tmp_path)
    key = "organizations/synthetic/documents/content.txt"
    await backend.write(key, b"first", "text/plain")
    path = tmp_path / key
    timestamp = path.stat().st_mtime_ns
    first = await backend.get_stat(key)
    await backend.write(key, b"other", "text/plain")
    os.utime(path, ns=(timestamp, timestamp))
    second = await backend.get_stat(key)
    assert first["size_bytes"] == second["size_bytes"] == 5
    assert first["etag"] == hashlib.sha256(b"first").hexdigest()
    assert second["etag"] == hashlib.sha256(b"other").hexdigest()
    assert first["etag"] != second["etag"]
