"""Process listing and top-consumer adapters (Slice 2).

Wraps `psutil` for running processes, CPU %, and RSS. Callers see plain
`ProcessInfo` dataclasses — no psutil types leak.
"""

from __future__ import annotations

from dataclasses import dataclass

import psutil
import pywintypes
import win32api
import win32con


@dataclass(frozen=True)
class ProcessInfo:
    """Snapshot of a process's resource usage."""

    pid: int
    name: str
    cpu_percent: float
    rss_mb: float


def matching_executables(names: set[str]) -> list[tuple[int, str]]:
    """Read executable paths for processes whose names match a registered game."""
    matches = []
    for proc in psutil.process_iter(["pid", "name"]):
        if (proc.info.get("name") or "").casefold() not in names:
            continue
        try:
            exe = proc.exe()
        except (psutil.Error, OSError):
            continue
        if exe:
            matches.append((proc.info["pid"], exe))
    return matches


def busiest_logical_cpu_pct() -> float | None:
    try:
        values = psutil.cpu_percent(interval=None, percpu=True)
    except (psutil.Error, OSError):
        return None
    return max(values, default=None)


def list_processes() -> list[ProcessInfo]:
    """Read CPU and RSS for accessible processes without psutil's slow access-denied fallback."""
    snapshot: list[ProcessInfo] = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            access = win32con.PROCESS_QUERY_LIMITED_INFORMATION
            win32api.OpenProcess(access, False, proc.pid).Close()
            with proc.oneshot():
                snapshot.append(
                    ProcessInfo(
                        pid=proc.pid,
                        name=proc.info.get("name") or "<unknown>",
                        cpu_percent=proc.cpu_percent(),
                        rss_mb=proc.memory_info().rss / (1024 * 1024),
                    )
                )
        except (pywintypes.error, psutil.Error, OSError):
            continue
    return snapshot


def top_consumers(n: int = 5, *, processes: list[ProcessInfo] | None = None) -> list[ProcessInfo]:
    """Return the top N processes by CPU usage.

    Calls `list_processes()` and sorts by `cpu_percent` descending. If fewer
    than N processes exist, returns all of them.
    """
    procs = [p for p in (list_processes() if processes is None else processes) if p.pid != 0]
    procs.sort(key=lambda p: p.cpu_percent, reverse=True)
    return procs[:n]


def top_memory_consumers(
    n: int = 5, *, processes: list[ProcessInfo] | None = None
) -> list[ProcessInfo]:
    """Return the top N processes by RSS (resident set size in MB)."""
    procs = list_processes() if processes is None else processes
    return sorted(procs, key=lambda p: p.rss_mb, reverse=True)[:n]
