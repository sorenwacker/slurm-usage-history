"""A cluster whose data directory appears after startup is found by the next load or refresh, without a restart."""

import pandas as pd
import pytest

from slurm_usage_history.app.duckdb_datastore import DuckDBDataStore, Singleton


@pytest.fixture(autouse=True)
def reset_datastore_singleton():
    Singleton._instances = {}
    yield
    Singleton._instances = {}


def write_jobs(root, cluster):
    data_dir = root / cluster / "data"
    data_dir.mkdir(parents=True)
    pd.DataFrame(
        {
            "JobID": ["1"],
            "User": ["user1"],
            "Account": ["acc"],
            "Partition": ["cpu"],
            "QOS": ["normal"],
            "State": ["COMPLETED"],
            "Submit": pd.to_datetime(["2026-03-01T00:00:00"]),
            "Start": pd.to_datetime(["2026-03-01T01:00:00"]),
            "End": pd.to_datetime(["2026-03-01T02:00:00"]),
            "NodeList": ["n1"],
            "CPUHours": [1.0],
            "GPUHours": [0.0],
        }
    ).to_parquet(data_dir / "jobs_2026.parquet")


def test_loading_after_an_upload_finds_a_new_cluster(tmp_path):
    write_jobs(tmp_path, "Old")
    store = DuckDBDataStore(str(tmp_path))
    store.load_data()
    write_jobs(tmp_path, "New")

    store.load_data()

    assert sorted(store.get_hostnames()) == ["New", "Old"]
    assert store.get_min_max_dates("New") == ("2026-03-01", "2026-03-01")


def test_the_auto_refresh_finds_a_new_cluster(tmp_path):
    write_jobs(tmp_path, "Old")
    store = DuckDBDataStore(str(tmp_path))
    store.load_data()
    write_jobs(tmp_path, "New")

    assert store.check_for_updates() is True
    assert store.get_min_max_dates("New") == ("2026-03-01", "2026-03-01")


def test_known_clusters_keep_their_metadata_when_a_new_one_appears(tmp_path):
    write_jobs(tmp_path, "Old")
    store = DuckDBDataStore(str(tmp_path))
    store.load_data()
    before = store.get_min_max_dates("Old")
    write_jobs(tmp_path, "New")

    store.check_for_updates()

    assert store.get_min_max_dates("Old") == before
