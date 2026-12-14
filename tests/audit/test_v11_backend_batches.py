"""The bounded runner must account for every discovered test exactly once."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    'batch_probe', ROOT / 'scripts/research/v6_runtime/run_container_checks.py'
)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
BENCH = 'tests/test_performance_load.py'
NODES = [BENCH+'::speed', 'tests/a.py::one', 'tests/a.py::two', 'tests/b.py::three']


def test_batches_keep_modules_and_isolate_benchmark():
    assert probe.batch_files(NODES, 2) == [[BENCH], ['tests/a.py'], ['tests/b.py']]
    with pytest.raises(ValueError):
        probe.batch_files(NODES[1:], 2)
    with pytest.raises(ValueError):
        probe.batch_files(NODES, 3)


@pytest.mark.parametrize('fault', [None, 'duplicate', 'missing', 'wrong_id', 'pytest_failure'])
def test_aggregate_checks_ids_and_exit_codes(monkeypatch, tmp_path, fault):
    monkeypatch.setattr(probe, 'Path', lambda p: tmp_path / Path(p).name)

    def run(cmd, **kw):
        if '--collect-only' in cmd:
            (tmp_path/'collected.json').write_text(json.dumps(NODES))
            return SimpleNamespace(returncode=0)
        ids = [node for node in NODES if node.split('::')[0] in cmd]
        if 'tests/b.py' in cmd:
            if fault == 'duplicate':
                ids += ids
            elif fault == 'missing':
                ids.clear()
            elif fault == 'wrong_id':
                ids[0] = 'tests/a.py::one'
        (tmp_path/'batch-summary.json').write_text(json.dumps([ids, {'passed':len(ids)}]))
        (tmp_path/'batch.xml').write_text('<testsuites><testsuite /></testsuites>')
        return SimpleNamespace(returncode=int(fault == 'pytest_failure' and BENCH in cmd))

    monkeypatch.setattr(probe.subprocess, 'run', run)
    report = tmp_path/'result.xml'
    result, collection = {}, SimpleNamespace()
    code = probe.run_batches(['--timeout=45'], 2, report, collection, result)
    assert code == int(fault is not None)
    assert collection.collected == 4
    assert len(ET.parse(report).getroot()) == 3
    assert result['batches']['exact_node_coverage'] == (fault in (None, 'pytest_failure'))
