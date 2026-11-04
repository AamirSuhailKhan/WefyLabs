"""Time-limited private object downloads. Signatures are bearer capabilities."""
from functools import lru_cache
from urllib.parse import quote
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from app.infrastructure.storage.object_storage import ObjectStorageService

router = APIRouter(prefix="/storage", tags=["Private object storage"])

@lru_cache(maxsize=1)
def get_object_storage_service():
    return ObjectStorageService()

@router.get("/download")
async def download_private_object(
    key: str = Query(..., min_length=1, max_length=512),
    org: UUID = Query(...), expires: int = Query(..., gt=0),
    sig: str = Query(..., min_length=64, max_length=64, pattern="^[a-f0-9]{64}$"),
    storage: ObjectStorageService = Depends(get_object_storage_service),
):
    try:
        storage._validate_tenant_containment(org, key)
        if not storage.verify_signed_url(org, key, expires, sig):
            raise HTTPException(403, "Download link is invalid or expired")
        content, metadata = await storage.download(organization_id=org, object_key=key)
    except PermissionError:
        raise HTTPException(403, "Download link is invalid or expired") from None
    except FileNotFoundError:
        raise HTTPException(404, "File not found") from None
    except RuntimeError:
        raise HTTPException(503, "File storage is temporarily unavailable") from None
    filename = metadata.filename.split("_", 1)[-1]
    return Response(content=content, media_type=metadata.content_type, headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(filename, safe=""),
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    })
