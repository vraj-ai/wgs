"""Process listing and top-consumer adapters (Slice 2).

Wraps `psutil` for running processes, CPU %, and RSS. Callers see plain
`ProcessInfo` dataclasses — no psutil types leak.
"""

from __future__ import annotations

from dataclasses import dataclass

import psutil


@dataclass(frozen=True)
class ProcessInfo:
    """Snapshot of a process's resource usage."""

    pid: int
    name: str
    cpu_percent: float
    rss_mb: float
    exe: str | None = None


def busiest_logical_cpu_pct() -> float | None:
    try:
        values = psutil.cpu_percent(interval=None, percpu=True)
    except (psutil.Error, OSError):
        return None
    return max(values, default=None)


def list_processes() -> list[ProcessInfo]:
    """Return a snapshot of all running processes with CPU% and RSS."""
    snapshot: list[ProcessInfo] = []
    for proc in psutil.process_iter(["pid", "name", "exe", "cpu_percent", "memory_info"]):
        try:
            info = proc.info
            mem = info.get("memory_info")
            snapshot.append(
                ProcessInfo(
                    pid=int(info["pid"]),
                    name=str(info.get("name") or "<unknown>"),
                    cpu_percent=float(info.get("cpu_percent") or 0.0),
                    rss_mb=float(mem.rss / (1024 * 1024)) if mem else 0.0,
                    exe=info.get("exe"),
                )
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return snapshot


def top_consumers(n: int = 5) -> list[ProcessInfo]:
    """Return the top N processes by CPU usage.

    Calls `list_processes()` and sorts by `cpu_percent` descending. If fewer
    than N processes exist, returns all of them.
    """
    procs = [p for p in list_processes() if p.pid != 0]
    procs.sort(key=lambda p: p.cpu_percent, reverse=True)
    return procs[:n]


def top_memory_consumers(n: int = 5) -> list[ProcessInfo]:
    """Return the top N processes by RSS (resident set size in MB)."""
    procs = list_processes()
    procs.sort(key=lambda p: p.rss_mb, reverse=True)
    return procs[:n]
