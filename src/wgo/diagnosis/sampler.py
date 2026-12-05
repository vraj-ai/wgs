"""Live sampling for diagnosis (Slice 14).

The diagnosis engine is a pure function over data; *this* module is the only
timing-aware piece. `take_live_sample()` reads NVML, HWiNFO and psutil
repeatedly across a window (10 s by default, INV-SAMPLE-1) and collapses the
reads into one frozen `LiveSample` that the engine consumes.

Why repeat the reads instead of taking one snapshot:

* **psutil cold start** — `cpu_percent` returns `0.0` on its first call for a
  process, because there is no previous interval to diff against. A
  single-shot sampler therefore reports 0% CPU and the engine misses every
  CPU bottleneck. Sampling across a window is what makes the real number
  observable (US 43).
* **Transients** — utilization dips, background spikes, and PROCHOT /
  BDPROCHOT throttling assertions are momentary. `any_prochot` is sticky:
  True if the flag was set in *any* read during the window.

Failure handling (INV-FAIL-NVML / INV-FAIL-HWINFO): each source is read
independently and defensively. A source that is missing, unreachable, or
raises is flagged unavailable on the sample while the remaining sources keep
aggregating. `take_live_sample()` never raises because of hardware — the only
errors it raises are for invalid arguments.

Unavailable numeric fields use `-1.0`, matching the sentinel convention of
`GpuState.unavailable()`. Callers must branch on the `*_available` flags
rather than on the values.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from wgo.gpu.nvml import get_gpu_state_or_unavailable
from wgo.sensors.hwinfo import read_sensors
from wgo.system.processes import ProcessInfo, busiest_logical_cpu_pct, top_consumers

DEFAULT_DURATION_S = 10.0
DEFAULT_INTERVAL_S = 0.5

_TOP_N = 5

#: Value used for any numeric field whose source was unavailable.
UNAVAILABLE = -1.0


def _now() -> float:
    """Monotonic clock seam — patched in tests so no real 10 s wait occurs."""
    return time.monotonic()


def _sleep(seconds: float) -> None:
    """Sleep seam — patched in tests so no real 10 s wait occurs."""
    time.sleep(seconds)


@dataclass(frozen=True)
class TopConsumer:
    """The process that peaked highest on CPU during the sample window."""

    name: str
    peak_cpu_pct: float


@dataclass(frozen=True)
class LiveSample:
    """Aggregate of every read taken during one diagnosis window.

    Numeric fields are `-1.0` when their source was unavailable for the whole
    window; check the `*_available` flags before interpreting them.
    """

    gpu_util_min: float
    gpu_util_avg: float
    gpu_util_max: float
    gpu_power_avg_w: float
    peak_cpu_thread_pct: float
    any_prochot: bool | None
    any_bdprochot: bool | None
    top_consumer: TopConsumer | None
    samples_taken: int
    nvml_available: bool
    hwinfo_available: bool
    psutil_available: bool
    process_peaks: tuple[ProcessInfo, ...] | None = None

    @property
    def logical_cpu_available(self) -> bool:
        return self.peak_cpu_thread_pct != UNAVAILABLE


def _read_gpu() -> tuple[float, float] | None:
    """One GPU read as `(utilization_pct, power_w)`, or None if unavailable."""
    try:
        state = get_gpu_state_or_unavailable()
    except Exception:
        return None
    if not state.available:
        return None
    return float(state.utilization_pct), float(state.power_w)


def _read_sensors() -> tuple[bool | None, bool | None] | None:
    """One HWiNFO read as `(prochot, bdprochot)`, or None if unavailable."""
    try:
        snapshot = read_sensors()
    except Exception:
        return None
    if not snapshot.available:
        return None
    return snapshot.prochot, snapshot.bdprochot


def _read_processes() -> list[ProcessInfo] | None:
    """Read resource usage with process identities, or None if unavailable.

    An empty list is a *successful* read (nothing was consuming CPU), not an
    outage — only an exception marks the source unavailable.
    """
    try:
        return top_consumers(_TOP_N)
    except Exception:
        return None


def take_live_sample(
    duration_s: float = DEFAULT_DURATION_S,
    interval_s: float = DEFAULT_INTERVAL_S,
) -> LiveSample:
    """Sample live telemetry for `duration_s` and return the aggregate.

    Reads NVML, HWiNFO and psutil once every `interval_s` until the window
    closes. At least one read is always taken, even for a zero-length window,
    so the caller always gets real data. The final interval is clamped to the
    time remaining, so the window is never overshot (INV-SAMPLE-1).

    Raises `ValueError` for a negative `duration_s` or a non-positive
    `interval_s` (which would spin forever). Hardware failures never raise —
    they degrade to `*_available=False` on the returned sample.
    """
    if duration_s < 0:
        raise ValueError(f"duration_s must be >= 0, got {duration_s!r}")
    if interval_s <= 0:
        raise ValueError(f"interval_s must be > 0, got {interval_s!r}")

    gpu_utils: list[float] = []
    gpu_powers: list[float] = []
    peaks: dict[tuple[int, str], ProcessInfo] = {}
    peak_cpu_thread_pct = UNAVAILABLE
    cpu_primed = False
    processes_primed = False
    any_prochot: bool | None = None
    any_bdprochot: bool | None = None
    nvml_available = False
    hwinfo_available = False
    psutil_available = False
    samples_taken = 0

    deadline = _now() + duration_s
    longest_read = 0.0
    while True:
        read_started = _now()
        cpu_pct = busiest_logical_cpu_pct()
        if cpu_pct is not None:
            if cpu_primed:
                peak_cpu_thread_pct = max(peak_cpu_thread_pct, cpu_pct)
            cpu_primed = True

        gpu_read = _read_gpu()
        if gpu_read is not None:
            nvml_available = True
            gpu_utils.append(gpu_read[0])
            gpu_powers.append(gpu_read[1])

        sensor_read = _read_sensors()
        if sensor_read is not None:
            hwinfo_available = True
            prochot, bdprochot = sensor_read
            if prochot is not None:
                any_prochot = any_prochot or prochot
            if bdprochot is not None:
                any_bdprochot = any_bdprochot or bdprochot

        process_read = _read_processes()
        if process_read is not None:
            if processes_primed:
                psutil_available = True
                for proc in process_read:
                    identity = (proc.pid, proc.name)
                    previous = peaks.get(identity)
                    if previous is None or proc.cpu_percent > previous.cpu_percent:
                        peaks[identity] = proc
            processes_primed = True

        samples_taken += 1

        now = _now()
        remaining = deadline - now
        if remaining <= 0:
            break
        longest_read = max(longest_read, now - read_started)
        wait = min(interval_s, remaining)
        if remaining - wait < longest_read:
            _sleep(remaining)
            break
        _sleep(wait)

    if gpu_utils:
        gpu_util_min = min(gpu_utils)
        gpu_util_avg = sum(gpu_utils) / len(gpu_utils)
        gpu_util_max = max(gpu_utils)
    else:
        gpu_util_min = gpu_util_avg = gpu_util_max = UNAVAILABLE

    gpu_power_avg_w = (
        sum(gpu_powers) / len(gpu_powers) if gpu_powers else UNAVAILABLE
    )

    ranked = sorted(peaks.values(), key=lambda p: p.cpu_percent, reverse=True)
    top_consumer = TopConsumer(ranked[0].name, ranked[0].cpu_percent) if ranked else None
    return LiveSample(
        gpu_util_min=gpu_util_min,
        gpu_util_avg=gpu_util_avg,
        gpu_util_max=gpu_util_max,
        gpu_power_avg_w=gpu_power_avg_w,
        peak_cpu_thread_pct=peak_cpu_thread_pct,
        any_prochot=any_prochot if hwinfo_available else False,
        any_bdprochot=any_bdprochot if hwinfo_available else False,
        top_consumer=top_consumer,
        samples_taken=samples_taken,
        nvml_available=nvml_available,
        hwinfo_available=hwinfo_available,
        psutil_available=psutil_available,
        process_peaks=tuple(ranked),
    )
