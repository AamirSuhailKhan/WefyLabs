"""Read-only Recovery Blueprint policy and pinned public Draft2020-12 validation."""
import argparse
from copy import deepcopy
import hashlib
from importlib.metadata import version
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
import yaml

ROOT = Path(__file__).resolve().parents[3]
SCHEMA_URL = 'https://render.com/schema/render.yaml.json'
SCHEMA_SHA = 'cd87c5fb74d74772a590c0c540acf9d5d80f541c676d945b876bed61e92a25dc'
MANUAL_KEYS = {'DATABASE_URL', 'REDIS_URL', 'SECRET_KEY', 'SUPABASE_JWT_SECRET',
               'CORS_ORIGINS', 'FRONTEND_URL', 'TRUSTED_PROXY_IPS'}
LITERALS = {'PYTHON_VERSION': '3.11.18', 'ENV': 'production',
            'APPLICATION_PROFILE': 'recovery_preview',
            'LIVE_EXTERNAL_ACTIONS_ENABLED': 'false',
            'AUTO_CREATE_SCHEMA_ON_STARTUP': 'false',
            'RUN_MIGRATIONS_ON_STARTUP': 'false', 'WORKERS': '1',
            'DATABASE_POOL_SIZE': '3', 'DATABASE_MAX_OVERFLOW': '2'}


class UniqueKeyLoader(yaml.SafeLoader):
    """Reject key shadowing instead of silently accepting the last value."""


def mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if key in result:
            raise ValueError('Duplicate YAML mapping key')
        result[key] = loader.construct_object(value_node)
    return result


UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)


def policy_checks(data):
    services = data.get('services', [])
    candidates = [item for item in services
                  if item.get('type') == 'web' and item.get('name') == 'wefylabs-api']
    api = candidates[0] if len(candidates) == 1 else {}
    entries = api.get('envVars', [])
    keys = [item.get('key') for item in entries]
    variables = {item.get('key'): item for item in entries if 'key' in item}
    literal = lambda name: variables.get(name) == {'key': name, 'value': LITERALS[name]}
    return {
        'only_supported_api_service': len(services) == 1 and len(candidates) == 1,
        'no_background_or_scheduled_resources': all(item.get('type') == 'web' for item in services),
        'no_implicit_groups_or_nested_resources': set(data) == {'services'}
            and all('fromGroup' not in item for item in entries),
        'no_extra_startup_commands': not any(api.get(name) for name in
            ['preDeployCommand', 'initialDeployHook', 'dockerCommand']),
        'explicit_deployed_preview': literal('ENV') and literal('APPLICATION_PROFILE'),
        'external_actions_disabled': literal('LIVE_EXTERNAL_ACTIONS_ENABLED'),
        'startup_schema_creation_disabled': literal('AUTO_CREATE_SCHEMA_ON_STARTUP'),
        'startup_migrations_disabled': literal('RUN_MIGRATIONS_ON_STARTUP'),
        'reviewed_runtime_and_build': api.get('runtime') == 'python'
            and api.get('rootDir') == 'apps/api'
            and api.get('buildCommand') == 'pip install -r requirements.lock.txt'
            and literal('PYTHON_VERSION'),
        'reviewed_entrypoint': api.get('startCommand') == './entrypoint.sh',
        'readiness_path': api.get('healthCheckPath') == '/health/readiness',
        'automatic_deploy_disabled': api.get('autoDeployTrigger') == 'off' and 'autoDeploy' not in api,
        'manual_inputs_no_implicit_key_generation': all(variables.get(name) ==
            {'key': name, 'sync': False} for name in MANUAL_KEYS),
        'only_reviewed_unique_environment_keys': len(keys) == len(set(keys))
            and set(keys) == MANUAL_KEYS | set(LITERALS),
        'bounded_declared_process_and_pool_counts': api.get('numInstances') == 1
            and all(literal(name) for name in ['WORKERS', 'DATABASE_POOL_SIZE', 'DATABASE_MAX_OVERFLOW']),
    }


def schema_errors(validator, data):
    return [{'path': list(error.absolute_path), 'validator': error.validator}
            for error in validator.iter_errors(data)]


