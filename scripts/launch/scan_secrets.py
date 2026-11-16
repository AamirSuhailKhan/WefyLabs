"""Scan tracked working files for credential shapes; never output matching text."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from evidence_source import source_identity

ROOT = Path(__file__).resolve().parents[2]
RULES = {
    'google_api_key_shape': re.compile(r'AIza[0-9A-Za-z_-]{35}'),
    'aws_access_key_shape': re.compile(r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'),
    'stripe_live_key_shape': re.compile(r'\b(?:sk|rk)_live_[A-Za-z0-9]{20,}\b'),
    'github_token_shape': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b'),
    'openai_key_shape': re.compile(r'\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{40,}\b'),
    'private_key_material': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----'),
}


def findings_for(path, content):
    """Only location/rule and a one-way identifier may leave this function."""
    findings = []
    for rule, pattern in RULES.items():
        for match in pattern.finditer(content):
            findings.append({'path': path, 'line': content.count('\n', 0, match.start()) + 1,
                'rule': rule, 'fingerprint_sha256': hashlib.sha256(match.group().encode()).hexdigest(),
                'status': 'REVIEW_REQUIRED', 'authenticity': 'NOT_CHECKED'})
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', default='security-secret-scan')
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum():
        parser.error('Invalid evidence label')
    paths = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().rstrip('\0').split('\0')
    findings, unreadable, binary, scanned, alternate_decoding = [], [], 0, 0, []
    for name in sorted(set(paths)):
        path = ROOT / name
        if not path.is_file():
            continue
        try:
            data = path.read_bytes()
            if data.startswith((b'\xff\xfe', b'\xfe\xff')):
                content = data.decode('utf-16')
                alternate_decoding.append({'path': name, 'encoding': 'utf-16'})
            elif b'\0' in data:
                binary += 1
                continue
            else:
                try:
                    content = data.decode('utf-8')
                except UnicodeDecodeError:
                    # Credential rules are ASCII. Latin-1 preserves every such byte
                    # in legacy text without dropping or replacing possible keys.
                    content = data.decode('latin-1')
                    alternate_decoding.append({'path': name, 'encoding': 'latin-1-byte-preserving'})
        except (OSError, UnicodeError) as exc:
            unreadable.append({'path': name, 'error_type': type(exc).__name__})
            continue
        scanned += 1
        findings.extend(findings_for(name, content))
    result = dict(source_identity(), scope='Tracked working files only; no git history, ignored files, remote or credential validation',
        files_scanned=scanned, binary_files_skipped=binary, alternate_decoding=alternate_decoding,
        unreadable=unreadable, findings=findings,
        successful=not findings and not unreadable)
    destination = ROOT / 'docs/launch/evidence' / f'{args.label}.json'
    destination.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps({'files_scanned': scanned, 'credential_shape_findings': len(findings),
        'unreadable_files': len(unreadable), 'successful': result['successful'], 'evidence': str(destination.relative_to(ROOT))}))
    return 0 if result['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
