"""Days on which a cluster's hardware changed, for the markers on the time-series charts.

See docs/user-guide/dashboard.md, Hardware changes. The input is the capacity history the configuration sync
reads from SLURM accounting; only nodes, CPUs, GPUs and memory count as hardware, so periods that differ in
other accounting values (billing weights) are not marked.
"""

from datetime import date, timedelta
from typing import Any

HARDWARE = ("nodes", "cpus", "gpus", "memory_gb")


def _count(value: float) -> str:
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.1f}"


def _describe(state: dict[str, Any]) -> str:
    parts = [f"{_count(state['nodes'])} nodes", f"{_count(state['cpus'])} CPUs"]
    if state.get("gpus") is not None:
        parts.append(f"{_count(state['gpus'])} GPUs")
    parts.append(f"{_count(state['memory_gb'])} GB memory")
    return ", ".join(parts)


def _difference(before: dict[str, Any], after: dict[str, Any]) -> str:
    parts = []
    if after["nodes"] != before["nodes"]:
        parts.append(f"{after['nodes'] - before['nodes']:+,} nodes")
    if after["cpus"] != before["cpus"]:
        parts.append(f"CPUs {_count(before['cpus'])} → {_count(after['cpus'])}")
    if None not in (before.get("gpus"), after.get("gpus")) and after["gpus"] != before["gpus"]:
        parts.append(f"GPUs {_count(before['gpus'])} → {_count(after['gpus'])}")
    if after["memory_gb"] != before["memory_gb"]:
        parts.append(f"memory {_count(before['memory_gb'])} → {_count(after['memory_gb'])} GB")
    return ", ".join(parts)


def hardware_changes(history: list[dict[str, Any]]) -> list[dict[str, str]]:
    """One marker per day whose final hardware differs from the day before; the first day marks where the record starts.

    Args:
        history: Capacity periods with ``start`` (ISO, cluster-local time), ``nodes``, ``cpus``, ``gpus``,
            ``memory_gb``

    Returns:
        ``{"date": "YYYY-MM-DD", "label": ...}`` per change, oldest first
    """
    last_per_day: dict[str, dict[str, Any]] = {}
    for period in sorted(history, key=lambda p: p["start"]):
        last_per_day[period["start"][:10]] = period
    changes = []
    before: dict[str, Any] | None = None
    for day, state in last_per_day.items():
        if before is None:
            changes.append({"date": day, "label": f"Accounting record starts: {_describe(state)}"})
        else:
            label = _difference(before, state)
            if label:
                changes.append({"date": day, "label": label})
        before = state
    return changes


def _day_after(day: str) -> str:
    return (date.fromisoformat(day) + timedelta(days=1)).isoformat()


def _last_sync_totals(capacities: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    nodes = [hw for hw in capacities.values() if hw.get("synced") and hw.get("known")]
    if not nodes:
        return None
    return {
        "nodes": len(nodes),
        "cpus": sum(hw.get("cpu_cores", 0) for hw in nodes),
        "gpus": sum(hw.get("gpu_count", 0) for hw in nodes),
        "memory_gb": sum(hw.get("memory_gb", 0) for hw in nodes),
        "source": "last sync",
        "changes": None,
    }


def cluster_hardware(
    history: list[dict[str, Any]],
    capacities: dict[str, dict[str, Any]],
    start_date: str | None,
    end_date: str | None,
) -> dict[str, Any] | None:
    """The hardware card: the cluster's hardware at the end of the selected range (docs/user-guide/dashboard.md).

    Args:
        history: Capacity periods as in :func:`hardware_changes`
        capacities: Node hardware from the last sync, as ``ClusterConfig.get_all_node_capacities`` returns it
        start_date: First day of the range (YYYY-MM-DD), or None for an open start
        end_date: Last day of the range (YYYY-MM-DD), or None for an open end

    Returns:
        ``nodes``, ``cpus``, ``gpus``, ``memory_gb``, ``source`` ("history" or "last sync") and ``changes``
        (markers inside the range; None without history), or None when no hardware is known for the range
    """
    if not history:
        return _last_sync_totals(capacities)
    range_end = _day_after(end_date) if end_date else None
    periods = sorted(history, key=lambda p: p["start"])
    covering = [p for p in periods if range_end is None or p["start"] < range_end]
    if not covering:
        return None
    state = covering[-1]
    changes = [
        c
        for c in hardware_changes(history)
        if (start_date is None or c["date"] >= start_date) and (end_date is None or c["date"] <= end_date)
    ]
    return {
        "nodes": state["nodes"],
        "cpus": state["cpus"],
        "gpus": state.get("gpus"),
        "memory_gb": state["memory_gb"],
        "source": "history",
        "changes": len(changes),
    }
