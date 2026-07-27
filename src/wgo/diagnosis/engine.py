"""Diagnosis engine (Slice 4, extended in Slice 15).

Pure function over data: feed it a `SensorSnapshot`, `GpuState`, and a
minimal system state, get back a list of `Bottleneck` findings.

Each finding explains WHY it was flagged and recommends specific changes.
Findings are dataclasses — the reporter formats them as text.

Slice 15 adds three things without changing the existing call shape:

* **WRONG_GPU** — the game is rendering on the integrated GPU (Slice 13's
  `get_process_gpu`). The recommended fix is the per-app GPU preference,
  which ADR 0006 classifies as a *safe fix* (`wgo apply` may make it and
  `wgo revert` can undo it).
* **VSYNC** — an uncapped game saturating the GPU, burning power and heat
  for frames beyond the monitor's refresh rate.
* **Symptom ranking** — the same findings, ordered so the ones that explain
  the user's chosen symptom appear first.

All three inputs (`live_sample`, `symptom`, `process_gpu`) are optional
keyword arguments. Omitting them reproduces the pre-Slice-15 behaviour
exactly, including finding order, so existing callers are unaffected.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import SimpleNamespace

    from wgo.diagnosis.sampler import LiveSample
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


class Symptom(Enum):
    """What the user says is wrong — the entry point of a diagnosis (ADR 0006).

    Values are the CLI spellings, so `wgo diagnose --symptom wasted-power`
    maps straight onto a member.
    """

    FPS_LOW = "fps-low"
    STUTTER = "stutter"
    WASTED_POWER = "wasted-power"
    GPU_UNDERUSED = "gpu-underused"


#: Which finding kinds best explain each symptom, most relevant first. Kinds
#: absent from a tuple still get reported — they just sort after the listed
#: ones. Ranking never filters; a real bottleneck is never hidden because the
#: user guessed the wrong symptom.
_SYMPTOM_RELEVANCE: dict[Symptom, tuple[BottleneckKind, ...]] = {
    Symptom.FPS_LOW: (
        BottleneckKind.WRONG_GPU,
        BottleneckKind.THERMAL,
        BottleneckKind.CPU,
        BottleneckKind.BACKGROUND_HOG,
        BottleneckKind.POWER,
        BottleneckKind.VSYNC,
    ),
    Symptom.STUTTER: (
        BottleneckKind.BACKGROUND_HOG,
        BottleneckKind.THERMAL,
        BottleneckKind.CPU,
        BottleneckKind.VSYNC,
        BottleneckKind.WRONG_GPU,
        BottleneckKind.POWER,
    ),
    Symptom.WASTED_POWER: (
        BottleneckKind.VSYNC,
        BottleneckKind.POWER,
        BottleneckKind.THERMAL,
        BottleneckKind.WRONG_GPU,
        BottleneckKind.CPU,
        BottleneckKind.BACKGROUND_HOG,
    ),
    Symptom.GPU_UNDERUSED: (
        BottleneckKind.WRONG_GPU,
        BottleneckKind.CPU,
        BottleneckKind.BACKGROUND_HOG,
        BottleneckKind.THERMAL,
        BottleneckKind.POWER,
        BottleneckKind.VSYNC,
    ),
}

#: Average GPU utilization at or above which the GPU counts as saturated.
GPU_PEGGED_PCT = 95.0


@dataclass(frozen=True)
class Bottleneck:
    """One diagnostic finding — a bottleneck we detected."""

    kind: BottleneckKind
    severity: str  # "info" / "warning" / "critical"
    explanation: str
    recommended_changes: list[str] = field(default_factory=list)


def _effective_gpu_util(gpu: GpuState, live_sample: LiveSample | None) -> float:
    """GPU utilization to reason about: the sampled average when we have one.

    The sample's average spans the whole window, so it survives the momentary
    dips that make a single `GpuState` read misleading. Falls back to the
    single read whenever NVML was down for the window — the sample's numeric
    fields are the `-1.0` sentinel then, never a real utilization.
    """
    if live_sample is not None and live_sample.nvml_available:
        return live_sample.gpu_util_avg
    return gpu.utilization_pct


def _effective_top_thread_pct(
    top_thread_pct: float, live_sample: LiveSample | None
) -> float:
    """Busiest CPU thread: the sampled peak when we have one.

    `psutil.cpu_percent` returns 0.0 on its first call for a process, so a
    single-shot caller reports a cold-start zero and the CPU bottleneck is
    missed entirely. The sampled peak is the number that was actually
    observable. Falls back to the caller's value when psutil was down (the
    sample carries the `-1.0` sentinel then).
    """
    if live_sample is not None and live_sample.psutil_available:
        return live_sample.peak_cpu_thread_pct
    return top_thread_pct


def _rank_by_symptom(
    findings: list[Bottleneck], symptom: Symptom | None
) -> list[Bottleneck]:
    """Sort findings so the ones explaining `symptom` come first.

    Stable: findings of equal relevance keep their detection order. With no
    symptom the list is returned untouched, preserving the legacy order.
    """
    if symptom is None:
        return findings
    order = _SYMPTOM_RELEVANCE[symptom]
    rank = {kind: index for index, kind in enumerate(order)}
    unranked = len(order)
    return sorted(findings, key=lambda f: rank.get(f.kind, unranked))


def diagnose(
    profile: GameProfile,
    system_state: SimpleNamespace,
    gpu: GpuState,
    sensors: SensorSnapshot,
    top_thread_pct: float = 0.0,
    *,
    live_sample: LiveSample | None = None,
    symptom: Symptom | None = None,
    process_gpu: str = "unknown",
) -> list[Bottleneck]:
    """Identify bottlenecks explaining low GPU usage for the given game.

    Pure function over data — it reads its arguments and returns findings,
    touching no hardware and mutating nothing.

    Args:
        profile: the game being diagnosed.
        system_state: power plan, battery state, and top CPU consumers.
        gpu: a single NVML read.
        sensors: a single HWiNFO read.
        top_thread_pct: busiest CPU thread from a single-shot read. Ignored
            in favour of `live_sample.peak_cpu_thread_pct` when a sample is
            supplied and psutil was available.
        live_sample: aggregate of a live sampling window (Slice 14). Without
            it the engine makes no VSYNC claim, because the fps/utilization
            signature is not observable from a single read.
        symptom: what the user reports is wrong. Reorders findings by
            relevance; it never filters them. `None` keeps detection order.
        process_gpu: `"dgpu"`, `"igpu"` or `"unknown"` from
            `wgo.gpu.assignment.get_process_gpu`.

    Returns:
        Findings, most relevant to `symptom` first.
    """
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

    # WRONG_GPU is only claimed on a positive observation. `get_process_gpu`
    # returns "unknown" when the process could not be inspected — most often
    # AccessDenied, which is the *common* case for an un-elevated diagnosis
    # (INV-SEC-1 keeps `wgo diagnose` UAC-free). Treating "unknown" as "igpu"
    # would fire a critical false alarm on the majority of real runs, so a
    # failure to observe produces no finding at all.
    if process_gpu.strip().lower() == "igpu":
        findings.append(
            Bottleneck(
                kind=BottleneckKind.WRONG_GPU,
                severity="critical",
                explanation=(
                    f"{profile.name} is rendering on the integrated GPU, not "
                    f"the {gpu.name}. The iGPU is a fraction of the dGPU's "
                    "power, so this caps frame rate hard no matter what else "
                    "is tuned. On hybrid laptops Windows picks the iGPU "
                    "whenever the game has no explicit GPU preference."
                ),
                recommended_changes=[
                    (
                        "set the Windows per-app GPU preference for "
                        f"{profile.exe_path} to High-Performance "
                        f"(run `wgo apply {profile.name.lower()}`)"
                    ),
                    "restart the game — the preference applies at process start",
                    (
                        "if it persists, check the laptop's MUX/Advanced Optimus "
                        "setting is not forcing the iGPU"
                    ),
                ],
            )
        )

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

    # A VSYNC / missing-cap claim needs the live utilization signature, so it
    # is only made when a sample actually observed the GPU. An uncapped game
    # pegging the GPU is rendering frames past the monitor's refresh rate:
    # they cost full power and heat and are never displayed.
    gpu_util = _effective_gpu_util(gpu, live_sample)
    sampled_gpu = live_sample is not None and live_sample.nvml_available
    if sampled_gpu and profile.frame_cap is None and gpu_util >= GPU_PEGGED_PCT:
        wasted_power = symptom is Symptom.WASTED_POWER
        explanation = (
            f"{profile.name} has no frame cap configured and the GPU averaged "
            f"{gpu_util:.0f}% over the sample — it is rendering as many frames "
            "as it can, including frames past your monitor's refresh rate that "
            "are never displayed."
        )
        if wasted_power:
            explanation += (
                " Those extra frames are exactly the wasted power and heat you "
                "are seeing: the GPU draws full board power to discard them, "
                "which also raises CPU temperatures and can trigger throttling."
            )
        findings.append(
            Bottleneck(
                kind=BottleneckKind.VSYNC,
                severity="warning" if wasted_power else "info",
                explanation=explanation,
                recommended_changes=[
                    (
                        "set an RTSS frame cap at your monitor's refresh rate "
                        f"(run `wgo apply {profile.name.lower()}`)"
                    ),
                    (
                        "or enable VSync / NVIDIA Max Frame Rate for the game "
                        "if RTSS is not installed"
                    ),
                    "a cap at refresh also steadies frame pacing, reducing stutter",
                ],
            )
        )

    effective_thread_pct = _effective_top_thread_pct(top_thread_pct, live_sample)
    if effective_thread_pct > 90.0 and gpu_util < 70.0:
        findings.append(
            Bottleneck(
                kind=BottleneckKind.CPU,
                severity="warning",
                explanation=(
                    f"CPU thread at {effective_thread_pct:.0f}% while GPU is only at "
                    f"{gpu_util:.0f}% — the CPU can't feed the GPU "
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

    return _rank_by_symptom(findings, symptom)
