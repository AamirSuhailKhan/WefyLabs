"""Source evidence and builds must include new code without staging it."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[2]


def load_tool(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def source_tree(tmp_path, monkeypatch):
    source = tmp_path / 'source'
    source.mkdir()
    subprocess.run(['git', 'init', '-q'], cwd=source, check=True, capture_output=True)
    tracked = source / 'apps/api/app/tracked.py'
    tracked.parent.mkdir(parents=True)
    tracked.write_text('TRACKED = True\n', encoding='utf-8')
    (source / '.gitignore').write_text('.env*\n*.local.json\n', encoding='utf-8')
    subprocess.run(['git', 'add', '.gitignore', 'apps/api/app/tracked.py'], cwd=source, check=True, capture_output=True)
    subprocess.run(['git', '-c', 'user.name=Synthetic source test', '-c', 'user.email=synthetic@example.invalid',
                    '-c', 'commit.gpgsign=false', 'commit', '-qm', 'Synthetic fixture'], cwd=source, check=True, capture_output=True)
    monkeypatch.syspath_prepend(str(ROOT / 'scripts/launch'))
    import evidence_source
    monkeypatch.setattr(evidence_source, 'ROOT', source)
    return source, evidence_source


def write(source, name, content='SYNTHETIC = True\n'):
    path = source / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')
    return path


def test_identity_detects_untracked_application_migration_test_and_tool_changes(source_tree):
    source, identity = source_tree
    previous = identity.source_identity(source)['source_sha256']
    for name in ['apps/api/app/new_helper.py', 'apps/api/alembic/versions/new_revision.py',
                 'apps/api/tests/new_test.py', 'scripts/neon/new_tool.py',
                 'scripts/research/v6_runtime/new_harness.py']:
        write(source, name)
        current = identity.source_identity(source)['source_sha256']
        assert current != previous, f'New source was omitted from evidence identity: {name}'
        previous = current
    # Read-only discovery must leave the Git index unchanged.
    assert subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=source) == b''


def test_identity_never_hashes_ignored_environment_or_manifest_traversal(source_tree, tmp_path):
    source, identity = source_tree
    outside = tmp_path / 'outside.py'
    outside.write_text('PRIVATE_SYNTHETIC = 1', encoding='utf-8')
    write(source, '.v6-source-files.json', json.dumps(['../outside.py', 'apps/api/app/.env.private',
                                                      'apps/api/app/runtime.local.json']))
    before = identity.source_identity(source)['source_sha256']
    write(source, 'apps/api/app/.env.private', 'SYNTHETIC_PASSWORD=private-marker')
    write(source, 'apps/api/app/runtime.local.json', '{"synthetic_password":"private-marker"}')
    outside.write_text('PRIVATE_SYNTHETIC = 2', encoding='utf-8')
    assert identity.source_identity(source)['source_sha256'] == before


def test_frozen_runtime_contains_untracked_application_helpers(source_tree, tmp_path, monkeypatch):
    source, _ = source_tree
    # Minimum SDK fixture, no dependency installation, container or network.
    for name in ['apps/api/app/core/domain/currency_reference_2026_09_17.json',
                 'apps/api/requirements.txt', 'apps/api/requirements.lock.txt',
                 'apps/api/requirements-test.txt', 'apps/api/tests/conftest.py',
                 'apps/api/tests/__init__.py', 'apps/api/tests/test_master_sdk_lifecycle.py',
                 'apps/api/tests/test_google_adapter_contract.py',
                 'tests/audit/test_v6_model_transport.py', 'tests/audit/test_v6_model_attempts.py',
                 'scripts/launch/safe_runtime.py']:
        write(source, name)
    helper = write(source, 'apps/api/app/core/new_migration_helper.py')
    write(source, 'apps/api/app/.env.private', 'SYNTHETIC_PASSWORD=private-marker')
    harness = load_tool('untracked_runtime_snapshot_probe', 'scripts/research/v6_runtime/run_container_checks.py')
    monkeypatch.setattr(harness, 'ROOT', source)
    destination = tmp_path / 'snapshot'
    harness.freeze(destination)
    assert (destination / helper.relative_to(source)).read_bytes() == helper.read_bytes()
    assert not (destination / 'apps/api/app/.env.private').exists()


def test_working_build_context_includes_new_python_and_authenticates_bytes(source_tree, tmp_path, monkeypatch):
    source, _ = source_tree
    build = load_tool('untracked_build_snapshot_probe', 'scripts/research/v6_runtime/build_shipping_image.py')
    monkeypatch.setattr(build, 'ROOT', source)
    helper = write(source, 'apps/api/app/core/new_migration_helper.py')
    write(source, 'apps/api/alembic/versions/new_revision.py')
    write(source, 'apps/api/scripts/new_script.py')
    write(source, 'apps/api/app/.env.private', 'SYNTHETIC_PASSWORD=private-marker')
    write(source, 'apps/api/app/runtime.local.json', '{"synthetic_password":"private-marker"}')
    context = tmp_path / 'context'
    manifest = {'app/tracked.py': 'previous-synthetic-hash'}
    changed, added, total, discovered = build.overlay_working_tree(context, manifest)
    assert changed == ['app/tracked.py']
    assert 'app/core/new_migration_helper.py' in added
    assert 'alembic/versions/new_revision.py' in added
    assert 'scripts/new_script.py' in added
    assert manifest['app/core/new_migration_helper.py'] == hashlib.sha256(helper.read_bytes()).hexdigest()
    assert (context / 'app/core/new_migration_helper.py').read_bytes() == helper.read_bytes()
    assert total > 0 and helper.relative_to(source).as_posix() in discovered
    assert not any('.env' in name or name.endswith('.local.json') for name in manifest)


def test_working_build_context_rejects_path_escape(source_tree, tmp_path, monkeypatch):
    source, _ = source_tree
    build = load_tool('unsafe_build_snapshot_probe', 'scripts/research/v6_runtime/build_shipping_image.py')
    monkeypatch.setattr(build, 'ROOT', source)
    with pytest.raises(ValueError, match='Unsafe working source'):
        build.overlay_working_tree(tmp_path / 'context', {'../../../outside.py': 'untrusted'})
