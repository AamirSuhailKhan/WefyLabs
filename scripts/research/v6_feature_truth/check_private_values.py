"""Compare staged public bytes and exported XML with private local runtime values.

Print counts only. This is not credential authenticity, git history or a universal
PII/secret scan. The tracked credential-shape scanner is a separate check.
"""
import html
import json
import subprocess
import zipfile
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[3]


def private_values():
    values = set()

    def collect(value, key=''):
        if isinstance(value, dict):
            for nested_key, nested_value in value.items():
                collect(nested_value, nested_key)
        elif isinstance(value, str):
            if any(part in key.lower() for part in ['token','password','secret']) and len(value) >= 8:
                values.add(value.encode())
            if 'url' in key.lower():
                password = urlsplit(value).password
                if password and len(password) >= 8:
                    values.add(unquote(password).encode())

    for path in (ROOT/'docs/launch').glob('*runtime.local.json'):
        collect(json.loads(path.read_text(encoding='utf-8')))
    if not values:
        raise RuntimeError('No private runtime comparison values found; do not report a passing comparison')
    return values


def main():
    values = private_values()
    names = subprocess.check_output(['git','diff','--cached','--name-only','--diff-filter=ACMRT','-z'],cwd=ROOT).decode().rstrip('\0').split('\0')
    names = [name for name in names if name]
    matches = xml_members = 0
    for name in names:
        data = subprocess.check_output(['git','show',':'+name],cwd=ROOT)
        chunks = [data]
        if name.endswith('.xlsx'):
            with zipfile.ZipFile(BytesIO(data)) as archive:
                if sum(item.file_size for item in archive.infolist()) > 100*1024*1024:
                    raise RuntimeError('Export exceeds comparison bound')
                for member in archive.namelist():
                    if member.endswith(('.xml','.rels')):
                        raw = archive.read(member)
                        chunks.extend([raw,html.unescape(raw.decode('utf-8')).encode()])
                        xml_members += 1
        matches += sum(value in chunk for value in values for chunk in chunks)
    result = dict(staged_files=len(names),exported_xml_members=xml_members,private_value_matches=matches,
        successful=matches==0,scope='Staged bytes and unescaped XLSX XML vs selected ignored local runtime secret/token/password values only')
    print(json.dumps(result))
    if matches:
        raise SystemExit(1)


if __name__=='__main__':
    main()
