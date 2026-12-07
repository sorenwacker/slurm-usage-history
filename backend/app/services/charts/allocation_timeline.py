"""Allocation over time: the cluster gauge computed for every binning period.

See docs/user-guide/utilization.md, Allocation over time.
"""

from typing import Any

import numpy as np
import pandas as pd

from .node_generators import (
    COMPUTE_NODE_TYPES,
    RESOURCES,
    cluster_utilization,
    expand_nodelist,
    history_capacity_hours,
    history_coverage,
)
from .period_axis import period_windows

HOURS_COLUMNS = [spec["hours"] for spec in RESOURCES.values()]


def _node_hours_per_period(df: pd.DataFrame, windows: list[tuple[Any, pd.Timestamp, pd.Timestamp]]) -> pd.DataFrame:
    """Resource-hours per (period index, node) in one pass, split like ``node_resource_hours`` does per window.

    Each job becomes one row per period it overlaps, carrying the share of its runtime inside that period;
    the hours of a row are then split equally over the nodes of the job's node list.
    """
    columns = ["period", "NodeList", *HOURS_COLUMNS]
    if df.empty or not windows or not {"Start", "End", "NodeList"} <= set(df.columns):
        return pd.DataFrame(columns=columns)
    starts = np.array([w[1] for w in windows], dtype="datetime64[ns]")
    ends = np.array([w[2] for w in windows], dtype="datetime64[ns]")
    job_start = pd.to_datetime(df["Start"], errors="coerce")
    job_end = pd.to_datetime(df["End"], errors="coerce").fillna(pd.Timestamp(ends[-1]))
    elapsed = (job_end - job_start).dt.total_seconds()
    ran = job_start.notna() & (elapsed > 0)
    jobs = df.loc[ran]
    job_start, job_end, elapsed = job_start[ran].to_numpy(), job_end[ran].to_numpy(), elapsed[ran].to_numpy()
    first = np.searchsorted(ends, job_start, side="right")  # first period ending after the job starts
    last = np.searchsorted(starts, job_end, side="left") - 1  # last period starting before the job ends
    spans = np.clip(last - first + 1, 0, None)
    if spans.sum() == 0:
        return pd.DataFrame(columns=columns)
    rows = np.repeat(np.arange(len(jobs)), spans)
    period = np.repeat(first, spans) + (np.arange(spans.sum()) - np.repeat(np.cumsum(spans) - spans, spans))
    overlap = (np.minimum(job_end[rows], ends[period]) - np.maximum(job_start[rows], starts[period])) / np.timedelta64(
        1, "s"
    )
    fraction = overlap / elapsed[rows]
    nodes = jobs["NodeList"].to_numpy()[rows]
    keys = [value if isinstance(value, str) else ",".join(expand_nodelist(value)) for value in nodes]
    work = pd.DataFrame({"period": period, "_nodes": keys})
    for column in HOURS_COLUMNS:
        values = pd.to_numeric(jobs[column], errors="coerce").to_numpy()[rows] if column in jobs else np.nan
        work[column] = values * fraction
    grouped = work.groupby(["period", "_nodes"], as_index=False)[HOURS_COLUMNS].sum(min_count=1)
    expanded = {key: expand_nodelist(key) for key in grouped["_nodes"].unique()}
    shares = grouped["_nodes"].map({key: len(names) for key, names in expanded.items()}).replace(0, np.nan)
    grouped[HOURS_COLUMNS] = grouped[HOURS_COLUMNS].div(shares, axis=0)
    grouped["NodeList"] = grouped["_nodes"].map(expanded)
    exploded = grouped.drop(columns=["_nodes"]).explode("NodeList")
    exploded = exploded[exploded["NodeList"].notna() & (exploded["NodeList"] != "")]
    return exploded.groupby(["period", "NodeList"], as_index=False)[HOURS_COLUMNS].sum(min_count=1)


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


def _per_period(df: pd.DataFrame, windows: list[tuple[Any, pd.Timestamp, pd.Timestamp]]) -> dict[int, pd.DataFrame]:
    node_hours = _node_hours_per_period(df, windows)
    return dict(tuple(node_hours.groupby("period"))) if not node_hours.empty else {}


def _cut(
    period: tuple[Any, pd.Timestamp, pd.Timestamp], covered: tuple[pd.Timestamp, pd.Timestamp]
) -> tuple[Any, pd.Timestamp, pd.Timestamp]:
    """The period cut to the covered part; empty (start == end) outside it, keeping the windows in order."""
    label, start, end = period
    cut_start = min(max(start, covered[0]), end)
    return label, cut_start, max(min(end, covered[1]), cut_start)


def _period_values(
    period_hours: pd.DataFrame | None,
    length: pd.Timedelta,
    capacities: dict[str, dict[str, Any]],
    divide_by: dict[str, float | None],
    recorded: dict[str, float | None],
    from_history: bool,
) -> dict[str, float | None]:
    """One period's allocation per resource, dividing by ``divide_by`` (recorded capacity) or the last sync."""
    hours = length.total_seconds() / 3600.0
    if period_hours is None:
        # No job ran: 0 % wherever the capacity of the period is known
        return {
            r: 0.0 if ((recorded[r] or 0) > 0 if from_history else _synced_capacity(capacities, r)) else None
            for r in RESOURCES
        }
    values = cluster_utilization(period_hours, capacities, hours, divide_by)
    if from_history:
        # Before the record there is no capacity: a gap, not 0 %
        values.update({r: None for r in RESOURCES if not recorded[r]})
    return values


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
    windows = period_windows(period_type, *window)
    per_period = _per_period(df, windows)
    # History resources count jobs only inside the record; each period is cut to the covered part
    covered = history_coverage(capacity_history, window) if any(from_history.values()) else None
    covered_windows = [_cut(period, covered) for period in windows] if covered else windows
    per_covered = _per_period(df, covered_windows) if covered_windows is not windows else per_period
    chart: dict[str, Any] = {"x": [], **{resource: [] for resource in RESOURCES}}
    for index, (label, start, end) in enumerate(windows):
        recorded = history_capacity_hours(capacity_history, (start, end)) if capacity_history else {}
        history_capacity = {r: recorded.get(r) if from_history[r] else None for r in RESOURCES}
        _, cut_start, cut_end = covered_windows[index]
        last_sync = _period_values(per_period.get(index), (end - start), capacities, {}, history_capacity, False)
        history = _period_values(
            per_covered.get(index), (cut_end - cut_start), capacities, history_capacity, history_capacity, True
        )
        chart["x"].append(label)
        for resource in RESOURCES:
            chart[resource].append(history[resource] if from_history[resource] else last_sync[resource])
    chart["capacity_source"] = {r: "history" if from_history[r] else "last sync" for r in RESOURCES}
    return chart
