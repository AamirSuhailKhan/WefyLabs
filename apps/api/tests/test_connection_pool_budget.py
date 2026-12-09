"""Declared topology checks. The 100-connection scenario does not certify hosted capacity."""
from copy import deepcopy
from pathlib import Path
import pytest
import yaml
from scripts.connection_budget import calculate


def manifest():
    return yaml.safe_load((Path(__file__).resolve().parents[3] / "render.yaml").read_text(encoding="utf-8"))


def test_declared_topology_has_bounded_rolling_connection_demand():
    result = calculate(manifest(), capacity=100, reserve=10, overlap=2, minimum_headroom=20)
    assert result["fits"], result
    assert all(item["explicit_replica_bound"] for item in result["components"])
    assert all(service.get('autoDeployTrigger') == 'off' for service in manifest()['services'])
    assert [item['service'] for item in result['components']] == ['wefylabs-api']
    assert result['steady_connections'] == 15 and result['peak_connections'] == 20


def test_replica_growth_is_counted_and_rejected_when_capacity_is_exceeded():
    config = deepcopy(manifest())
    config["services"][0]["numInstances"] = 12
    result = calculate(config, capacity=100)
    assert not result["fits"]
    assert result["peak_connections"] > 100


def test_autoscale_and_unbounded_pools_are_not_hidden_by_defaults():
    config = deepcopy(manifest())
    config["services"][0]["scaling"] = {"maxInstances": 12}
    assert not calculate(config, capacity=100)["fits"]
    overflow = next(item for item in config["services"][0]["envVars"] if item["key"] == "DATABASE_MAX_OVERFLOW")
    overflow["value"] = "-1"
    with pytest.raises(ValueError, match="unbounded"):
        calculate(config, capacity=100)
