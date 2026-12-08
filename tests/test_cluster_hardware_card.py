"""The hardware card shows the cluster's hardware at the end of the selected range (docs/user-guide/dashboard.md)."""

import pandas as pd
import pytest
from backend.app.api import charts as charts_api
from backend.app.core.saml_auth import get_current_user_saml
from backend.app.services.charts.hardware_changes import cluster_hardware
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.test_charts_empty_periods import jobs_on

# DAIC's history as the agent read it from SLURM accounting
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
        "memory_gb": 15500.0,
        "gpus": 60,
    },
    {
        "start": "2026-10-11T23:53:51",
        "end": "2026-11-13T15:50:26",
        "nodes": 29,
        "cpus": 1152,
        "memory_gb": 15500.0,
        "gpus": 60,
    },
    {"start": "2026-11-13T15:50:26", "end": None, "nodes": 46, "cpus": 2240, "memory_gb": 27500.0, "gpus": 111},
]

SYNCED = {
    "gpu01": {"cpu_cores": 64, "gpu_count": 4, "memory_gb": 512, "known": True, "synced": True, "type": "gpu"},
    "cpu01": {"cpu_cores": 32, "gpu_count": 0, "memory_gb": 256, "known": True, "synced": True, "type": "cpu"},
    # Listed in the config but no longer reported by SLURM, and a node with default (unknown) hardware
    "old01": {"cpu_cores": 16, "gpu_count": 0, "memory_gb": 64, "known": True, "synced": False, "type": "cpu"},
    "new01": {"cpu_cores": 24, "gpu_count": 0, "memory_gb": 0, "known": False, "synced": True, "type": "cpu"},
}


def test_a_range_ending_today_shows_the_current_hardware_and_its_changes():
    card = cluster_hardware(HISTORY, {}, "2026-10-26", "2026-12-07")

    assert card == {"nodes": 46, "cpus": 2240, "gpus": 111, "memory_gb": 27500.0, "source": "history", "changes": 1}


def test_a_past_range_shows_the_hardware_it_ended_on():
    card = cluster_hardware(HISTORY, {}, "2026-10-01", "2026-11-01")

    assert (card["nodes"], card["cpus"], card["gpus"]) == (29, 1152, 60)
    assert card["changes"] == 1  # the start marker on 2026-10-02; the billing-only change is not a marker


def test_the_last_day_counts_in_full():
    assert cluster_hardware(HISTORY, {}, "2026-11-01", "2026-11-13")["nodes"] == 46


def test_a_range_before_the_history_has_no_card():
    assert cluster_hardware(HISTORY, {}, "2026-09-01", "2026-09-30") is None


def test_an_open_range_shows_the_latest_period():
    assert cluster_hardware(HISTORY, {}, None, None)["nodes"] == 46


def test_without_history_the_card_sums_the_nodes_of_the_last_sync():
    card = cluster_hardware([], SYNCED, "2026-10-26", "2026-12-07")

    assert card == {"nodes": 2, "cpus": 96, "gpus": 4, "memory_gb": 768, "source": "last sync", "changes": None}


def test_without_history_or_synced_nodes_there_is_no_card():
    assert cluster_hardware([], {}, "2026-10-26", "2026-12-07") is None
    assert cluster_hardware([], {"old01": SYNCED["old01"]}, "2026-10-26", "2026-12-07") is None


class FakeDatastore:
    def __init__(self, frame: pd.DataFrame):
        self.frame = frame

    def filter(self, **_kwargs) -> pd.DataFrame:
        return self.frame

    def get_hostnames(self):
        return ["DAIC"]


class DaicConfig:
    def get_all_node_capacities(self, _hostname):
        return {}

    def get_capacity_history(self, _hostname):
        return HISTORY


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(charts_api, "get_datastore", lambda: FakeDatastore(jobs_on(["2026-11-20 10:00"])))
    monkeypatch.setattr(charts_api, "get_cluster_config", DaicConfig)
    monkeypatch.setattr(charts_api, "_chart_cache", {})
    app = FastAPI()
    app.include_router(charts_api.router, prefix="/api")
    app.dependency_overrides[get_current_user_saml] = lambda: {"username": "tester"}
    return TestClient(app)


def test_the_charts_response_carries_the_card(client):
    response = client.post(
        "/api/charts", json={"hostname": "DAIC", "start_date": "2026-10-26", "end_date": "2026-12-07"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["cluster_hardware"]["nodes"] == 46


def test_a_range_without_jobs_still_carries_the_card(client, monkeypatch):
    monkeypatch.setattr(charts_api, "get_datastore", lambda: FakeDatastore(jobs_on(["2026-11-20 10:00"]).iloc[0:0]))

    response = client.post(
        "/api/charts", json={"hostname": "DAIC", "start_date": "2026-10-26", "end_date": "2026-12-07"}
    )

    assert response.json()["cluster_hardware"]["nodes"] == 46
