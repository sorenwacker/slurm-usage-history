"""Time-series charts mark the days on which the cluster's nodes, CPUs, GPUs or memory changed."""

from backend.app.api import charts as charts_api
from backend.app.services.charts.hardware_changes import hardware_changes

from tests.test_charts_empty_periods import NoNodes, charts, client  # noqa: F401 - client is a fixture

# DAIC's recorded history: a 22-minute setup state, the start, a billing-only change, the expansion
HISTORY = [
    {
        "start": "2026-10-02T13:27:50",
        "end": "2026-10-02T13:49:47",
        "nodes": 4,
        "cpus": 4,
        "memory_gb": 0.4,
        "gpus": None,
    },
    {
        "start": "2026-10-02T13:49:47",
        "end": "2026-10-11T23:53:51",
        "nodes": 29,
        "cpus": 1152,
        "memory_gb": 15500,
        "gpus": 60,
    },
    {
        "start": "2026-10-11T23:53:51",
        "end": "2026-11-13T15:50:26",
        "nodes": 29,
        "cpus": 1152,
        "memory_gb": 15500,
        "gpus": 60,
    },
    {"start": "2026-11-13T15:50:26", "end": None, "nodes": 46, "cpus": 2240, "memory_gb": 27500, "gpus": 111},
]


def test_changes_are_grouped_per_day_and_billing_only_periods_are_not_marked():
    assert hardware_changes(HISTORY) == [
        {"date": "2026-10-02", "label": "Accounting record starts: 29 nodes, 1,152 CPUs, 60 GPUs, 15,500 GB memory"},
        {"date": "2026-11-13", "label": "+17 nodes, CPUs 1,152 → 2,240, GPUs 60 → 111, memory 15,500 → 27,500 GB"},
    ]


def test_a_shrinking_cluster_is_labelled_as_such():
    shrunk = [HISTORY[1], {**HISTORY[1], "start": "2026-12-01T08:00:00", "nodes": 26, "cpus": 1000}]

    assert hardware_changes(shrunk)[-1] == {"date": "2026-12-01", "label": "-3 nodes, CPUs 1,152 → 1,000"}


def test_gpus_are_left_out_where_they_were_not_recorded():
    without = [{**period, "gpus": None} for period in HISTORY[1:]]

    assert hardware_changes(without)[0]["label"] == "Accounting record starts: 29 nodes, 1,152 CPUs, 15,500 GB memory"
    assert "GPUs" not in hardware_changes(without)[1]["label"]


def test_no_history_has_no_markers():
    assert hardware_changes([]) == []


def test_the_charts_response_carries_the_changes(client, monkeypatch):  # noqa: F811 - pytest fixture
    class WithHistory(NoNodes):
        def get_capacity_history(self, _hostname):
            return HISTORY

    monkeypatch.setattr(charts_api, "get_cluster_config", WithHistory)

    assert [change["date"] for change in charts(client)["hardware_changes"]] == ["2026-10-02", "2026-11-13"]
