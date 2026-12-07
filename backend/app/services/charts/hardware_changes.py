"""Days on which a cluster's hardware changed, for the markers on the time-series charts.

See docs/user-guide/dashboard.md, Hardware changes. The input is the capacity history the configuration sync
reads from SLURM accounting; only nodes, CPUs, GPUs and memory count as hardware, so periods that differ in
other accounting values (billing weights) are not marked.
"""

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
    """One marker per day whose final hardware differs from the day before; the first day marks the start.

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
            changes.append({"date": day, "label": f"Cluster starts: {_describe(state)}"})
        else:
            label = _difference(before, state)
            if label:
                changes.append({"date": day, "label": label})
        before = state
    return changes
