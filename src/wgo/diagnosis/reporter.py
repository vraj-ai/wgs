"""`wgo diagnose` reporter and CLI handler (Slice 4).

Formats `Bottleneck` findings as human-readable text and orchestrates the
diagnosis flow: gather system state, run the engine, print the report.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from wgo.diagnosis.engine import Bottleneck, diagnose
from wgo.gpu.nvml import get_gpu_state_or_unavailable
from wgo.profiles import get_game
from wgo.sensors.hwinfo import read_sensors
from wgo.system.power import get_battery_state, get_power_plan
from wgo.system.processes import top_consumers

if TYPE_CHECKING:
    pass


def format_findings(findings: list[Bottleneck]) -> str:
    if not findings:
        return "No bottlenecks detected — your system looks healthy for this game.\n"
    lines = [f"Found {len(findings)} bottleneck(s):"]
    for i, f in enumerate(findings, start=1):
        lines.append(f"\n{i}. [{f.kind.value.upper()}] ({f.severity})")
        lines.append(f"   {f.explanation}")
        if f.recommended_changes:
            lines.append("   Recommended changes:")
            for change in f.recommended_changes:
                lines.append(f"     - {change}")
    lines.append(
        "\n— each finding explains WHY this bottleneck occurs so you can "
        "decide whether to act on it.\n"
    )
    return "\n".join(lines) + "\n"


def run_diagnose(game_name: str) -> int:
    profile = get_game(game_name)
    if profile is None:
        sys.stderr.write(f"error: no game named '{game_name}' — run `wgo add-game` first.\n")
        return 1

    from types import SimpleNamespace

    battery = get_battery_state()
    plan = get_power_plan()
    consumers = top_consumers(5)
    gpu = get_gpu_state_or_unavailable()
    sensors = read_sensors()

    system_state = SimpleNamespace(
        on_battery=(battery is not None and not battery.power_plugged),
        power_plan_name=(plan.name if plan else "unknown"),
        top_cpu_consumer=(consumers[0].name if consumers else None),
        top_consumers=consumers,
    )

    top_thread_pct = consumers[0].cpu_percent if consumers else 0.0
    findings = diagnose(profile, system_state, gpu, sensors, top_thread_pct=top_thread_pct)
    sys.stdout.write(format_findings(findings))
    return 0 if findings == [] else 0
