"""The gauges divide by the capacity SLURM recorded for each period of the range, not by today's hardware."""

import pandas as pd
import pytest
import yaml
from backend.app.services.charts.node_generators import (
    cluster_utilization,
    generate_node_usage,
    history_capacity_hours,
    node_resource_hours,
)

# DAIC's history: 1,152 CPUs and 60 GPUs until 2026-11-13 15:50:26, then 2,240 CPUs and 111 GPUs
HISTORY = [
    {
        "start": "2026-10-02T13:49:47",
        "end": "2026-11-13T15:50:26",
        "nodes": 29,
        "cpus": 1152,
        "memory_gb": 15500,
        "gpus": 60,
    },
    {"start": "2026-11-13T15:50:26", "end": None, "nodes": 46, "cpus": 2240, "memory_gb": 27500, "gpus": 111},
]
WINDOW = (pd.Timestamp("2026-11-13"), pd.Timestamp("2026-11-14"))  # the day of the expansion
BEFORE = 15 + 50 / 60 + 26 / 3600  # hours of the window before the change
AFTER = 24 - BEFORE

# Today's hardware for the same nodes, as the last sync reports it
SNAPSHOT = {
    "n1": {"cpu_cores": 2240, "gpu_count": 111, "memory_gb": 27500, "known": True, "synced": True, "type": "gpu"}
}


def jobs():
    return pd.DataFrame(
        {
            "NodeList": ["n1"],
            "Start": pd.to_datetime(["2026-11-13T00:00"]),
            "End": pd.to_datetime(["2026-11-14T00:00"]),
            "CPUHours": [24 * 500.0],
            "GPUHours": [24 * 30.0],
            "MemGBHours": [24 * 1000.0],
        }
    )


def test_capacity_hours_follow_each_period():
    capacity = history_capacity_hours(HISTORY, WINDOW)

    assert capacity["cpu"] == pytest.approx(1152 * BEFORE + 2240 * AFTER)
    assert capacity["gpu"] == pytest.approx(60 * BEFORE + 111 * AFTER)
    assert capacity["memory"] == pytest.approx(15500 * BEFORE + 27500 * AFTER)


def test_a_range_before_the_first_period_has_no_capacity():
    capacity = history_capacity_hours(HISTORY, (pd.Timestamp("2026-09-01"), pd.Timestamp("2026-09-02")))

    assert capacity == {"cpu": 0.0, "gpu": 0.0, "memory": 0.0}


def test_a_period_without_a_gpu_count_leaves_gpus_unknown():
    no_gpus = [{**HISTORY[0], "gpus": None}, HISTORY[1]]

    assert history_capacity_hours(no_gpus, WINDOW)["gpu"] is None
    assert history_capacity_hours(no_gpus, WINDOW)["cpu"] is not None


def test_the_gauge_uses_the_history_rather_than_todays_hardware():
    hours = node_resource_hours(jobs(), WINDOW)

    with_history = cluster_utilization(hours, SNAPSHOT, 24.0, history_capacity=history_capacity_hours(HISTORY, WINDOW))
    snapshot_only = cluster_utilization(hours, SNAPSHOT, 24.0)

    assert with_history["cpu"] == pytest.approx(24 * 500.0 / (1152 * BEFORE + 2240 * AFTER) * 100)
    assert snapshot_only["cpu"] == pytest.approx(24 * 500.0 / (2240 * 24) * 100)
    assert with_history["cpu"] > snapshot_only["cpu"]


def test_the_chart_data_names_the_capacity_each_gauge_used():
    no_gpus = [{**HISTORY[0], "gpus": None}, HISTORY[1]]

    with_history = generate_node_usage(jobs(), window=WINDOW, capacities=SNAPSHOT, capacity_history=no_gpus)
    without = generate_node_usage(jobs(), window=WINDOW, capacities=SNAPSHOT)

    assert with_history["cluster_utilization"]["capacity_source"] == {
        "cpu": "history",
        "gpu": "last sync",
        "memory": "history",
    }
    assert without["cluster_utilization"]["capacity_source"] == dict.fromkeys(("cpu", "gpu", "memory"), "last sync")


def test_the_config_returns_the_stored_history(tmp_path):
    from backend.app.config import ClusterConfig

    path = tmp_path / "clusters.yaml"
    path.write_text(yaml.dump({"clusters": {"DAIC": {"capacity_history": [HISTORY[0]]}}}))

    assert ClusterConfig(path).get_capacity_history("DAIC")[0]["cpus"] == 1152
    assert ClusterConfig(path).get_capacity_history("Other") == []


def test_the_charts_endpoint_passes_the_stored_history_to_the_gauges():
    from pathlib import Path

    from backend.app.api import charts

    source = Path(charts.__file__).read_text()

    assert "capacity_history=get_cluster_config().get_capacity_history(request.hostname)" in source
