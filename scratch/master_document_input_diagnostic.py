"""Execute actual pure upload/parser code without app settings or any service."""
import asyncio
import importlib.util
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]

def module(name, relative):
    spec = importlib.util.spec_from_file_location(name, root / relative)
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[name] = loaded
    spec.loader.exec_module(loaded)
    return loaded

security = module('master_actual_file_security', 'apps/api/app/modules/security/services/file_security.py')
parsers = module('master_actual_document_parsers', 'apps/api/app/modules/knowledge/providers/document_parser.py')

async def main():
    invalid_office = b'PK\x03\x04not a real Office archive'
    pdf = await parsers.PDFParser().parse(b'%PDF-1.7\ninvalid PDF body', 'invalid.pdf')
    result = {
        'invalid_docx_structural_result': security.FileSecurityScanner.scan_file('invalid.docx', invalid_office),
        'invalid_xlsx_structural_result': security.FileSecurityScanner.scan_file('invalid.xlsx', invalid_office),
        'antivirus_hook_result_without_scanner_call': security.FileSecurityScanner.virus_scan(b'synthetic bytes'),
        'invalid_pdf': {'pages': pdf.total_pages, 'text': pdf.full_text, 'confidence': pdf.confidence,
                        'requires_ocr': pdf.requires_ocr, 'parse_errors': pdf.parse_errors},
    }
    (root / 'scratch/master-document-input-diagnostic.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result))

asyncio.run(main())
