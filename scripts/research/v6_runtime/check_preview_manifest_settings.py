"""Check actual settings using local Blueprint literals and synthetic manual inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/launch'))
from safe_runtime import clean_environment


CHILD = r'''
import json, sys, logging
sys.path.insert(0, sys.argv[1])
from safe_runtime import install_guard
install_guard()
logging.disable(logging.CRITICAL)
from pydantic import ValidationError
from app.common.config.validated_settings import EnterpriseSettings
try:
    settings = EnterpriseSettings(_env_file=None)
except ValidationError:
    print(json.dumps({'accepted': False}))
else:
    print(json.dumps({'accepted': True, 'profile': settings.APPLICATION_PROFILE,
                      'live': settings.LIVE_EXTERNAL_ACTIONS_ENABLED,
                      'startup_schema': settings.AUTO_CREATE_SCHEMA_ON_STARTUP}))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum():
        parser.error('Invalid label')
    output = ROOT / 'docs/launch/evidence' / (args.label + '.json')
    if output.exists():
        parser.error('Use a fresh evidence label')
    paths = ['render.yaml', 'apps/api/app/common/config/validated_settings.py',
             'apps/api/app/infrastructure/security/recovery_profile.py', 'apps/api/entrypoint.sh',
             'scripts/launch/safe_runtime.py', 'scripts/research/v6_runtime/check_preview_manifest_settings.py']
    hashes = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in paths}
    data = yaml.safe_load((ROOT / 'render.yaml').read_text(encoding='utf-8'))
    values = {item['key']: item['value'] for item in data['services'][0]['envVars'] if 'value' in item}
    values.update(DATABASE_URL='postgresql+asyncpg://synthetic:synthetic@127.0.0.1:1/synthetic',
                  REDIS_URL='redis://127.0.0.1:1/0', SECRET_KEY='v6-synthetic-manifest-key-not-a-real-secret',
                  SUPABASE_JWT_SECRET='v6-synthetic-manifest-jwt-not-a-real-secret',
                  FRONTEND_URL='https://synthetic.example.invalid',
                  CORS_ORIGINS='https://synthetic.example.invalid', TRUSTED_PROXY_IPS='127.0.0.1')
    cases = [('exact_literals_synthetic_manual_inputs', {}, True),
             ('broad_deployed_profile', {'APPLICATION_PROFILE': 'legacy_development'}, False),
             ('live_actions', {'LIVE_EXTERNAL_ACTIONS_ENABLED': 'true'}, False),
             ('implicit_startup_schema', {'AUTO_CREATE_SCHEMA_ON_STARTUP': 'true'}, False),
             ('short_signing_key', {'SECRET_KEY': 'short'}, False),
             ('short_jwt_key', {'SUPABASE_JWT_SECRET': 'short'}, False),
             ('sqlite_database', {'DATABASE_URL': 'sqlite+aiosqlite:///:memory:'}, False)]
    results = []
    for name, changes, accepted in cases:
        process = subprocess.run([sys.executable, '-c', CHILD, str(ROOT / 'scripts/launch')],
                                 cwd=ROOT / 'apps/api',
                                 env=clean_environment() | (values | changes), capture_output=True, text=True,
                                 encoding='utf-8', timeout=30)
        result = json.loads(process.stdout) if process.returncode == 0 else {}
        valid = result.get('accepted') is accepted
        if accepted:
            valid = valid and result == {'accepted': True, 'profile': 'recovery_preview',
                                        'live': False, 'startup_schema': False}
        results.append({'case': name, 'exit_code': process.returncode,
                        'expected_accepted': accepted, 'successful': process.returncode == 0 and valid})
    unchanged = all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
                    for name, digest in hashes.items())
    result = {'successful': all(item['successful'] for item in results) and unchanged,
              'cases': results, 'source_hashes': hashes, 'source_unchanged': unchanged,
              'scope': 'Fresh host Python actual EnterpriseSettings environment-source loading with '
                  'Blueprint literals and explicit synthetic manual inputs; no constructor field overrides; '
                  'dotenv loading disabled, external Python network guard. '
                  'No secret or endpoint validation, server, native build, Render API/deployment, '
                  'database readiness or entrypoint execution. Shell migration flag separately '
                  'checked by Blueprint policy; not a settings model field.'}
    output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'successful': result['successful'], 'cases': len(results), 'evidence': output.name}))
    return 0 if result['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
