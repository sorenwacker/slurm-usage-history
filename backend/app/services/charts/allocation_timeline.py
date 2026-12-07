"""Allocation over time: the cluster gauge computed for every binning period.

See docs/user-guide/utilization.md, Allocation over time.
"""

from typing import Any

import pandas as pd

from .node_generators import (
    COMPUTE_NODE_TYPES,
    RESOURCES,
    cluster_utilization,
    history_capacity_hours,
    node_resource_hours,
)
from .period_axis import period_windows


def _overlapping(df: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    if df.empty or "Start" not in df.columns:
        return df.iloc[0:0]
    job_start = pd.to_datetime(df["Start"], errors="coerce")
    job_end = pd.to_datetime(df["End"], errors="coerce") if "End" in df.columns else pd.Series(pd.NaT, index=df.index)
    return df[(job_start < end) & (job_end.isna() | (job_end > start))]


def _synced_capacity(capacities: dict[str, dict[str, Any]], resource: str) -> bool:
    """Whether the last sync reports capacity for the resource on a compute node, the gauge's fallback denominator."""
    field = RESOURCES[resource]["capacity"]
    return any(
        hw.get("type", "cpu") in COMPUTE_NODE_TYPES
        and hw.get("known")
        and hw.get("synced")
        and (hw.get(field) or 0) > 0
        for hw in capacities.values()
    )


def allocation_over_time(
    df: pd.DataFrame,
    period_type: str,
    window: tuple[pd.Timestamp, pd.Timestamp],
    capacities: dict[str, dict[str, Any]],
    capacity_history: list[dict[str, Any]],
) -> dict[str, Any]:
    """Allocated share of the cluster's capacity per period, in percent, for CPUs, GPUs and memory.

    Args:
        df: Jobs overlapping the window (Start/End, NodeList, CPUHours, GPUHours, MemGBHours)
        period_type: day, week, month or year
        window: ``(start, end_exclusive)`` of the selected range
        capacities: Node hardware from the last sync (``ClusterConfig.get_all_node_capacities``)
        capacity_history: Capacity periods SLURM recorded (``ClusterConfig.get_capacity_history``)

    Returns:
        ``x`` (period labels), ``cpu``, ``gpu``, ``memory`` (percent or None per period) and
        ``capacity_source`` per resource ("history" or "last sync"), decided over the whole window
        like the gauge, so every period of a resource uses the same source
    """
    recorded_over_range = history_capacity_hours(capacity_history, window) if capacity_history else {}
    from_history = {resource: recorded_over_range.get(resource) is not None for resource in RESOURCES}
    chart: dict[str, Any] = {"x": [], **{resource: [] for resource in RESOURCES}}
    for label, start, end in period_windows(period_type, *window):
        hours = (end - start).total_seconds() / 3600.0
        recorded = history_capacity_hours(capacity_history, (start, end)) if capacity_history else {}
        history_capacity = {r: recorded.get(r) if from_history[r] else None for r in RESOURCES}
        jobs = _overlapping(df, start, end)
        if jobs.empty:
            # No job ran: 0 % wherever the capacity of the period is known
            known = {
                r: (history_capacity[r] or 0) > 0 if from_history[r] else _synced_capacity(capacities, r)
                for r in RESOURCES
            }
            values = {r: 0.0 if known[r] else None for r in RESOURCES}
        else:
            values = cluster_utilization(node_resource_hours(jobs, (start, end)), capacities, hours, history_capacity)
            for resource in RESOURCES:
                if from_history[resource] and not history_capacity[resource]:
                    values[resource] = None  # before the cluster's first recorded capacity
        chart["x"].append(label)
        for resource in RESOURCES:
            chart[resource].append(values[resource])
    chart["capacity_source"] = {r: "history" if from_history[r] else "last sync" for r in RESOURCES}
    return chart
