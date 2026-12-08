"""Per-job charts count every job in power-of-two bins (docs/user-guide/dashboard.md, Per-job charts)."""

import pandas as pd
from backend.app.services.charts.distribution_generators import (
    generate_cpus_per_job,
    generate_gpus_per_job,
    generate_nodes_per_job,
    power_of_two_bins,
)
from backend.app.services.charts.memory_generators import generate_memory_per_job


def test_bins_run_from_the_smallest_to_the_largest_value_with_empty_bins_kept():
    chart = power_of_two_bins(pd.Series([1, 2, 3, 4, 5, 8, 24, 64, 65]))

    assert chart == {
        "x": ["1", "2", "3-4", "5-8", "9-16", "17-32", "33-64", "65-128"],
        "y": [1, 1, 2, 2, 0, 1, 1, 1],
        "jobs": 9,
    }


def test_zero_has_its_own_bin():
    assert power_of_two_bins(pd.Series([0, 0, 1]))["x"] == ["0", "1"]


def test_the_cpu_chart_keeps_the_largest_jobs():
    # 25 distinct sizes: the old chart kept the 20 smallest and dropped the jobs with 21 CPUs and more
    jobs = pd.DataFrame({"CPUs": list(range(1, 26)) + [128] * 3})

    chart = generate_cpus_per_job(jobs)

    assert sum(chart["y"]) == len(jobs) == chart["jobs"]
    assert chart["x"][-1] == "65-128"
    assert chart["y"][-1] == 3


def test_gpus_count_only_jobs_with_gpus():
    chart = generate_gpus_per_job(pd.DataFrame({"GPUs": [0, 0, 1, 2, 4, 8]}))

    assert chart == {"x": ["1", "2", "3-4", "5-8"], "y": [1, 1, 1, 1], "jobs": 4}


def test_nodes_count_every_job():
    chart = generate_nodes_per_job(pd.DataFrame({"Nodes": [0, 1, 1, 2, 3]}))

    assert chart == {"x": ["0", "1", "2", "3-4"], "y": [1, 2, 1, 1], "jobs": 5}


def test_memory_counts_known_requests_rounded_up_to_whole_gb():
    chart = generate_memory_per_job(pd.DataFrame({"ReqMemMB": [512.0, 1024.0, 3000.0, None, 300 * 1024.0]}))

    assert chart["jobs"] == 4
    assert chart["x"][:3] == ["1", "2", "3-4"]
    assert chart["y"][:3] == [2, 0, 1]
    assert chart["x"][-1] == "257-512"
