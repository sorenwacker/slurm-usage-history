"""Each sync replaces the stored capacity history with the reported one; a sync without it keeps the stored one."""

import pytest
import yaml
from backend.app.services.node_discovery import NodeDiscoveryService

PERIOD = {"start": "2026-10-02T13:49:47", "end": None, "nodes": 29, "cpus": 1152, "memory_gb": 15500, "gpus": 60}
NODES = {"n1": {"cpu_cores": 8, "memory_gb": 64, "gpus": [], "partitions": [], "features": []}}


@pytest.fixture
def service(tmp_path):
    path = tmp_path / "clusters.yaml"
    path.write_text(yaml.dump({"clusters": {"DAIC": {"capacity_history": [{**PERIOD, "cpus": 1}]}}}))
    return NodeDiscoveryService(path), path


def stored(path):
    return yaml.safe_load(path.read_text())["clusters"]["DAIC"].get("capacity_history")


def test_a_sync_replaces_the_history(service):
    discovery, path = service

    result = discovery.sync_cluster("DAIC", {"nodes": NODES, "capacity_history": [PERIOD]})

    assert stored(path) == [PERIOD]
    assert result["capacity_history"] == {"periods": 1}


def test_a_sync_without_history_keeps_the_stored_one(service):
    discovery, path = service

    discovery.sync_cluster("DAIC", {"nodes": NODES})

    assert stored(path) == [{**PERIOD, "cpus": 1}]


def test_fields_beyond_the_documented_ones_are_dropped(service):
    discovery, path = service

    discovery.sync_cluster("DAIC", {"nodes": NODES, "capacity_history": [{**PERIOD, "billing": 42411}]})

    assert stored(path) == [PERIOD]


@pytest.mark.parametrize(
    "bad",
    [{**PERIOD, "cpus": "many"}, {**PERIOD, "start": None}, {**PERIOD, "gpus": -1}, "not a period"],
)
def test_an_invalid_history_is_refused_and_nothing_is_written(service, bad):
    discovery, path = service

    with pytest.raises(ValueError, match="capacity"):
        discovery.sync_cluster("DAIC", {"nodes": NODES, "capacity_history": [bad]})

    assert stored(path) == [{**PERIOD, "cpus": 1}]
