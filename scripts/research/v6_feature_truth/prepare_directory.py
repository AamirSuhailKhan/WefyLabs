"""Prepare a provisional UN M49 country/area directory, never launch policy.

Only public statistical identifiers are imported. Fetch is explicit, bounded and
fixed to the reviewed official URL; cached source is retained for reproducibility.
M49 coverage is not asserted to equal the complete ISO3166-1 registry.
"""
import argparse
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'docs/launch/research'
URL = 'https://unstats.un.org/unsd/methodology/m49/overview/'
SOURCE = ROOT / 'outputs/wefylabs-v6-20261123-51cb9a8/source-cache/un_m49_overview_20261123.html'


class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.table = self.row = self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            if self.table is not None:
                raise ValueError('Nested tables are unsupported')
            self.table = []
        elif tag == 'tr' and self.table is not None:
            self.row = []
        elif tag in {'td', 'th'} and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {'td', 'th'} and self.cell is not None:
            self.row.append(re.sub(r'\s+', ' ', ''.join(self.cell)).strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            if self.row:
                self.table.append(self.row)
            self.row = None
        elif tag == 'table' and self.table is not None:
            self.tables.append(self.table)
            self.table = None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true')
    args = parser.parse_args()
    if args.fetch:
        if SOURCE.exists():
            raise RuntimeError('Pinned source already exists; do not silently replace it')
        request = Request(URL, headers={'User-Agent': 'WEFYLABS-Local-Research/1.0'})
        with urlopen(request, timeout=25) as response:
            if response.geturl() != URL:
                raise RuntimeError('Unexpected source redirect')
            raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise RuntimeError('Source exceeds2MiB bound')
        SOURCE.parent.mkdir(parents=True, exist_ok=True)
        SOURCE.write_bytes(raw)
    raw = SOURCE.read_bytes()
    tables = Tables()
    tables.feed(raw.decode('utf-8-sig'))
    candidates = [table for table in tables.tables if len(table) > 1 and
                  all(label in table[0] for label in ['Country or Area', 'M49 Code', 'ISO-alpha2 Code', 'ISO-alpha3 Code'])
                  and table[1][table[0].index('Global Name')] == 'World']
    if len(candidates) != 1:
        raise RuntimeError('Expected exactly one English identifier table')
    source_rows = candidates[0]
    header = source_rows[0]
    fields = {key: header.index(key) for key in ['Country or Area', 'M49 Code', 'ISO-alpha2 Code', 'ISO-alpha3 Code', 'Region Name']}
    selected = {r['iso'] for r in json.loads((OUT / 'market_sources.json').read_text(encoding='utf-8'))['countries']}
    records = []
    for cells in source_rows[1:]:
        if len(cells) != len(header):
            raise RuntimeError('Source row does not match header')
        row = {key: cells[index] for key, index in fields.items()}
        if not re.fullmatch('[A-Z]{2}', row['ISO-alpha2 Code']) or not re.fullmatch('[A-Z]{3}', row['ISO-alpha3 Code']) or not re.fullmatch('[0-9]{3}', row['M49 Code']):
            raise RuntimeError('Malformed country/area identifier')
        records.append(dict(iso2=row['ISO-alpha2 Code'], iso3=row['ISO-alpha3 Code'],
            m49=row['M49 Code'], country_area=row['Country or Area'], region=row['Region Name'],
            tier='SELECTED_PARTIAL_RESEARCH' if row['ISO-alpha2 Code'] in selected else 'DIRECTORY_ONLY',
            local_workflow='UNKNOWN', eligible_firms='UNKNOWN', validated_wtp='UNKNOWN',
            legal_contact_policy='UNKNOWN', source_provider_payment_rights='UNKNOWN', launch='BLOCKED',
            source_url=URL, access_date='2026-11-23',
            limit='Statistical identifier only; no availability, legal, territorial, market-size or customer claim.'))
    if not 240 <= len(records) <= 260 or len({r['iso2'] for r in records}) != len(records):
        raise RuntimeError('Unexpected directory population or duplicate identifiers')
    if not selected.issubset({r['iso2'] for r in records}):
        raise RuntimeError('Selected-country join is incomplete')
    records.sort(key=lambda r: r['country_area'].casefold())
    result = dict(source_url=URL, retrieved='2026-11-23', source_sha256=hashlib.sha256(raw).hexdigest(),
        source_bytes=len(raw), record_count=len(records), selected_partial_count=len(selected),
        scope='UN M49 countries/areas with displayed ISO codes. Complete ISO3166-1 coverage not established; no decision-grade market claim.',
        records=records)
    (OUT / 'country_area_directory.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({key:result[key] for key in ['source_sha256','source_bytes','record_count','selected_partial_count','scope']}))


if __name__ == '__main__':
    main()
