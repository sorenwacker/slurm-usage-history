"""Jobs before the accounting record count in neither sum (docs/user-guide/utilization.md, Cluster gauges).

DAIC ran jobs from January 2026, but its capacity record starts on 2026-10-02: the dashboard holds jobs the
current accounting database never recorded capacity for.
"""

import pandas as pd
import pytest
from backend.app.services.charts.allocation_timeline import allocation_over_time
from backend.app.services.charts.node_generators import generate_node_usage

from tests.test_capacity_history_gauges import AFTER, BEFORE, HISTORY, SNAPSHOT

RECORD_START = pd.Timestamp(HISTORY[0]["start"])  # 2026-10-02 13:49:47


def jobs(*spans: tuple[str, str], cpus: float = 500.0) -> pd.DataFrame:
    """Jobs on node n1 with ``cpus`` allocated over each (start, end)."""
    starts = pd.to_datetime([s for s, _ in spans], format="ISO8601")
    ends = pd.to_datetime([e for _, e in spans], format="ISO8601")
    hours = (ends - starts).total_seconds() / 3600
    return pd.DataFrame(
        {
            "NodeList": ["n1"] * len(spans),
            "Start": starts,
            "End": ends,
            "CPUHours": cpus * hours,
            "GPUHours": 30.0 * hours,
            "MemGBHours": 1000.0 * hours,
        }
    )


def covered_hours(start: pd.Timestamp, end: pd.Timestamp) -> float:
    return (end - start).total_seconds() / 3600


def test_the_gauge_leaves_out_jobs_before_the_record():
    window = (pd.Timestamp("2026-09-01"), pd.Timestamp("2026-10-03"))
    before = ("2026-09-10", "2026-09-11")  # a whole day of 500 CPUs before the record
    inside = ("2026-10-02T13:49:47", "2026-10-03")

    gauge = generate_node_usage(jobs(before, inside), window=window, capacities=SNAPSHOT, capacity_history=HISTORY)

    hours = covered_hours(RECORD_START, window[1])
    assert gauge["cluster_utilization"]["cpu"] == pytest.approx(500 * hours / (1152 * hours) * 100)


def test_the_gauge_names_the_part_of_the_range_the_record_covers():
    window = (pd.Timestamp("2026-09-01"), pd.Timestamp("2026-10-03"))

    gauge = generate_node_usage(
        jobs(("2026-10-02T14:00", "2026-10-03")), window=window, capacities=SNAPSHOT, capacity_history=HISTORY
    )

    assert gauge["cluster_utilization"]["capacity_covers"] == {"start": "2026-10-02", "end": "2026-10-02"}


def test_a_range_inside_the_record_names_no_covered_part():
    window = (pd.Timestamp("2026-11-13"), pd.Timestamp("2026-11-14"))

    gauge = generate_node_usage(
        jobs(("2026-11-13", "2026-11-14")), window=window, capacities=SNAPSHOT, capacity_history=HISTORY
    )

    assert gauge["cluster_utilization"]["capacity_covers"] is None
    assert gauge["cluster_utilization"]["cpu"] == pytest.approx(500 * 24 / (1152 * BEFORE + 2240 * AFTER) * 100)


def test_a_range_before_the_record_has_no_history_gauge():
    window = (pd.Timestamp("2026-06-01"), pd.Timestamp("2026-06-02"))

    gauge = generate_node_usage(
        jobs(("2026-06-01", "2026-06-02")), window=window, capacities=SNAPSHOT, capacity_history=HISTORY
    )

    assert gauge["cluster_utilization"]["cpu"] is None


def test_a_period_the_record_covers_partly_counts_only_its_covered_part():
    window = (pd.Timestamp("2026-10-01"), pd.Timestamp("2026-10-04"))
    # Three days of 500 CPUs; the record starts on the second day at 13:49:47
    chart = allocation_over_time(jobs(("2026-10-01", "2026-10-04")), "day", window, SNAPSHOT, HISTORY)

    assert chart["cpu"][0] is None
    assert chart["cpu"][1] == pytest.approx(500 / 1152 * 100)
    assert chart["cpu"][2] == pytest.approx(500 / 1152 * 100)
