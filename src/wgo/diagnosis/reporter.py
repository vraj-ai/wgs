"""`wgo diagnose` reporter and CLI handler (Slice 4, extended in Slice 16).

Slice 4 shipped the finding formatter. Slice 16 turns it into the product UX
described by ADR 0006 — diagnosis is entered by *symptom*, runs against a live
sample while the game is playing, and leaves behind a saved report.

The flow is:

1. **Symptom picker** — the user says what is wrong in their own words
   (fps-low / stutter / wasted-power / gpu-underused). Prompted interactively;
   `--symptom` supplies it non-interactively so the command stays scriptable.
2. **Live or degraded** — if the game is running we take the 10 s `LiveSample`
   (INV-SAMPLE-1) and read which GPU it is rendering on. If it is *not*
   running we say so plainly and run every check that is still possible
   statically. We never refuse (INV-FAIL-NOGAME).
3. **Report** — both paths write a timestamped human-readable report to
   `~/.wgo/logs/<ts>-<game>-<symptom>.txt` (US 46).

Two things this module is careful about:

* **Sentinels never reach the user.** `LiveSample` carries `-1.0` in every
  numeric field whose source was down. We branch on the `*_available` flags,
  never on the numbers, so a dead sensor prints "unavailable" rather than
  "-1.0%".
* **"Unknown" GPU assignment is still information.** The engine deliberately
  emits no WRONG_GPU finding when `get_process_gpu` returns `"unknown"` —
  that means "could not observe" (usually AccessDenied), not "wrong GPU", and
  claiming a critical fault there would false-alarm on most real runs. But
  silence would lose the fact entirely, so the report always states the
  observed assignment, including when it could not be determined and why.

INV-SEC-1: nothing on this path elevates. Every read here is user-level.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

from wgo import config
from wgo.cli_text import unknown_game
from wgo.config import ensure_wgo_home
from wgo.detection import detect_running_game
from wgo.diagnosis.engine import Bottleneck, Symptom, diagnose
from wgo.diagnosis.sampler import DEFAULT_DURATION_S, take_live_sample
from wgo.gpu.assignment import get_process_gpu
from wgo.gpu.nvml import get_gpu_state_or_unavailable
from wgo.profiles import get_game
from wgo.sensors.hwinfo import SensorSnapshot, read_sensors
from wgo.system.power import get_battery_state, get_power_plan
from wgo.system.processes import ProcessInfo, list_processes, top_consumers

if TYPE_CHECKING:
    from wgo.diagnosis.sampler import LiveSample
    from wgo.profiles import GameProfile

#: Symptom picker order — also the numbering the user types.
SYMPTOM_CHOICES: tuple[Symptom, ...] = (
    Symptom.FPS_LOW,
    Symptom.STUTTER,
    Symptom.WASTED_POWER,
    Symptom.GPU_UNDERUSED,
)

#: Used when stdin is closed (piped/empty), so a scripted run never dies at
#: the prompt. The most common complaint is the least surprising default.
DEFAULT_SYMPTOM = Symptom.FPS_LOW

_SYMPTOM_BLURBS: dict[Symptom, str] = {
    Symptom.FPS_LOW: "frame rate is lower than this machine should manage",
    Symptom.STUTTER: "average fps looks fine but the game hitches",
    Symptom.WASTED_POWER: "fans loud / heat and battery drain, game runs OK",
    Symptom.GPU_UNDERUSED: "GPU sits at low utilization while the game struggles",
}

#: Label column width for the report's key/value lines.
_LABEL_W = 19

_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S"
_MAX_SLUG_LEN = 60


# ---------------------------------------------------------------------------
# Finding formatting (Slice 4 — unchanged behaviour)
# ---------------------------------------------------------------------------


def unobserved_inputs(
    sample: LiveSample | None, process_gpu: str, *, game_running: bool
) -> list[str]:
    """Name every diagnosis input this run could not actually measure.

    An empty finding list means "nothing fired", which is only a clean bill of
    health if everything was *observable*. Whenever the game was not running,
    the GPU assignment could not be read, or a telemetry source was down, the
    silence is ignorance rather than evidence — and the report has to say so.
    """
    missing: list[str] = []
    if not game_running:
        missing.append(
            "live in-game behaviour — GPU utilization dips, stutter and "
            "thermal throttling, because the game was not running"
        )
    if process_gpu.strip().lower() not in ("dgpu", "igpu"):
        missing.append(
            "which GPU the game renders on — the wrong-GPU fault can be "
            "neither confirmed nor ruled out from this run"
        )
    if sample is not None:
        if not sample.nvml_available:
            missing.append("GPU telemetry — NVIDIA NVML was not readable")
        if not sample.psutil_available:
            missing.append("process CPU telemetry — psutil was not readable")
        if not sample.logical_cpu_available:
            missing.append("peak logical CPU utilization — no measured CPU interval")
        if not sample.hwinfo_available:
            missing.append(
                "CPU throttling flags — the HWiNFO Remote Sensor was unreachable"
            )
        else:
            if sample.any_prochot is None:
                missing.append("PROCHOT — HWiNFO supplied no reading")
            if sample.any_bdprochot is None:
                missing.append("BDPROCHOT — HWiNFO supplied no reading")
    return missing


def format_findings(
    findings: list[Bottleneck], unobserved: list[str] | None = None
) -> str:
    if not findings:
        if unobserved:
            lines = [
                "No bottleneck was found in what this run could measure.",
                "",
                "This is NOT a clean bill of health — the following were not "
                "observed, so problems there would not have been detected:",
            ]
            lines.extend(f"  - {item}" for item in unobserved)
            lines.append(
                "\nRe-run the diagnosis with the game running, and with the "
                "sources above\navailable, before concluding the system is "
                "healthy."
            )
            return "\n".join(lines) + "\n"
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


def format_recommended_fixes(findings: list[Bottleneck]) -> str:
    """Every recommendation across all findings, de-duplicated, ranked order.

    Findings arrive ranked by symptom, so the first fix listed is the one most
    likely to explain what the user reported.
    """
    seen: set[str] = set()
    ordered: list[str] = []
    for finding in findings:
        for change in finding.recommended_changes:
            if change not in seen:
                seen.add(change)
                ordered.append(change)
    if not ordered:
        return "Nothing to change — no bottleneck was found.\n"
    return "\n".join(f"  {i}. {fix}" for i, fix in enumerate(ordered, start=1)) + "\n"


# ---------------------------------------------------------------------------
# Symptom picker
# ---------------------------------------------------------------------------


def parse_symptom(raw: str) -> Symptom | None:
    """Map a menu number or a CLI spelling onto a `Symptom`, or None.

    Accepts `"3"`, `"wasted-power"`, `"wasted power"` and `"WASTED_POWER"`
    alike, so the user is never punished for guessing the separator.
    """
    text = raw.strip().lower().replace("_", "-").replace(" ", "-")
    if not text:
        return None
    if text.isdigit():
        index = int(text)
        if 1 <= index <= len(SYMPTOM_CHOICES):
            return SYMPTOM_CHOICES[index - 1]
        return None
    for symptom in SYMPTOM_CHOICES:
        if symptom.value == text:
            return symptom
    return None


def format_symptom_menu() -> str:
    lines = ["\nWhat is wrong? Pick the symptom you actually notice:"]
    for i, symptom in enumerate(SYMPTOM_CHOICES, start=1):
        lines.append(f"  {i}. {symptom.value:<14} — {_SYMPTOM_BLURBS[symptom]}")
    return "\n".join(lines) + "\n"


def prompt_for_symptom() -> Symptom:
    """Ask the user which symptom they are seeing. Re-prompts until valid.

    Falls back to `DEFAULT_SYMPTOM` on EOF so a piped or non-interactive run
    still produces a diagnosis instead of a traceback.
    """
    sys.stdout.write(format_symptom_menu())
    while True:
        sys.stdout.write("> ")
        try:
            raw = input()
        except EOFError:
            sys.stdout.write(
                f"\nNo input — defaulting to '{DEFAULT_SYMPTOM.value}'.\n"
            )
            return DEFAULT_SYMPTOM
        symptom = parse_symptom(raw)
        if symptom is not None:
            return symptom
        sys.stdout.write(
            f"'{raw.strip()}' is not a symptom — pick 1-{len(SYMPTOM_CHOICES)} "
            "or type the name.\n"
        )


# ---------------------------------------------------------------------------
# Report rendering
# ---------------------------------------------------------------------------


def _kv(label: str, value: str) -> str:
    """One `label: value` line, continuation lines aligned under the value."""
    pad = " " * (_LABEL_W + 1)
    head, *rest = value.split("\n")
    lines = [f"{label + ':':<{_LABEL_W}} {head}"]
    lines.extend(f"{pad}{line}" for line in rest)
    return "\n".join(lines) + "\n"


def _heading(title: str) -> str:
    return f"\n{title}\n{'-' * len(title)}\n"


def format_gpu_assignment(process_gpu: str, *, game_running: bool) -> str:
    """Describe which GPU the game was observed rendering on.

    `"unknown"` is reported, never swallowed. The engine makes no WRONG_GPU
    claim in that case (a failure to observe is not evidence of a fault), so
    this line is the only place the user learns the check was inconclusive.
    """
    observed = process_gpu.strip().lower()
    if not game_running:
        return (
            "unknown — the game was not running, so the GPU it renders on\n"
            "could not be observed. Start the game and diagnose again to\n"
            "check for the wrong-GPU fault."
        )
    if observed == "dgpu":
        return (
            "dgpu — the game's loaded graphics driver points to the dedicated NVIDIA GPU."
        )
    if observed == "igpu":
        return (
            "igpu — the game's loaded graphics driver points to the integrated Intel GPU."
        )
    return (
        "unknown — could not identify a single graphics driver vendor. Process "
        "access may also be restricted. The wrong-GPU check is inconclusive."
    )


def format_live_sample(sample: LiveSample) -> str:
    """Render a `LiveSample`, branching on availability flags — never on values.

    Every numeric field is `-1.0` when its source was down, so reading the
    numbers unguarded would print nonsense like `-1.0%`.
    """
    out = _heading(f"Live sample ({DEFAULT_DURATION_S:.0f} s window)")
    out += _kv("Samples taken", str(sample.samples_taken))

    if sample.nvml_available:
        out += _kv(
            "GPU utilization",
            f"min {sample.gpu_util_min:.0f}% / avg {sample.gpu_util_avg:.0f}%"
            f" / max {sample.gpu_util_max:.0f}%",
        )
        out += _kv("GPU board power", f"{sample.gpu_power_avg_w:.1f} W average")
    else:
        out += _kv("GPU utilization", "unavailable (NVIDIA telemetry not readable)")
        out += _kv("GPU board power", "unavailable (NVIDIA telemetry not readable)")

    if sample.logical_cpu_available:
        out += _kv("Peak logical CPU", f"{sample.peak_cpu_thread_pct:.0f}%")
    else:
        out += _kv("Peak logical CPU", "unavailable (no measured CPU interval)")
    if sample.psutil_available:
        if sample.top_consumer is not None:
            out += _kv(
                "Busiest process",
                f"{sample.top_consumer.name} "
                f"({sample.top_consumer.peak_cpu_pct:.0f}% peak)",
            )
        else:
            out += _kv("Busiest process", "none above the reporting threshold")
    else:
        out += _kv("Busiest process", "unavailable (process telemetry not readable)")

    if sample.hwinfo_available:
        flag_text = {True: "yes", False: "no", None: "unavailable"}
        out += _kv(
            "Throttling",
            f"PROCHOT {flag_text[sample.any_prochot]} / "
            f"BDPROCHOT {flag_text[sample.any_bdprochot]}",
        )
    else:
        out += _kv("Throttling", "unavailable — HWiNFO Remote Sensor unreachable")

    return out


def format_static_checks(
    profile: GameProfile,
    system_state: SimpleNamespace,
    process_gpu: str,
    *,
    game_running: bool,
) -> str:
    """The checks that hold whether or not the game is running.

    This is the whole of the degraded static diagnosis (INV-FAIL-NOGAME) and
    a useful preamble on the live path too.
    """
    out = _heading("Static checks")
    out += _kv("Power plan", str(getattr(system_state, "power_plan_name", "unknown")))
    out += _kv(
        "Power source",
        "battery (DC profile throttles CPU and GPU)"
        if getattr(system_state, "on_battery", False)
        else str(getattr(system_state, "power_source", "unknown")),
    )
    out += _kv(
        "GPU assignment",
        format_gpu_assignment(process_gpu, game_running=game_running),
    )
    if profile.frame_cap is None:
        out += _kv("Frame cap", "not configured for this game")
    else:
        out += _kv(
            "Frame cap",
            f"{profile.frame_cap} fps via {profile.frame_cap_method}",
        )

    consumers = getattr(system_state, "top_consumers", []) or []
    if consumers:
        metric = "peak CPU" if getattr(system_state, "sampled_processes", False) else "CPU"
        listed = "\n".join(
            f"{getattr(p, 'name', '<unknown>')} "
            f"({getattr(p, 'cpu_percent', 0.0):.0f}% {metric})"
            for p in consumers
        )
        out += _kv("Top CPU processes", listed)
    else:
        out += _kv("Top CPU processes", "no processes reported")
    return out


def build_report(
    profile: GameProfile,
    symptom: Symptom,
    findings: list[Bottleneck],
    system_state: SimpleNamespace,
    process_gpu: str,
    sample: LiveSample | None,
    timestamp: datetime,
    *,
    game_running: bool,
    pid: int | None = None,
) -> str:
    """Render the full human-readable diagnosis report."""
    out = "wgo diagnosis report\n====================\n\n"
    out += _kv("Game", profile.name)
    out += _kv("Executable", profile.exe_path)
    out += _kv("Symptom", symptom.value)
    out += _kv("Timestamp", timestamp.isoformat(timespec="seconds"))
    if game_running:
        out += _kv("Mode", f"live sample (game running, PID {pid})")
    else:
        out += _kv(
            "Mode",
            f"static only — {profile.name} is not running, so live symptoms\n"
            "(utilization dips, stutter, throttling) could not be observed.",
        )

    if sample is not None:
        out += format_live_sample(sample)
    out += format_static_checks(
        profile, system_state, process_gpu, game_running=game_running
    )
    out += _heading("Findings")
    out += format_findings(
        findings, unobserved_inputs(sample, process_gpu, game_running=game_running)
    )
    out += _heading("Recommended fixes")
    out += format_recommended_fixes(findings)
    return out


# ---------------------------------------------------------------------------
# Report persistence
# ---------------------------------------------------------------------------


def _slug(name: str) -> str:
    """Filename-safe slug for a user-supplied game name.

    A profile name is user input and can contain `..`, path separators, and
    characters Windows rejects, so everything outside `[a-z0-9]` collapses to
    a hyphen. The result can never traverse out of `~/.wgo/logs/`.
    """
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:_MAX_SLUG_LEN].strip("-") or "game"


def report_path(game_name: str, symptom: Symptom, timestamp: datetime) -> Path:
    """`~/.wgo/logs/<ts>-<game>-<symptom>.txt`."""
    stamp = timestamp.strftime(_TIMESTAMP_FORMAT)
    return config.LOG_DIR / f"{stamp}-{_slug(game_name)}-{symptom.value}.txt"


def write_report(game_name: str, symptom: Symptom, body: str, timestamp: datetime) -> Path:
    """Persist `body` and return the path written. Raises OSError on failure."""
    ensure_wgo_home()
    path = report_path(game_name, symptom, timestamp)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


def _find_running_pid(profile: GameProfile) -> int | None:
    """PID of the running game, or None if it is not running / not readable."""
    result = detect_running_game([profile])
    if result is None or result.match_count == 0:
        return None
    if result.pid is not None:
        return result.pid
    for match in result.all_matches:
        if match.profile.name == profile.name:
            return match.pid
    return None


def _gather_system_state(process_peaks: list[ProcessInfo] | None = None) -> SimpleNamespace:
    battery = get_battery_state()
    plan = get_power_plan()
    consumers = (
        top_consumers(5, processes=list_processes(measure_cpu=True)) if process_peaks is None
        else process_peaks[:5]
    )
    if battery is None:
        power_source = "unknown"
    else:
        power_source = "AC power" if battery.power_plugged else "battery"
    return SimpleNamespace(
        on_battery=(battery is not None and not battery.power_plugged),
        power_source=power_source,
        power_plan_name=(plan.name if plan else "unknown"),
        top_cpu_consumer=(consumers[0].name if consumers else None),
        top_consumers=consumers,
        sampled_processes=process_peaks is not None,
    )


@dataclass(frozen=True)
class Diagnosis:
    pid: int | None
    sample: LiveSample | None
    system_state: SimpleNamespace
    process_gpu: str
    findings: list[Bottleneck]


def collect_diagnosis(profile: GameProfile, symptom: Symptom) -> Diagnosis:
    """Observe the game and produce findings without saving or applying changes."""
    pid = _find_running_pid(profile)

    sample: LiveSample | None = None
    process_gpu = "unknown"
    if pid is not None:
        sys.stdout.write(
            f"\n{profile.name} is running (PID {pid}). Sampling for "
            f"{DEFAULT_DURATION_S:.0f} seconds — play normally.\n"
        )
        process_gpu = get_process_gpu(pid)
        sample = take_live_sample()
    else:
        # INV-FAIL-NOGAME: say plainly what we lose, then diagnose anyway.
        sys.stdout.write(
            f"\nwarning: {profile.name} is not running — live symptoms "
            "(utilization dips,\nstutter, throttling) cannot be observed.\n"
            "Running the static checks that are possible without it.\n"
        )

    process_peaks = None
    if sample is not None and sample.process_peaks is not None:
        game_name = Path(profile.exe_path).name.casefold()
        process_peaks = [
            p for p in sample.process_peaks
            if p.pid not in (0, pid) and p.name.casefold() != game_name
        ]
    system_state = _gather_system_state(process_peaks)
    gpu = get_gpu_state_or_unavailable()
    sensors = (
        read_sensors() if sample is None or sample.hwinfo_available
        else SensorSnapshot.unavailable()
    )

    findings = diagnose(
        profile,
        system_state,
        gpu,
        sensors,
        live_sample=sample,
        symptom=symptom,
        process_gpu=process_gpu,
        game_pid=pid,
    )

    return Diagnosis(pid, sample, system_state, process_gpu, findings)


def run_diagnose(game_name: str, symptom: Symptom | None = None) -> int:
    """Diagnose a registered game, print the findings, and save a report."""
    profile = get_game(game_name)
    if profile is None:
        sys.stderr.write(f"error: {unknown_game(game_name)}\n")
        return 1
    if symptom is None:
        symptom = prompt_for_symptom()
    diagnosis = collect_diagnosis(profile, symptom)
    game_running = diagnosis.pid is not None
    timestamp = datetime.now()
    body = build_report(
        profile,
        symptom,
        diagnosis.findings,
        diagnosis.system_state,
        diagnosis.process_gpu,
        diagnosis.sample,
        timestamp,
        game_running=game_running,
        pid=diagnosis.pid,
    )

    # Print before saving: a full disk must not cost the user the diagnosis.
    sys.stdout.write(format_static_checks(
        profile, diagnosis.system_state, diagnosis.process_gpu, game_running=game_running
    ))
    sys.stdout.write(_heading("Findings"))
    sys.stdout.write(
        format_findings(
            diagnosis.findings,
            unobserved_inputs(diagnosis.sample, diagnosis.process_gpu, game_running=game_running),
        )
    )

    try:
        saved = write_report(profile.name, symptom, body, timestamp)
    except OSError as ex:
        sys.stderr.write(f"warning: could not save the diagnosis report ({ex}).\n")
    else:
        sys.stdout.write(f"\nReport saved to {saved}\n")
    return 0
