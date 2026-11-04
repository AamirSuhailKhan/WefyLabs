"""Bounded OOXML validation before an Office library decompresses the package."""
import io
import stat
import struct
import zipfile
import zlib
from pathlib import PurePosixPath
from xml.parsers import expat

MAX_ARCHIVE_INPUT_BYTES = 25 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 1000
MAX_ARCHIVE_EXPANDED_BYTES = 50 * 1024 * 1024
MAX_ARCHIVE_ENTRY_BYTES = 16 * 1024 * 1024
MAX_XML_BYTES = 8 * 1024 * 1024


class OfficeArchiveRejected(ValueError):
    pass


def _directory_bounds(content):
    end = content.rfind(b'PK\x05\x06', max(0, len(content) - 65557))
    if end < 0 or len(content) - end < 22:
        raise OfficeArchiveRejected('Invalid Office archive directory.')
    _, disk, central_disk, disk_count, count, size, offset, comment = struct.unpack_from('<4s4H2IH', content, end)
    if (disk or central_disk or disk_count != count or not 0 < count <= MAX_ARCHIVE_ENTRIES
            or size > 2 * 1024 * 1024 or offset + size > end or end + 22 + comment != len(content)):
        raise OfficeArchiveRejected('Office archive directory exceeds supported limits.')
    # Bound metadata allocation before ZipFile constructs ZipInfo objects. Do
    # not trust the EOCD entry count when walking the actual central directory.
    position, entries = offset, 0
    while position < offset + size:
        if position + 46 > offset + size or content[position:position + 4] != b'PK\x01\x02':
            raise OfficeArchiveRejected('Invalid Office archive directory.')
        name, extra, note = struct.unpack_from('<3H', content, position + 28)
        position += 46 + name + extra + note
        entries += 1
        if entries > MAX_ARCHIVE_ENTRIES or position > offset + size:
            raise OfficeArchiveRejected('Office archive has too many entries.')
    if entries != count:
        raise OfficeArchiveRejected('Office archive directory count is inconsistent.')


def _xml_parser(main_part, expected_type, state):
    parser = expat.ParserCreate(namespace_separator='}')
    depth, nodes = 0, 0

    def reject(*args):
        raise OfficeArchiveRejected('Office XML declarations and entities are prohibited.')

    def start(name, attributes):
        nonlocal depth, nodes
        depth += 1
        nodes += 1
        if depth > 128 or nodes > 200000:
            raise OfficeArchiveRejected('Office XML exceeds supported complexity.')
        content_type = attributes.get('ContentType', '')
        if 'macroenabled' in content_type.lower():
            raise OfficeArchiveRejected('Macro-enabled Office documents are prohibited.')
        if (name == 'http://schemas.openxmlformats.org/package/2006/content-types}Override'
                and attributes.get('PartName') == '/' + main_part and content_type == expected_type):
            state['main_type'] = True

    def end(name):
        nonlocal depth
        depth -= 1

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.StartDoctypeDeclHandler = reject
    parser.EntityDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    return parser


def validate_office_archive(content: bytes, extension: str) -> None:
    """Reject malformed, encrypted, oversized, macro or entity-bearing OOXML.

    No archive members are extracted. All member reads have fixed-size chunks,
    total/entry expansion limits and CRC verification before parser invocation.
    This validates structure and resource policy; it is not an antivirus scan.
    """
    if extension not in {'docx', 'xlsx'} or len(content) > MAX_ARCHIVE_INPUT_BYTES:
        raise OfficeArchiveRejected('Unsupported Office archive.')
    main_part, expected_type = {
        'docx': ('word/document.xml', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'),
        'xlsx': ('xl/workbook.xml', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml'),
    }[extension]
    try:
        _directory_bounds(content)
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names, total = set(), 0
            state = {'main_type': False}
            for info in archive.infolist():
                path = PurePosixPath(info.filename)
                canonical = info.filename.casefold()
                if (canonical in names or path.is_absolute() or '..' in path.parts or '\\' in info.orig_filename
                        or ':' in info.filename or '\x00' in info.orig_filename or stat.S_ISLNK(info.external_attr >> 16)):
                    raise OfficeArchiveRejected('Unsafe or duplicate Office archive member.')
                names.add(canonical)
                if canonical.endswith('vbaproject.bin'):
                    raise OfficeArchiveRejected('Macro-enabled Office documents are prohibited.')
                if info.flag_bits & 1 or info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
                    raise OfficeArchiveRejected('Encrypted or unsupported Office archive member.')
                is_xml = canonical.endswith(('.xml', '.rels'))
                limit = MAX_XML_BYTES if is_xml else MAX_ARCHIVE_ENTRY_BYTES
                total += info.file_size
                if (info.file_size > limit or total > MAX_ARCHIVE_EXPANDED_BYTES
                        or info.file_size > max(1, info.compress_size) * 200):
                    raise OfficeArchiveRejected('Office archive expansion exceeds supported limits.')
                parser = _xml_parser(main_part, expected_type, state if info.filename == '[Content_Types].xml' else {}) if is_xml else None
                read_size = 0
                with archive.open(info) as member:
                    while chunk := member.read(65536):
                        read_size += len(chunk)
                        if read_size > limit:
                            raise OfficeArchiveRejected('Office archive member exceeds supported limits.')
                        if parser:
                            parser.Parse(chunk, False)
                if read_size != info.file_size:
                    raise OfficeArchiveRejected('Office archive member size is inconsistent.')
                if parser:
                    parser.Parse(b'', True)
            if not {'[Content_Types].xml', '_rels/.rels', main_part}.issubset(set(archive.namelist())) or not state['main_type']:
                raise OfficeArchiveRejected('Office archive does not match the stated document type.')
    except OfficeArchiveRejected:
        raise
    except (zipfile.BadZipFile, expat.ExpatError, OSError, RuntimeError, EOFError, ValueError, zlib.error) as error:
        raise OfficeArchiveRejected('Malformed Office archive.') from error
