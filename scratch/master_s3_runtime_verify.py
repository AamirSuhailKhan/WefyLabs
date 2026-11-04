import asyncio, sys, uuid, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'apps'/'api'))
import httpx
from app.infrastructure.storage.object_storage import S3StorageBackend, ObjectStorageService

async def main():
    backend=S3StorageBackend('wefylabs-verification',endpoint_url='http://127.0.0.1:55900',access_key_id='wefylabs_local',secret_access_key='synthetic_storage_only_2026')
    service=ObjectStorageService(backend=backend,signing_secret='synthetic-signed-file-verification-only')
    org,other=uuid.uuid4(),uuid.uuid4()
    content=b'Synthetic private object storage verification.'
    uploaded=await service.upload(organization_id=org,resource_type='documents',resource_id=str(uuid.uuid4()),filename='synthetic-verification.txt',content=content,content_type='text/plain')
    try:
        downloaded,download_metadata=await service.download(organization_id=org,object_key=uploaded.object_key)
        assert downloaded==content and download_metadata.size_bytes==len(content)
        denied=False
        try: await service.download(organization_id=other,object_key=uploaded.object_key)
        except PermissionError: denied=True
        assert denied
        async with httpx.AsyncClient(trust_env=False) as client:
            unsigned=await client.get('http://127.0.0.1:55900/wefylabs-verification/'+uploaded.object_key)
            assert unsigned.status_code==403, unsigned.status_code
        wrong=S3StorageBackend('wefylabs-verification',endpoint_url='http://127.0.0.1:55900',access_key_id='wefylabs_local',secret_access_key='incorrect-synthetic-secret')
        try:
            try:
                await wrong.read(uploaded.object_key)
                raise AssertionError('Invalid credentials were accepted')
            except RuntimeError: pass
        finally:
            if wrong._s3: wrong._s3.close()
        metadata=await service.metadata(organization_id=org,object_key=uploaded.object_key)
        assert metadata.size_bytes==len(content)
        signed=backend._client().generate_presigned_url('get_object',Params={'Bucket':backend.bucket,'Key':uploaded.object_key},ExpiresIn=60)
        async with httpx.AsyncClient(trust_env=False) as client:
            response=await client.get(signed)
            assert response.status_code==200 and response.content==content
        print(json.dumps({'authenticated_roundtrip':True,'cross_tenant_denied':True,'unsigned_status':unsigned.status_code,'wrong_credentials_denied':True,'presigned_download_status':response.status_code,'size':len(content)}))
    finally:
        await service.delete(organization_id=org,object_key=uploaded.object_key)
        assert not await service.exists(organization_id=org,object_key=uploaded.object_key)
        backend._s3.close()
asyncio.run(main())
