"""Real installed Word parser must retain valid brochure and table content."""
import io

import docx
import pytest
from app.modules.knowledge.providers.document_parser import (
    DOCXParser,
    validate_parsed_document,
)
from app.modules.security.services.file_security import FileSecurityScanner


@pytest.mark.asyncio
async def test_actual_docx_roundtrip_retains_paragraph_and_table_facts():
    document = docx.Document()
    document.add_paragraph('Synthetic property brochure, supplied source text.')
    table = document.add_table(rows=2, cols=2)
    for cell, value in zip(table.rows[0].cells, ['Unit', 'Price (INR)']):
        cell.text = value
    for cell, value in zip(table.rows[1].cells, ['T17', '1234567']):
        cell.text = value
    output = io.BytesIO()
    document.save(output)
    content = output.getvalue()
    assert FileSecurityScanner.scan_file('brochure.docx', content) == (True, None)
    parsed = await DOCXParser().parse(content, 'brochure.docx')
    validate_parsed_document(parsed)
    assert 'Synthetic property brochure, supplied source text.' in parsed.full_text
    assert 'T17 | 1234567' in parsed.full_text
    assert parsed.tables[0]['headers'] == ['Unit', 'Price (INR)']
    assert parsed.tables[0]['rows'] == [['T17', '1234567']]
