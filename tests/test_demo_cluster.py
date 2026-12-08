"""The demo cluster shows the capacity features: an expansion, a late accounting record, synced hardware.

See docs/user-guide/configuration.md (the demo cluster paragraph).
"""

from datetime import date

import pandas as pd
import pytest
from backend.app.services.demo_cluster import (
    demo_cluster_config,
    demo_jobs,
    demo_plan,
    store_demo_history,
)

from slurm_usage_history.app.duckdb_datastore import DuckDBDataStore, Singleton

TODAY = date(2026, 12, 8)


@pytest.fixture(scope="module")
def plan():
    return demo_plan(TODAY)


@pytest.fixture(scope="module")
def jobs(plan):
    return demo_jobs(plan, jobs_per_day=4)


def test_two_years_end_today_and_the_record_starts_three_months_after_the_first_jobs(plan):
    assert plan.end == pd.Timestamp("2026-12-08")
    assert plan.start == pd.Timestamp("2024-12-09")
    assert plan.record_start == pd.Timestamp("2025-03-09")
    assert plan.expansion == pd.Timestamp("2026-03-09")


def test_the_history_records_24_nodes_then_40_with_their_hardware(plan):
    first, second = plan.capacity_history

    assert (first["start"], first["end"]) == ("2025-03-09T00:00:00", "2026-03-09T00:00:00")
    assert (second["start"], second["end"]) == ("2026-03-09T00:00:00", None)
    # 15 CPU/general nodes of 32 cores and 192 GB, 9 GPU nodes of 48 cores, 384 GB and 4 GPUs
    assert first == {**first, "nodes": 24, "cpus": 15 * 32 + 9 * 48, "gpus": 9 * 4, "memory_gb": 15 * 192 + 9 * 384}
    assert second == {
        **second,
        "nodes": 40,
        "cpus": 25 * 32 + 15 * 48,
        "gpus": 15 * 4,
        "memory_gb": 25 * 192 + 15 * 384,
    }


def test_jobs_run_only_on_nodes_that_exist_at_the_time(plan, jobs):
    initial = {node for nodes in plan.initial_nodes.values() for node in nodes}
    before = jobs[jobs["Submit"] < plan.expansion]
    used_before = {node for nodes in before["NodeList"] for node in nodes.split(",")}

    assert used_before <= initial
    assert jobs["Submit"].min() < plan.record_start
    assert jobs["Submit"].max() < plan.end + pd.Timedelta(days=1)


def test_the_cluster_entry_marks_every_node_synced_with_the_latest_hardware(plan, jobs):
    entry = demo_cluster_config(plan, sorted(jobs["Account"].unique()))

    assert len(entry["node_labels"]) == 40
    assert all("partitions" in info for info in entry["node_labels"].values())
    assert entry["node_labels"]["gpu15"]["hardware"]["gpus"] == [{"model": "demo", "count": 4}]
    assert entry["capacity_history"] == plan.capacity_history


def test_the_history_is_stored_like_agent_uploads(tmp_path, plan, jobs):
    data_dir = tmp_path / "DemoCluster" / "data"

    store_demo_history(jobs, data_dir)

    assert sorted(p.name for p in data_dir.iterdir()) == ["jobs_2024.parquet", "jobs_2025.parquet", "jobs_2026.parquet"]
    stored = pd.read_parquet(data_dir / "jobs_2025.parquet")
    assert {"CPUHours", "GPUHours", "WaitingTimeHours", "ElapsedHours"} <= set(stored.columns)
    assert stored["StartYearWeek"].map(type).eq(str).all()
    assert stored["JobID"].is_unique


def test_the_stored_demo_charts_weekly(tmp_path, plan, jobs):
    store_demo_history(jobs, tmp_path / "DemoCluster" / "data")
    Singleton._instances = {}
    try:
        df = DuckDBDataStore(str(tmp_path)).filter(
            "DemoCluster", start_date="2026-02-01", end_date="2026-04-30", period_type="week", format_accounts=False
        )
    finally:
        Singleton._instances = {}

    assert not df.empty
    assert pd.to_datetime(df["StartYearWeek"]).dt.dayofweek.eq(0).all()
