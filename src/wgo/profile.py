"""`wgo profile` — system state report (Slice 2).

Reads battery state, active power plan, and top CPU/RAM consumers, then
prints a formatted report with a "why this matters" hint per section.

Read-only. Never elevates.
"""

from __future__ import annotations

import sys

from wgo.gpu.nvml import format_gpu_report, get_gpu_state_or_unavailable
from wgo.sensors.hwinfo import format_sensor_report, read_sensors
from wgo.system.power import get_battery_state, get_power_plan
from wgo.system.processes import ProcessInfo, list_processes, top_consumers, top_memory_consumers


def _format_battery() -> str:
    battery = get_battery_state()
    if battery is None:
        return (
            "Battery: unavailable\n"
            "  — no battery detected; laptop may be desktop-only or battery is offline.\n"
        )
    source = "AC power" if battery.power_plugged else "Battery power"
    return (
        f"Power source: {source}\n"
        f"  Battery: {battery.percent:.0f}%\n"
        "  — on battery, Windows applies the DC power profile which throttles CPU. "
        "For gaming, prefer AC power.\n"
    )


def _format_power_plan() -> str:
    plan = get_power_plan()
    if plan is None:
        return (
            "Power plan: unavailable\n"
            "  — powercfg could not be read. Is this a Windows machine?\n"
        )
    return (
        f"Power plan: {plan.name} ({plan.guid})\n"
        "  — High Performance or Ultimate Performance reduces CPU power throttling "
        "in games. Balanced is the default but throttles under load.\n"
    )


def _format_top_consumers(processes: list[ProcessInfo], label: str, value_attr: str) -> str:
    if not processes:
        return f"{label}: none found\n"
    lines = [f"{label}:"]
    for i, p in enumerate(processes, start=1):
        value_str = (
            f"{p.cpu_percent:.1f}% CPU"
            if value_attr == "cpu"
            else f"{p.rss_mb:.0f} MB RAM"
        )
        lines.append(f"  {i}. {p.name} (pid {p.pid}) — {value_str}")
    lines.append("  — shows processes Windows allows this session to inspect.\n")
    return "\n".join(lines) + "\n"


def format_profile_report() -> str:
    processes = list_processes(measure_cpu=True)
    sections = [
        _format_battery(),
        _format_power_plan(),
        _format_top_consumers(top_consumers(5, processes=processes), "Top 5 CPU consumers", "cpu"),
        _format_top_consumers(
            top_memory_consumers(5, processes=processes), "Top 5 RAM consumers", "rss"
        ),
        format_gpu_report([get_gpu_state_or_unavailable()]),
        format_sensor_report(read_sensors()),
    ]
    return "\n".join(sections)


def run_profile() -> int:
    sys.stdout.write(format_profile_report())
    return 0
