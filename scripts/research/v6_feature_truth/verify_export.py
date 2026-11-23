"""Read-only OpenXML verification of the actual exported V6 workbook.

Does not author spreadsheets or claim native Excel rendering/calculation proof.
"""
import hashlib
import json
import posixpath
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'outputs/wefylabs-v6-20261123-51cb9a8'
MAIN = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
REL = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'


def main():
    file = OUT / 'feature_truth.xlsx'
    catalog = json.loads((ROOT / 'docs/launch/research/feature_catalog.json').read_text(encoding='utf-8'))
    errors = []
    with zipfile.ZipFile(file) as archive:
        names = set(archive.namelist())
        strings = []
        if 'xl/sharedStrings.xml' in names:
            strings = [''.join(t.text or '' for t in item.iter(MAIN+'t'))
                       for item in ET.fromstring(archive.read('xl/sharedStrings.xml'))]
        rels = {r.get('Id'): r.get('Target') for r in
                ET.fromstring(archive.read('xl/_rels/workbook.xml.rels'))}
        sheets = {}
        for sheet in ET.fromstring(archive.read('xl/workbook.xml')).iter(MAIN+'sheet'):
            target = rels[sheet.get(REL+'id')]
            location = target.lstrip('/') if target.startswith('/') else posixpath.normpath('xl/'+target)
            xml = ET.fromstring(archive.read(location))
            cells = {}
            for cell in xml.iter(MAIN+'c'):
                value = cell.find(MAIN+'v')
                if cell.get('t') == 's':
                    value = strings[int(value.text)] if value is not None else None
                elif cell.get('t') == 'inlineStr':
                    value = ''.join(t.text or '' for t in cell.iter(MAIN+'t'))
                else:
                    value = value.text if value is not None else None
                cells[cell.get('r')] = (value, cell.get('t'), cell.find(MAIN+'f'))
                if cell.get('t') == 'e':
                    errors.append((sheet.get('name'), cell.get('r'), value))
            sheets[sheet.get('name')] = dict(xml=xml, cells=cells)
        assert set(sheets) == {'Summary', 'Features', 'Competitors', 'Countries', 'Directory'}
        assert not errors, errors
        feature = sheets['Features']['cells']
        ids = [feature[f'A{row}'][0] for row in range(7,129)]
        assert ids == [row['id'] for row in catalog['features']]
        assert all(feature.get(f'W{row}', (None,))[0] in (None,'') for row in range(7,129))
        summary = sheets['Summary']['cells']
        for cell, expected in {'B15':122,'B16':122,'B17':0,'B18':0,'B19':0,'E18':33,'E19':25,'H21':248}.items():
            assert summary[cell][2] is not None, (cell,'missing formula')
            assert float(summary[cell][0]) == expected, (cell,summary[cell][0],expected)
        validations = list(sheets['Features']['xml'].iter(MAIN+'dataValidation'))
        assert any(row.get('sqref') == 'W7:W128' for row in validations), 'Review validation missing'
        panes = {}
        for name in ['Features','Competitors','Countries','Directory']:
            pane = sheets[name]['xml'].find('.//'+MAIN+'pane')
            assert pane is not None and float(pane.get('ySplit','0')) == 6 and float(pane.get('xSplit','0')) == 2, (name,ET.tostring(pane) if pane is not None else None)
            panes[name] = pane.attrib
        directory = sheets['Directory']['cells']
        codes = [directory[f'D{row}'][:2] for row in range(7,255)]
        assert all(len(value) == 3 and value.isdigit() and typ in {'s','inlineStr','str'} for value,typ in codes)
        assert any(value == '004' for value,typ in codes)
        for name in ['Features','Competitors','Countries','Directory']:
            cells = sheets[name]['cells']
            date_col = {'Features':'V','Competitors':'AD','Countries':'W','Directory':'O'}[name]
            assert cells[date_col+'7'][1] not in {'s','inlineStr'}, (name,'date stored as text')
        table_files = sorted(n for n in names if n.startswith('xl/tables/table') and n.endswith('.xml'))
        tables = [ET.fromstring(archive.read(n)) for n in table_files]
        assert len(tables) == 4
        assert {t.get('ref') for t in tables} == {'A6:AB128','A6:AE39','A6:W31','A6:O254'}
        assert all(t.find(MAIN+'autoFilter') is not None for t in tables)
        assert not any('vbaProject' in n or 'externalLinks/' in n for n in names)
    result = dict(successful=True, file=str(file.relative_to(ROOT)).replace('\\','/'),
        bytes=file.stat().st_size, sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
        checks=['5 sheets','122 source-bound feature IDs','122 blank validated review inputs',
                'formula presence and cached count values','0 error-typed cells','4 bounded filter tables',
                'row/column freeze panes','numeric typed dates','248 text M49 codes preserve zeros','no macros or external workbook links'],
        source_sha256=catalog['source_sha256'], native_excel_acceptance=False, panes=panes)
    (OUT/'export-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k != 'panes'}))


if __name__ == '__main__':
    main()
