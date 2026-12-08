"""Allocation over time: the cluster gauge per binning period (docs/user-guide/utilization.md)."""

import pandas as pd
import pytest
from backend.app.api import charts as charts_api
from backend.app.core.saml_auth import get_current_user_saml
from backend.app.services.charts.allocation_timeline import allocation_over_time
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.test_capacity_history_gauges import AFTER, BEFORE, HISTORY, SNAPSHOT


def running(start: str, end: str, cpus: float = 500.0, gpus: float = 30.0, memory_gb: float = 1000.0) -> pd.DataFrame:
    """One job on node n1 from start to end with the given allocation."""
    hours = (pd.Timestamp(end) - pd.Timestamp(start)).total_seconds() / 3600
    return pd.DataFrame(
        {
            "NodeList": ["n1"],
            "Start": pd.to_datetime([start]),
            "End": pd.to_datetime([end]),
            "CPUHours": [cpus * hours],
            "GPUHours": [gpus * hours],
            "MemGBHours": [memory_gb * hours],
        }
    )


WINDOW = (pd.Timestamp("2026-11-12"), pd.Timestamp("2026-11-15"))


def test_each_day_is_divided_by_the_capacity_recorded_for_it():
    chart = allocation_over_time(running("2026-11-12", "2026-11-15"), "day", WINDOW, SNAPSHOT, HISTORY)

    assert chart["x"] == list(pd.date_range("2026-11-12", periods=3, freq="D"))
    assert chart["cpu"][0] == pytest.approx(500 / 1152 * 100)
    assert chart["cpu"][1] == pytest.approx(500 * 24 / (1152 * BEFORE + 2240 * AFTER) * 100)
    assert chart["cpu"][2] == pytest.approx(500 / 2240 * 100)
    assert chart["gpu"][2] == pytest.approx(30 / 111 * 100)
    assert chart["capacity_source"] == dict.fromkeys(("cpu", "gpu", "memory"), "history")


def test_a_job_counts_in_each_period_with_the_hours_it_ran_there():
    chart = allocation_over_time(running("2026-11-14T12:00", "2026-11-15"), "day", WINDOW, SNAPSHOT, HISTORY)

    assert chart["cpu"][:2] == [0.0, 0.0]
    assert chart["cpu"][2] == pytest.approx(500 * 12 / (2240 * 24) * 100)


def test_a_period_before_the_recorded_capacity_is_a_gap():
    window = (pd.Timestamp("2026-10-01"), pd.Timestamp("2026-10-03"))

    chart = allocation_over_time(running("2026-10-02T14:00", "2026-10-03"), "day", window, SNAPSHOT, HISTORY)

    assert chart["cpu"][0] is None
    assert chart["cpu"][1] is not None


def test_the_first_and_last_periods_are_clipped_to_the_range():
    # Wednesday to Saturday: one week label, three days of capacity
    window = (pd.Timestamp("2026-11-18"), pd.Timestamp("2026-11-21"))

    chart = allocation_over_time(running("2026-11-18", "2026-11-21"), "week", window, SNAPSHOT, HISTORY)

    assert chart["x"] == ["2026-11-16"]
    assert chart["cpu"] == [pytest.approx(500 / 2240 * 100)]


def test_without_history_the_last_sync_is_the_capacity():
    chart = allocation_over_time(running("2026-11-12", "2026-11-15"), "day", WINDOW, SNAPSHOT, [])

    assert chart["cpu"] == [pytest.approx(500 / 2240 * 100)] * 3
    assert chart["capacity_source"] == dict.fromkeys(("cpu", "gpu", "memory"), "last sync")


def test_a_resource_the_history_lacks_uses_the_last_sync_in_every_period():
    no_gpus = [{**period, "gpus": None} if period["end"] else period for period in HISTORY]

    chart = allocation_over_time(running("2026-11-12", "2026-11-15"), "day", WINDOW, SNAPSHOT, no_gpus)

    assert chart["gpu"] == [pytest.approx(30 / 111 * 100)] * 3
    assert chart["capacity_source"]["gpu"] == "last sync"
    assert chart["capacity_source"]["cpu"] == "history"


class FakeDatastore:
    def __init__(self, frame: pd.DataFrame):
        self.frame = frame

    def filter(self, **_kwargs) -> pd.DataFrame:
        return self.frame

    def get_hostnames(self):
        return ["DAIC"]


class DaicConfig:
    def get_all_node_capacities(self, _hostname):
        return SNAPSHOT

    def get_capacity_history(self, _hostname):
        return HISTORY


def test_the_charts_response_carries_the_timeline(monkeypatch):
    from tests.test_charts_empty_periods import jobs_on

    # Submitted inside the range: starts an hour after midnight, runs 71 hours
    jobs = jobs_on(["2026-11-12 01:00"]).assign(
        NodeList="n1",
        End=pd.Timestamp("2026-11-15"),
        CPUHours=500.0 * 71,
        GPUHours=30.0 * 71,
        MemGBHours=1000.0 * 71,
    )
    monkeypatch.setattr(charts_api, "get_datastore", lambda: FakeDatastore(jobs))
    monkeypatch.setattr(charts_api, "get_cluster_config", DaicConfig)
    monkeypatch.setattr(charts_api, "_chart_cache", {})
    app = FastAPI()
    app.include_router(charts_api.router, prefix="/api")
    app.dependency_overrides[get_current_user_saml] = lambda: {"username": "tester"}

    response = TestClient(app).post(
        "/api/charts",
        json={"hostname": "DAIC", "start_date": "2026-11-12", "end_date": "2026-11-14", "period_type": "day"},
    )

    assert response.status_code == 200, response.text
    timeline = response.json()["allocation_over_time"]
    assert timeline["x"] == ["2026-11-12T00:00:00", "2026-11-13T00:00:00", "2026-11-14T00:00:00"]
    assert timeline["cpu"][2] == pytest.approx(500 / 2240 * 100)
