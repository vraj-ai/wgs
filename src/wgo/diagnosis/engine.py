"""Diagnosis engine (Slice 4).

Pure function over data: feed it a `SensorSnapshot`, `GpuState`, and a
minimal system state, get back a list of `Bottleneck` findings.

Each finding explains WHY it was flagged and recommends specific changes.
Findings are dataclasses — the reporter formats them as text.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import SimpleNamespace

    from wgo.gpu.nvml import GpuState
    from wgo.profiles import GameProfile
    from wgo.sensors.hwinfo import SensorSnapshot


class BottleneckKind(Enum):
    CPU = "cpu"
    THERMAL = "thermal"
    POWER = "power"
    VSYNC = "vsync"
    WRONG_GPU = "wrong_gpu"
    BACKGROUND_HOG = "background_hog"


@dataclass(frozen=True)
class Bottleneck:
    """One diagnostic finding — a bottleneck we detected."""

    kind: BottleneckKind
    severity: str  # "info" / "warning" / "critical"
    explanation: str
    recommended_changes: list[str] = field(default_factory=list)


def diagnose(
    profile: GameProfile,
    system_state: SimpleNamespace,
    gpu: GpuState,
    sensors: SensorSnapshot,
    top_thread_pct: float = 0.0,
) -> list[Bottleneck]:
    """Identify bottlenecks explaining low GPU usage for the given game."""
    findings: list[Bottleneck] = []

    if not gpu.available:
        findings.append(
            Bottleneck(
                kind=BottleneckKind.CPU,
                severity="info",
                explanation=(
                    "GPU telemetry unavailable — cannot diagnose GPU-side "
                    "bottlenecks. Is the NVIDIA driver installed?"
                ),
                recommended_changes=["run `wgo setup` to verify dependencies"],
            )
        )
        return findings

    if sensors.available and sensors.prochot:
        findings.append(
            Bottleneck(
                kind=BottleneckKind.THERMAL,
                severity="critical",
                explanation=(
                    f"PROCHOT is ACTIVE — CPU is thermal throttling "
                    f"(CPU temp: {sensors.cpu_temp_c}°C). The CPU reduces "
                    "clock speed to stay under its thermal limit, starving "
                    "the GPU of frames to render."
                ),
                recommended_changes=[
                    "clean laptop fans / repaste (long-term fix)",
                    "switch to Ultimate Performance power plan",
                    "raise the laptop off the desk for airflow",
                ],
            )
        )
    elif sensors.available and sensors.bdprochot:
        findings.append(
            Bottleneck(
                kind=BottleneckKind.THERMAL,
                severity="critical",
                explanation=(
                    "BDPROCHOT is ACTIVE — an external sensor (often the VRM "
                    f"at {sensors.vrm_temp_c}°C) is forcing CPU throttling. "
                    "This is the most common cause of low GPU utilization on "
                    "gaming laptops under sustained load."
                ),
                recommended_changes=[
                    "undervolt the CPU (long-term, via MSI Afterburner or Throttlestop)",
                    "use a cooling pad",
                    "switch to a lower-power NVIDIA profile to reduce total system heat",
                ],
            )
        )

    on_battery = getattr(system_state, "on_battery", False)
    if on_battery:
        findings.append(
            Bottleneck(
                kind=BottleneckKind.POWER,
                severity="warning",
                explanation=(
                    "Running on battery — Windows applies the DC power profile "
                    "which throttles both CPU and GPU. Gaming on battery will "
                    "always have reduced performance."
                ),
                recommended_changes=[
                    "plug in to AC power for gaming",
                    "if you must game on battery, set the power plan to High Performance",
                ],
            )
        )

    plan_name = getattr(system_state, "power_plan_name", "")
    if plan_name == "Balanced" and not on_battery:
        findings.append(
            Bottleneck(
                kind=BottleneckKind.POWER,
                severity="info",
                explanation=(
                    "Power plan is Balanced — Windows throttles the CPU under "
                    "load to save power. This is the default but reduces game fps."
                ),
                recommended_changes=[
                    f"run `wgo apply {profile.name.lower()}` to switch to Ultimate Performance",
                ],
            )
        )

    if top_thread_pct > 90.0 and gpu.utilization_pct < 70.0:
        findings.append(
            Bottleneck(
                kind=BottleneckKind.CPU,
                severity="warning",
                explanation=(
                    f"CPU thread at {top_thread_pct:.0f}% while GPU is only at "
                    f"{gpu.utilization_pct:.0f}% — the CPU can't feed the GPU "
                    "fast enough (CPU bottleneck). The GPU is starved."
                ),
                recommended_changes=[
                    "close background applications (see background-hog findings)",
                    "switch to Ultimate Performance power plan",
                    "lower CPU-intensive game settings (shadows, draw distance)",
                    "check for thermal throttling (PROCHOT/BDPROCHOT findings)",
                ],
            )
        )

    top_consumers = getattr(system_state, "top_consumers", []) or []
    for proc in top_consumers:
        cpu_pct = getattr(proc, "cpu_percent", 0.0)
        name = getattr(proc, "name", "<unknown>")
        if cpu_pct > 20.0:
            findings.append(
                Bottleneck(
                    kind=BottleneckKind.BACKGROUND_HOG,
                    severity="warning",
                    explanation=(
                        f"{name} is using {cpu_pct:.1f}% CPU in the background — "
                        "stealing CPU cycles from the game. This is a common "
                        "cause of stuttering and reduced GPU utilization."
                    ),
                    recommended_changes=[
                        f"close {name}",
                        f"set {name}'s priority to Below Normal in Task Manager",
                        f"set {name} to not start with Windows (check Startup tab)",
                    ],
                )
            )

    return findings