def negative_cases(data, validator):
    cases = []

    def check(name, change):
        mutated = deepcopy(data)
        change(mutated)
        cases.append({'case': name, 'rejected': bool(schema_errors(validator, mutated))
                      or not all(policy_checks(mutated).values())})

    def env_value(name, value):
        def change(document):
            next(item for item in document['services'][0]['envVars']
                 if item['key'] == name)['value'] = value
        return change

    check('worker_added', lambda d: d['services'].append({'type': 'worker', 'name': 'unreviewed'}))
    for case, key, value in [
        ('live_actions', 'LIVE_EXTERNAL_ACTIONS_ENABLED', 'true'),
        ('broad_profile', 'APPLICATION_PROFILE', 'legacy_development'),
        ('implicit_schema', 'AUTO_CREATE_SCHEMA_ON_STARTUP', 'true'),
        ('actual_entrypoint_migration_flag', 'RUN_MIGRATIONS_ON_STARTUP', 'true')]:
        check(case, env_value(key, value))
    check('obsolete_flag_cannot_replace_actual_flag', lambda d: next(item for item in
        d['services'][0]['envVars'] if item['key'] == 'RUN_MIGRATIONS_ON_STARTUP')
        .update(key='ENABLE_STARTUP_MIGRATIONS'))
    check('generated_signing_key', lambda d: next(item for item in d['services'][0]['envVars']
        if item['key'] == 'SECRET_KEY').update(generateValue=True))
    check('duplicate_environment_key', lambda d: d['services'][0]['envVars'].append(
        {'key': 'APPLICATION_PROFILE', 'value': 'legacy_development'}))
    check('vendor_key_added', lambda d: d['services'][0]['envVars'].append(
        {'key': 'OPENAI_API_KEY', 'sync': False}))
    check('inherited_environment_group', lambda d: d['services'][0]['envVars'].append(
        {'fromGroup': 'unreviewed'}))
    check('nested_resources', lambda d: d.update(ungrouped={'services': [{'type': 'worker', 'name': 'hidden'}]}))
    check('predeploy_ddl', lambda d: d['services'][0].update(preDeployCommand='alembic upgrade head'))
    check('automatic_deploy', lambda d: d['services'][0].update(autoDeployTrigger='commit'))
    check('entrypoint_bypass', lambda d: d['services'][0].update(startCommand='uvicorn app.main:app'))
    check('schema_invalid_runtime', lambda d: d['services'][0].update(runtime='invalid-runtime'))
    try:
        yaml.load('services: []\nservices: []\n', Loader=UniqueKeyLoader)
    except ValueError:
        rejected = True
    else:
        rejected = False
    cases.append({'case': 'duplicate_yaml_mapping', 'rejected': rejected})
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    parser.add_argument('--schema', type=Path, required=True)
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum():
        parser.error('Invalid label')
    output = ROOT / 'docs/launch/evidence' / (args.label + '.json')
    if output.exists():
        parser.error('Retain prior evidence; use a fresh label')
    raw = (ROOT / 'render.yaml').read_bytes()
    schema_raw = args.schema.read_bytes()
    if hashlib.sha256(schema_raw).hexdigest() != SCHEMA_SHA:
        parser.error('Public schema digest differs from reviewed bytes')
    schema = json.loads(schema_raw)

    def local_references_only(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in {'$ref', '$dynamicRef'} and not value.startswith('#'):
                    raise ValueError('External schema reference refused')
                local_references_only(value)
        elif isinstance(node, list):
            for value in node:
                local_references_only(value)

    local_references_only(schema)
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    data = yaml.load(raw.decode('utf-8'), Loader=UniqueKeyLoader)
    errors = schema_errors(validator, data)
    checks = policy_checks(data)
    negatives = negative_cases(data, validator)
    unchanged = (ROOT / 'render.yaml').read_bytes() == raw
    result = {'successful': not errors and all(checks.values())
              and all(item['rejected'] for item in negatives) and unchanged,
              'checks': checks, 'schema_errors': errors, 'negative_cases': negatives,
              'source_file': 'render.yaml', 'source_sha256': hashlib.sha256(raw).hexdigest(),
              'source_unchanged': unchanged,
              'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'public_schema_url': SCHEMA_URL, 'schema_sha256': SCHEMA_SHA,
              'schema_draft': schema.get('$schema'), 'schema_meta_valid': True,
              'schema_references_local_only': True,
              'dependencies': {name: version(name) for name in
                  ['jsonschema', 'PyYAML', 'referencing', 'jsonschema-specifications', 'attrs', 'rpds-py']},
              'service_types': [item.get('type') for item in data.get('services', [])],
              'scope': 'Local YAML, pinned public Draft2020-12 schema and policy/negative checks only. '
                  'No Render authenticated API, plan, deployment, resource change, native runtime, '
                  'database readiness, secrets validation or release acceptance.'}
    output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'successful': result['successful'], 'failed_checks':
        [name for name, ok in checks.items() if not ok], 'schema_errors': len(errors),
        'negative_cases': len(negatives), 'evidence': output.name}))
    return 0 if result['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
