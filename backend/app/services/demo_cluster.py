"""The demo cluster: two years of synthetic jobs ending today, with an expansion and a late accounting record.

See docs/user-guide/configuration.md (the demo cluster paragraph). The plan fixes the dates, the nodes and the
capacity history; the jobs come from ``scripts/generate_test_cluster_data.py`` and are stored like agent uploads.
"""

import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from slurm_usage_history.app.period_columns import add_period_columns
from slurm_usage_history.history_files import merge_into_year_file

CLUSTER_NAME = "DemoCluster"
# Hardware per node type: CPU cores, memory in GB, GPUs
NODE_HARDWARE = {
    "general": {"cores": 32, "memory_gb": 192, "gpus": 0},
    "cpu": {"cores": 32, "memory_gb": 192, "gpus": 0},
    "gpu": {"cores": 48, "memory_gb": 384, "gpus": 4},
}
ALL_NODES = {
    "general": [f"node{i:02d}" for i in range(1, 11)],
    "cpu": [f"cpu{i:02d}" for i in range(1, 16)],
    "gpu": [f"gpu{i:02d}" for i in range(1, 16)],
}
# Before the expansion: 6 general, 9 CPU and 9 GPU nodes
INITIAL_NODES = {
    partition: nodes[:count] for (partition, nodes), count in zip(ALL_NODES.items(), (6, 9, 9), strict=True)
}
# Old column names of the generator and the names agent uploads are stored with
UPLOAD_COLUMNS = {
    "CPU-hours": "CPUHours",
    "GPU-hours": "GPUHours",
    "WaitingTime [h]": "WaitingTimeHours",
    "Elapsed [h]": "ElapsedHours",
}


@dataclass(frozen=True)
class DemoPlan:
    """Dates, nodes and capacity history of one demo cluster."""

    start: pd.Timestamp
    end: pd.Timestamp
    record_start: pd.Timestamp
    expansion: pd.Timestamp
    initial_nodes: dict[str, list[str]] = field(default_factory=lambda: INITIAL_NODES)
    all_nodes: dict[str, list[str]] = field(default_factory=lambda: ALL_NODES)

    @property
    def capacity_history(self) -> list[dict[str, Any]]:
        """The record: the initial nodes from the record's start, all nodes from the expansion."""
        return [
            {"start": self.record_start.isoformat(), "end": self.expansion.isoformat(), **_totals(self.initial_nodes)},
            {"start": self.expansion.isoformat(), "end": None, **_totals(self.all_nodes)},
        ]

    @property
    def outages(self) -> list[tuple[date, date]]:
        """Three outages spread over the two years."""
        return [
            (
                (self.start + pd.DateOffset(months=months)).date(),
                (self.start + pd.DateOffset(months=months, days=days)).date(),
            )
            for months, days in ((6, 3), (11, 2), (18, 3))
        ]


def _totals(nodes: dict[str, list[str]]) -> dict[str, int]:
    counts = {partition: len(names) for partition, names in nodes.items()}
    return {
        "nodes": sum(counts.values()),
        "cpus": sum(NODE_HARDWARE[p]["cores"] * n for p, n in counts.items()),
        "memory_gb": sum(NODE_HARDWARE[p]["memory_gb"] * n for p, n in counts.items()),
        "gpus": sum(NODE_HARDWARE[p]["gpus"] * n for p, n in counts.items()),
    }


def demo_plan(today: date) -> DemoPlan:
    """Two years ending ``today``; the record starts three months in, the expansion fifteen months in."""
    end = pd.Timestamp(today)
    start = end - pd.DateOffset(years=2) + pd.Timedelta(days=1)
    return DemoPlan(
        start=start,
        end=end,
        record_start=start + pd.DateOffset(months=3),
        expansion=start + pd.DateOffset(months=15),
    )


def demo_jobs(plan: DemoPlan, jobs_per_day: int = 150) -> pd.DataFrame:
    """Synthetic jobs over the plan's two years, each on nodes that exist when it is submitted."""
    sys.path.insert(0, str(Path(__file__).parents[3] / "scripts"))
    from generate_test_cluster_data import SyntheticClusterDataGenerator

    generator = SyntheticClusterDataGenerator(
        cluster_name=CLUSTER_NAME,
        seed=42,
        num_users=100,
        simple_partitions=True,
        node_lists=plan.initial_nodes,
        node_list_changes=[(plan.expansion.to_pydatetime(), plan.all_nodes)],
    )
    jobs = generator.generate_dataset(
        start_date=plan.start.to_pydatetime(),
        end_date=plan.end.to_pydatetime(),
        jobs_per_day=jobs_per_day,
        seasonal_pattern=True,
        outages=plan.outages,
    )
    # Job IDs in submit order, as SLURM assigns them; the yearly files are merged by JobID
    jobs = jobs.sort_values("Submit", ignore_index=True)
    jobs.insert(0, "JobID", [str(i) for i in range(1, len(jobs) + 1)])
    return jobs


def demo_cluster_config(plan: DemoPlan, accounts: list[str]) -> dict[str, Any]:
    """The clusters.yaml entry: every node synced with its hardware, the capacity history, account labels."""
    node_labels = {}
    for partition, nodes in plan.all_nodes.items():
        hardware = NODE_HARDWARE[partition]
        for node in nodes:
            node_labels[node] = {
                "synonyms": [],
                "type": "gpu" if hardware["gpus"] else "cpu",
                "description": f"{partition.upper()} node {node}",
                # Written by the agent's sync for nodes SLURM reports; marks the node as synced
                "partitions": [partition],
                "hardware": {
                    "cpu": {"cores": hardware["cores"]},
                    "ram": {"total_gb": hardware["memory_gb"]},
                    "gpus": [{"model": "demo", "count": hardware["gpus"]}] if hardware["gpus"] else [],
                },
            }
    return {
        "display_name": "Demo Cluster",
        "description": "Synthetic demo cluster: two years of jobs, an expansion and a capacity history",
        "metadata": {"location": "Demo Environment", "owner": "Demo", "contact": "demo@example.com"},
        "node_labels": node_labels,
        "account_labels": {
            account: {"display_name": account, "short_name": account.split("-")[-1].upper()} for account in accounts
        },
        "partition_labels": {
            "general": {"display_name": "General Partition", "description": "General purpose partition"},
            "cpu": {"display_name": "CPU Partition", "description": "CPU-only partition"},
            "gpu": {"display_name": "GPU Partition", "description": "GPU partition"},
        },
        "capacity_history": plan.capacity_history,
    }


def store_demo_history(jobs: pd.DataFrame, data_dir: Path) -> list[Path]:
    """Write the jobs as agent uploads are stored: one jobs_<year>.parquet per submit year, upload column names."""
    data_dir.mkdir(parents=True, exist_ok=True)
    stored = add_period_columns(jobs.rename(columns=UPLOAD_COLUMNS))
    paths = []
    for year, part in stored.groupby("SubmitYear"):
        path = data_dir / f"jobs_{int(year)}.parquet"
        merge_into_year_file(path, part.copy())
        paths.append(path)
    return paths
