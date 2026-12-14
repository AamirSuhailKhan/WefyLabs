"""Regression checks for isolated installs and Next standalone tracing."""
from pathlib import Path

import pytest


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / 'scripts/launch'))
    import run_web_checks
    return run_web_checks


@pytest.mark.parametrize('existing', ['node_modules', '.npmrc'])
def test_install_refuses_existing_dependencies_or_config(tmp_path, runner, existing):
    web = tmp_path / 'apps/web'
    web.mkdir(parents=True)
    (web / existing).touch()
    with pytest.raises(RuntimeError, match='clean web snapshot'):
        runner.install_locked_web(web, None)
    assert (web / existing).exists()


def test_install_uses_lock_and_isolated_config(tmp_path, runner, monkeypatch):
    web = tmp_path / 'apps/web'
    web.mkdir(parents=True)
    observed = []
    monkeypatch.setenv('NPM_TOKEN', 'synthetic')
    monkeypatch.setattr(runner.subprocess, 'run', lambda cmd, **kw: observed.append((cmd, kw)))
    runner.install_locked_web(web, None)
    [(cmd, kw)] = observed
    assert cmd[1:3] == ['ci', '--ignore-scripts']
    assert kw['check'] and kw['cwd'] == web
    assert 'NPM_TOKEN' not in kw['env']
    assert Path(kw['env']['NPM_CONFIG_USERCONFIG']).read_bytes() == b''


@pytest.mark.parametrize('location', ['.', 'apps/web'])
def test_trace_warning_fails_even_with_server_present(tmp_path, runner, location):
    bundle = tmp_path / '.next/standalone'
    server = bundle / 'apps/web/server.js'
    server.parent.mkdir(parents=True)
    server.touch()
    with pytest.raises(RuntimeError, match='Incomplete'):
        runner.verify_standalone(tmp_path, '')
    package = bundle / location / 'node_modules/next/package.json'
    package.parent.mkdir(parents=True)
    package.touch()
    runner.verify_standalone(tmp_path, '')
    with pytest.raises(RuntimeError, match='Incomplete'):
        runner.verify_standalone(tmp_path, 'Failed to copy traced files for page [Error: EPERM]')
