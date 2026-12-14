"""Check a manifest-verified working-tree API build on owned local PG/Redis.

No hosted access, schema changes, login credentials or external providers.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/research/v6_runtime'))
from preview_api_runtime import OwnedPreviewApi

CASES = [
    ('liveness', 'GET', '/health/liveness', 200),
    ('readiness', 'GET', '/health/readiness', 200),
    ('docs_gate', 'GET', '/openapi.json', 503),
    ('registration_gate', 'POST', '/api/v1/auth/register', 503),
    ('trailing_alias_gate', 'GET', '/api/v1/recovery/queue/', 503),
    ('wrong_method_gate', 'POST', '/api/v1/recovery/queue', 503),
    ('legacy_execution_gate', 'POST', '/api/v1/leads/11111111-1111-4111-8111-111111111111/'
     'sales-actions/22222222-2222-4222-8222-222222222222/execute', 503),
    ('workspace_auth', 'GET', '/api/v1/recovery/workspaces', 401),
    ('queue_auth', 'GET', '/api/v1/recovery/queue', 401),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-label', required=True)
    parser.add_argument('--label', required=True)
    args = parser.parse_args()
    if not all(re.fullmatch('[A-Za-z0-9_-]+', v) for v in (args.label, args.build_label)):
        parser.error('Invalid evidence label')
    output = ROOT / 'docs/audit/v9-20261210' / (args.label + '.json')
    if output.exists():
        parser.error('Retain previous evidence; use a fresh label')
    evidence = ROOT / 'docs/launch/evidence'
    build = json.loads((evidence / (args.build_label + '.json')).read_text(encoding='utf-8'))
    manifest_path = (evidence / build['source_manifest']).resolve()
    if not manifest_path.is_relative_to(evidence.resolve()):
        raise RuntimeError('Source manifest must be inside the evidence directory')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))

    def matches():
        for name, digest in manifest.items():
            path = (ROOT / 'apps/api' / name).resolve()
            if (not path.is_relative_to((ROOT / 'apps/api').resolve()) or not path.is_file()
                    or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
                return False
        return bool(manifest)

    if not (build['successful'] and build['source_kind'] == 'WORKING_TREE'
            and build['working_source_unchanged_during_build'] and matches()):
        raise RuntimeError('Successful unchanged working-tree build and matching manifest required')
    record = {'status': 'RUNNING', 'started_utc': datetime.now(timezone.utc).isoformat(),
              'scope': 'Actual API default entrypoint; owned local synthetic PG/Redis; '
              'internal network; provider and schema-write gates retained; HTTP boundary smoke only',
              'build_label': args.build_label, 'image_id': build['image_id'],
              'source_files_verified': len(manifest), 'checks': [],
              'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    output.write_text(json.dumps(record, indent=2), encoding='utf-8')
    runtime = OwnedPreviewApi(build['image_id'])
    started = time.monotonic()
    try:
        runtime.start()
        record['startup_to_ready_seconds'] = round(time.monotonic() - started, 3)
        with httpx.Client(trust_env=False, timeout=10) as client:
            for name, method, path, expected in CASES:
                response = client.request(method, runtime.base_url + path)
                check = {'case': name, 'method': method, 'path': path, 'expected': expected,
                         'status': response.status_code, 'passed': response.status_code == expected
                         and 'no-store' in response.headers.get('cache-control', '')}
                if expected == 503:
                    check['error_code'] = response.json().get('detail', {}).get('code')
                    check['passed'] &= check['error_code'] == 'FEATURE_OUTSIDE_ACTIVE_SURFACE'
                record['checks'].append(check)
        record['status'] = 'PASS' if all(c['passed'] for c in record['checks']) else 'FAIL'
    except Exception as error:
        record.update(status='FAIL', error_type=type(error).__name__)
    finally:
        record['runtime_observations'] = runtime.observed
        try:
            record['cleanup'] = runtime.stop()
        except Exception as error:
            record['cleanup'] = {'successful': False, 'error_type': type(error).__name__}
        record['source_unchanged'] = matches()
        if not record['cleanup'].get('successful') or not record['source_unchanged']:
            record['status'] = 'FAIL'
        record['finished_utc'] = datetime.now(timezone.utc).isoformat()
        output.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps({k: record.get(k) for k in ('status', 'error_type', 'source_files_verified',
                     'startup_to_ready_seconds', 'source_unchanged', 'cleanup')}))
    return 0 if record['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
