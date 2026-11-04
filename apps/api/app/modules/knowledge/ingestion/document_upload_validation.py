"""Shared new-document/version gates before database mutation or storage."""
import asyncio

from app.modules.security.services.file_security import FileSecurityScanner
from app.modules.security.services.malware_scanner import require_clean_scan

MIME_BY_EXTENSION = {
    'pdf': ('application/pdf',),
    'docx': ('application/vnd.openxmlformats-officedocument.wordprocessingml.document',),
    'txt': ('text/plain',),
    'csv': ('text/csv', 'application/csv'),
    'html': ('text/html',), 'htm': ('text/html',),
    'md': ('text/markdown', 'text/x-markdown'), 'markdown': ('text/markdown', 'text/x-markdown'),
    'jpg': ('image/jpeg',), 'jpeg': ('image/jpeg',), 'png': ('image/png',),
    'tif': ('image/tiff',), 'tiff': ('image/tiff',),
}
KNOWLEDGE_MIME_TYPES = frozenset(value for values in MIME_BY_EXTENSION.values() for value in values)


async def validate_document_upload(filename, content, mime_type):
    extension = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    allowed = MIME_BY_EXTENSION.get(extension)
    supplied = (mime_type or '').split(';', 1)[0].strip().lower()
    if not allowed or supplied not in {*allowed, '', 'application/octet-stream'}:
        raise ValueError('Document MIME type does not match a supported file extension.')
    passed, reason = await asyncio.to_thread(
        FileSecurityScanner.scan_file, filename, content, allowed_extensions=frozenset(MIME_BY_EXTENSION),
    )
    if not passed:
        raise ValueError(f'Document rejected by security scanner: {reason}')
    if extension in {'txt', 'csv', 'html', 'htm', 'md', 'markdown'}:
        try:
            text = content.decode('utf-8-sig')
        except UnicodeDecodeError as error:
            raise ValueError('Text documents must use UTF-8 encoding.') from error
        if '\0' in text:
            raise ValueError('Text documents cannot contain binary null bytes.')
    return allowed[0], await require_clean_scan(content)
