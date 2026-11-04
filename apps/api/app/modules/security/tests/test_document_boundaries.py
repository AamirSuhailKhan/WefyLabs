"""Actual bounded archives and local recorded ClamD wire protocol, no providers."""
import asyncio
import hashlib
import io
import struct
import warnings
import zipfile
import zlib
from contextlib import asynccontextmanager

import pytest
from app.config import settings
from app.modules.knowledge.ingestion.document_upload_validation import (
    validate_document_upload,
)
from app.modules.knowledge.providers.document_parser import (
    DocumentParseError,
    DOCXParser,
    ImageParser,
    ParsedDocument,
    ParsedPage,
    PDFParser,
    get_parser,
    validate_parsed_document,
)
from app.modules.security.services.file_security import FileSecurityScanner
from app.modules.security.services.malware_scanner import (
    MalwareDetectedError,
    MalwareScannerUnavailable,
    require_clean_scan,
    scan_malware,
)
from app.modules.security.services.office_archive import (
    OfficeArchiveRejected,
    validate_office_archive,
)


def office_package(extension='docx', *, extra=(), main=None, content_types=None):
    part, content_type = {
        'docx': ('word/document.xml', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'),
        'xlsx': ('xl/workbook.xml', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml'),
    }[extension]
    output = io.BytesIO()
    content_types = content_types or (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/{part}" ContentType="{content_type}"/></Types>'
    ).encode()
    relationships = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                     f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="{part}"/>'
                     '</Relationships>').encode()
    if main is None:
        main = (b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                b'<w:body><w:p><w:r><w:t>Synthetic brochure</w:t></w:r></w:p></w:body></w:document>') if extension == 'docx' else b'<workbook/>'
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in [('[Content_Types].xml', content_types), ('_rels/.rels', relationships), (part, main), *extra]:
                archive.writestr(name, data)
    return output.getvalue()


@pytest.mark.parametrize('extension', ['docx', 'xlsx'])
def test_valid_bounded_office_package(extension):
    content = office_package(extension)
    validate_office_archive(content, extension)
    assert FileSecurityScanner.scan_file('brochure.' + extension, content) == (True, None)


@pytest.mark.parametrize('kind', [
    'magic_only', 'traversal', 'absolute', 'backslash', 'duplicate', 'macro', 'entities',
    'utf16_entities', 'invalid_xml', 'deep_xml', 'ratio', 'many_entries', 'count_mismatch',
    'inflated_member', 'encrypted', 'crc', 'wrong_format', 'missing_main_type',
])
def test_unsafe_office_package_rejected_before_office_library(kind):
    extra, main, content_types = [], None, None
    if kind in {'traversal', 'absolute', 'backslash', 'macro'}:
        name = {'traversal': '../outside.bin', 'absolute': '/outside.bin', 'backslash': 'word/outside.bin', 'macro': 'word/vbaProject.bin'}[kind]
        extra = [(name, b'synthetic')]
    elif kind == 'duplicate':
        extra = [('word/document.xml', b'<duplicate/>')]
    elif kind in {'entities', 'utf16_entities'}:
        xml = '<!DOCTYPE x [<!ENTITY v "expanded">]><x>&v;</x>'
        main = xml.encode('utf-16' if kind == 'utf16_entities' else 'utf-8')
    elif kind == 'invalid_xml':
        main = b'<broken>'
    elif kind == 'deep_xml':
        main = b'<x>' * 129 + b'</x>' * 129
    elif kind == 'ratio':
        extra = [('word/repeated.bin', b'A' * 1000000)]
    elif kind == 'many_entries':
        extra = [(f'word/entry-{index}.bin', b'x') for index in range(1000)]
    elif kind == 'missing_main_type':
        content_types = b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'
    content = bytearray(office_package(extra=extra, main=main, content_types=content_types))
    if kind == 'magic_only':
        content = bytearray(b'PK\x03\x04not a real office archive')
    elif kind == 'backslash':
        content = bytearray(bytes(content).replace(b'word/outside.bin', b'word\\outside.bin'))
    elif kind == 'count_mismatch':
        end = content.rfind(b'PK\x05\x06')
        struct.pack_into('<HH', content, end + 8, 1, 1)
    elif kind in {'inflated_member', 'encrypted', 'crc'}:
        central = content.find(b'PK\x01\x02')
        if kind == 'inflated_member':
            struct.pack_into('<I', content, central + 24, 1000000000)
        elif kind == 'encrypted':
            struct.pack_into('<H', content, central + 8, 1)
        else:
            struct.pack_into('<I', content, central + 16, 0)
    with pytest.raises(OfficeArchiveRejected):
        validate_office_archive(bytes(content), 'xlsx' if kind == 'wrong_format' else 'docx')
    if kind != 'wrong_format':
        assert FileSecurityScanner.scan_file('unsafe.docx', bytes(content))[0] is False


@asynccontextmanager
async def recorded_daemon(monkeypatch, response, *, delay=0, state=None):
    received = []
    completed = asyncio.Event()
    handlers = set()

    async def handle(reader, writer):
        handlers.add(asyncio.current_task())
        if state is not None:
            state['active'] = state.get('active', 0) + 1
            state['peak'] = max(state.get('peak', 0), state['active'])
        try:
            assert await reader.readexactly(10) == b'zINSTREAM\0'
            while True:
                size = struct.unpack('!I', await reader.readexactly(4))[0]
                if size == 0:
                    break
                assert size <= 65536
                received.append(await reader.readexactly(size))
            if delay:
                await asyncio.sleep(delay)
            for offset in range(0, len(response), 7):
                writer.write(response[offset:offset + 7])
                await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            if state is not None:
                state['active'] -= 1
            writer.close()
            try:
                await writer.wait_closed()
            except ConnectionError:
                pass
            completed.set()
            handlers.discard(asyncio.current_task())

    server = await asyncio.start_server(handle, '127.0.0.1', 0)
    monkeypatch.setattr(settings, 'CLAMAV_HOST', '127.0.0.1')
    monkeypatch.setattr(settings, 'CLAMAV_PORT', server.sockets[0].getsockname()[1])
    monkeypatch.setattr(settings, 'CLAMAV_TIMEOUT_SECONDS', 1)
    try:
        async with server:
            yield received
    finally:
        server.close()
        await server.wait_closed()
        await asyncio.wait_for(completed.wait(), 2)
        if handlers:
            await asyncio.wait_for(asyncio.gather(*handlers), 2)


@pytest.mark.asyncio
@pytest.mark.parametrize('response,status', [
    (b'stream: OK\0', 'CLEAN'), (b'stream: Recorded-Test FOUND\0', 'INFECTED'),
    (b'stream: Heuristics.Limits.Exceeded.MaxFileSize FOUND\0', 'LIMIT_EXCEEDED'),
    (b'stream: OK', 'ERROR'), (b'OK\0', 'ERROR'), (b'', 'ERROR'),
    (b'stream: OK\0stream: synthetic ERROR\0', 'ERROR'), (b'x' * 8193, 'ERROR'),
    (b'INSTREAM size limit exceeded\0', 'ERROR'),
])
async def test_actual_local_wire_scan_has_no_false_clean_reply(monkeypatch, response, status):
    content = b'synthetic-stream-' * 10000
    async with recorded_daemon(monkeypatch, response) as received:
        result = await scan_malware(content)
    assert b''.join(received) == content
    assert result.status == status
    assert result.sha256 == hashlib.sha256(content).hexdigest()


@pytest.mark.asyncio
async def test_unconfigured_scanner_never_connects_or_accepts_file(monkeypatch):
    monkeypatch.setattr(settings, 'CLAMAV_HOST', None)
    async def forbidden(*args, **kwargs):
        raise AssertionError('Unconfigured scanner must not connect')
    monkeypatch.setattr(asyncio, 'open_connection', forbidden)
    assert (await scan_malware(b'synthetic')).status == 'NOT_CONFIGURED'
    assert await FileSecurityScanner.virus_scan(b'synthetic') is False
    with pytest.raises(MalwareScannerUnavailable):
        await require_clean_scan(b'synthetic')


@pytest.mark.asyncio
async def test_deadline_and_positive_detection_cannot_be_accepted(monkeypatch):
    async with recorded_daemon(monkeypatch, b'stream: OK\0', delay=0.15):
        monkeypatch.setattr(settings, 'CLAMAV_TIMEOUT_SECONDS', 0.03)
        assert (await scan_malware(b'synthetic')).status == 'UNAVAILABLE'
    async with recorded_daemon(monkeypatch, b'stream: Recorded-Test FOUND\0'):
        with pytest.raises(MalwareDetectedError):
            await require_clean_scan(b'synthetic')


@pytest.mark.asyncio
async def test_actual_socket_work_is_bounded_while_allowing_concurrent_scans(monkeypatch):
    state = {}
    async with recorded_daemon(monkeypatch, b'stream: OK\0', delay=0.08, state=state):
        results = await asyncio.gather(*(scan_malware(b'Synthetic concurrent scan') for _ in range(8)))
    assert all(result.status == 'CLEAN' for result in results)
    assert 2 <= state['peak'] <= 4 and state['active'] == 0


@pytest.mark.asyncio
async def test_missing_or_invalid_parser_never_turns_binary_into_text():
    for parser, content in [(PDFParser(), b'%PDF-1.7\ninvalid PDF body'), (DOCXParser(), b'PK\x03\x04invalid')]:
        result = await parser.parse(content, 'invalid')
        assert result.full_text == '' and result.confidence == 0 and result.parse_errors
        with pytest.raises(DocumentParseError):
            validate_parsed_document(result)


@pytest.mark.parametrize('result', [
    ParsedDocument('text/plain', 0, ''),
    ParsedDocument('text/plain', 1, 'text', pages=[]),
    ParsedDocument('text/plain', 1, 'text', pages=[ParsedPage(1, 'text')], confidence=float('nan')),
    ParsedDocument('text/plain', 1, 'text', pages=[ParsedPage(1, 'text')], parse_errors=['partial parse']),
    ParsedDocument('text/plain', 1, '  ', pages=[ParsedPage(1, '')]),
])
def test_invalid_or_partial_parser_result_cannot_advance_pipeline(result):
    with pytest.raises(DocumentParseError):
        validate_parsed_document(result)


def test_scanned_page_can_enter_real_ocr_without_fabricated_text():
    validate_parsed_document(ParsedDocument('application/pdf', 1, '', pages=[ParsedPage(1, '')], confidence=0, requires_ocr=True))


@pytest.mark.asyncio
@pytest.mark.parametrize('filename,content,mime', [
    ('note.txt', b'text', 'application/pdf'), ('brochure.pdf', b'plain text', 'application/pdf'),
    ('note.txt', b'binary\x00bytes', 'text/plain'), ('note.txt', b'\xff\xfeinvalid', 'text/plain'),
    ('../note.txt', b'text', 'text/plain'), ('note.txt', b'', 'text/plain'),
])
async def test_wrong_mime_or_binary_text_rejected_before_any_scanner_connection(monkeypatch, filename, content, mime):
    async def forbidden(*args, **kwargs):
        raise AssertionError('Invalid upload must not reach scanner')
    monkeypatch.setattr(asyncio, 'open_connection', forbidden)
    with pytest.raises(ValueError):
        await validate_document_upload(filename, content, mime)


@pytest.mark.asyncio
@pytest.mark.parametrize('filename,content,mime,expected', [
    ('note.txt', b'Hi', 'text/plain; charset=utf-8', 'text/plain'),
    ('brochure.md', b'# Synthetic brochure', 'application/octet-stream', 'text/markdown'),
    ('brochure.html', b'<p>Synthetic brochure</p>', 'text/html', 'text/html'),
    ('prices.csv', b'name,price\nSynthetic,1000', 'application/csv', 'text/csv'),
])
async def test_supported_document_format_requires_actual_recorded_clean_scan(monkeypatch, filename, content, mime, expected):
    async with recorded_daemon(monkeypatch, b'stream: OK\0') as received:
        actual_mime, scan = await validate_document_upload(filename, content, mime)
    assert actual_mime == expected and scan.status == 'CLEAN'
    assert b''.join(received) == content and scan.sha256 == hashlib.sha256(content).hexdigest()


@pytest.mark.asyncio
@pytest.mark.parametrize('image_format,mime', [('PNG', 'image/png'), ('JPEG', 'image/jpeg'), ('TIFF', 'image/tiff')])
async def test_real_image_requests_ocr_without_claiming_extracted_text(image_format, mime):
    image = pytest.importorskip('PIL.Image')
    output = io.BytesIO()
    with image.new('RGB', (2, 2), 'white') as source:
        source.save(output, format=image_format)
    parser = get_parser(mime)
    assert isinstance(parser, ImageParser)
    result = await parser.parse(output.getvalue())
    validate_parsed_document(result)
    assert result.requires_ocr and result.full_text == '' and result.total_pages == 1
    assert result.mime_type == mime and result.confidence == 0


@pytest.mark.asyncio
async def test_multi_frame_and_oversized_image_metadata_cannot_claim_one_valid_page():
    image = pytest.importorskip('PIL.Image')
    output, large = io.BytesIO(), io.BytesIO()
    with image.new('RGB', (2, 2), 'white') as source:
        source.save(output, format='TIFF', save_all=True, append_images=[source.copy()])
        source.save(large, format='PNG')
    png = bytearray(large.getvalue())
    struct.pack_into('!II', png, 16, 30000, 1000)
    struct.pack_into('!I', png, 29, zlib.crc32(png[12:29]))
    for content in [output.getvalue(), bytes(png), b'\x89PNG\r\n\x1a\nnot an image']:
        result = await ImageParser().parse(content)
        assert result.parse_errors and result.total_pages == 0
        with pytest.raises(DocumentParseError):
            validate_parsed_document(result)
