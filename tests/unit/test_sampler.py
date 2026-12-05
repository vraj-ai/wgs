"""Slice 14 tests: `wgo.diagnosis.sampler` — 10-second live sample.

The sampler is the only timing-aware piece of diagnosis; the engine stays
pure. These tests therefore mock BOTH ends:

* the **clock** (`_now` / `_sleep`) so no test ever waits a real 10 seconds
  (INV-SAMPLE-1), and
* the **adapters** (`wgo.gpu.nvml`, `wgo.sensors.hwinfo`,
  `wgo.system.processes`) so no test touches real hardware.

Both seams are the ones the production path uses — `take_live_sample()`
calls `_now`/`_sleep` and the three module-level adapter names directly, so
patching them exercises the real aggregation code.
"""

from __future__ import annotations

import time

import pytest

from wgo.diagnosis.sampler import LiveSample, TopConsumer, take_live_sample
from wgo.gpu.nvml import GpuState
from wgo.sensors.hwinfo import SensorSnapshot
from wgo.system.processes import ProcessInfo

# --------------------------------------------------------------------------
# Fakes
# --------------------------------------------------------------------------


class _FakeClock:
    """Deterministic monotonic clock. Time only advances when we sleep."""

    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds


def _script(values: list[object]):
    """Return a zero-arg callable yielding `values` in order, repeating the last."""
    remaining = list(values)

    def _next() -> object:
        if len(remaining) > 1:
            return remaining.pop(0)
        return remaining[0]

    return _next


def _raiser(exc: BaseException):
    def _boom() -> object:
        raise exc

    return _boom


def _gpu(util: float, power_w: float = 100.0) -> GpuState:
    return GpuState(
        name="NVIDIA GeForce RTX 3070 Laptop GPU",
        utilization_pct=util,
        temperature_c=70.0,
        power_w=power_w,
        power_limit_w=125.0,
        clock_mhz=1500.0,
        memory_clock_mhz=6000.0,
        vram_used_mb=4000.0,
        vram_total_mb=8192.0,
        available=True,
    )


def _sensors(*, prochot: bool = False, bdprochot: bool = False) -> SensorSnapshot:
    return SensorSnapshot(
        available=True,
        cpu_temp_c=75.0,
        cpu_package_power_w=45.0,
        core_clocks_mhz=[4500.0],
        prochot=prochot,
        bdprochot=bdprochot,
        thermal_status_2=False,
        gpu_temp_c=70.0,
        gpu_power_w=100.0,
        vrm_temp_c=65.0,
        motherboard_temp_c=55.0,
    )


def _procs(*pairs: tuple[str, float]) -> list[ProcessInfo]:
    return [
        ProcessInfo(pid=1000 + i, name=name, cpu_percent=pct, rss_mb=512.0)
        for i, (name, pct) in enumerate(pairs)
    ]


def _install(
    monkeypatch: pytest.MonkeyPatch,
    *,
    gpu=None,
    sensors=None,
    procs=None,
    logical_cpus=None,
) -> _FakeClock:
    """Patch the clock and all three adapters at the sampler's own seams."""
    clock = _FakeClock()
    monkeypatch.setattr("wgo.diagnosis.sampler._now", clock.now)
    monkeypatch.setattr("wgo.diagnosis.sampler._sleep", clock.sleep)
    monkeypatch.setattr(
        "wgo.diagnosis.sampler.get_gpu_state_or_unavailable",
        gpu if gpu is not None else _script([_gpu(50.0)]),
    )
    monkeypatch.setattr(
        "wgo.diagnosis.sampler.read_sensors",
        sensors if sensors is not None else _script([_sensors()]),
    )
    monkeypatch.setattr(
        "wgo.diagnosis.sampler.top_consumers",
        (lambda n=5: procs()) if procs is not None else (lambda n=5: _procs()),
    )
    readings = logical_cpus or _script([[4.0, 21.0]])
    monkeypatch.setattr(
        "wgo.system.processes.psutil.cpu_percent",
        lambda *, interval, percpu: readings(),
    )
    return clock


# --------------------------------------------------------------------------
# Aggregation
# --------------------------------------------------------------------------


def test_aggregates_multiple_reads_into_min_avg_max(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """>= 2 reads collapse into one LiveSample with correct min/avg/max.

    The reads are deliberately ASYMMETRIC (10/20/90). A symmetric fixture such
    as 30/60/90 cannot tell a true mean apart from the mean of the endpoints,
    the median, or the midrange — they all land on 60. Here every one of those
    wrong answers is a different number: true mean 40, endpoint mean 50,
    median 20, midrange 50.
    """
    _install(
        monkeypatch,
        gpu=_script([_gpu(10.0), _gpu(20.0), _gpu(90.0)]),
    )

    sample = take_live_sample(duration_s=1.0, interval_s=0.5)

    assert isinstance(sample, LiveSample)
    assert sample.samples_taken == 3
    assert sample.gpu_util_min == 10.0
    assert sample.gpu_util_avg == 40.0
    assert sample.gpu_util_max == 90.0


def test_gpu_power_is_averaged_over_the_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Power is the true mean of every read, not the endpoints or the peak.

    Asymmetric on purpose (60/60/120 W): true mean 80, endpoint mean 90,
    midrange 90, last-read 120. Only the true mean gives 80.
    """
    _install(
        monkeypatch,
        gpu=_script(
            [
                _gpu(50.0, power_w=60.0),
                _gpu(50.0, power_w=60.0),
                _gpu(50.0, power_w=120.0),
            ]
        ),
    )

    sample = take_live_sample(duration_s=1.0, interval_s=0.5)

    assert sample.samples_taken == 3
    assert sample.gpu_power_avg_w == 80.0


def test_live_sample_is_frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    """The sample the engine consumes must be immutable all the way down —
    a mutable `top_consumer` would leave the aggregate editable in practice."""
    _install(monkeypatch, procs=_script([_procs(("chrome.exe", 44.0))]))

    sample = take_live_sample(duration_s=0.5, interval_s=0.5)

    with pytest.raises((AttributeError, TypeError)):
        sample.gpu_util_avg = 99.0  # type: ignore[misc]

    assert sample.top_consumer is not None
    with pytest.raises((AttributeError, TypeError)):
        sample.top_consumer.peak_cpu_pct = 99.0  # type: ignore[misc]


def test_top_consumer_is_the_process_with_the_highest_peak(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Peak is tracked per process ACROSS the window, not per single read."""
    reads = _script(
        [
            _procs(("chrome.exe", 30.0), ("Discord.exe", 10.0)),
            _procs(("chrome.exe", 12.0), ("Discord.exe", 55.0)),
            _procs(("chrome.exe", 5.0), ("Discord.exe", 8.0)),
        ]
    )
    _install(monkeypatch, procs=reads)

    sample = take_live_sample(duration_s=1.0, interval_s=0.5)

    assert sample.samples_taken == 3
    assert sample.top_consumer == TopConsumer(name="Discord.exe", peak_cpu_pct=55.0)
    assert sample.peak_cpu_thread_pct == 21.0


def test_repeated_reads_fix_the_psutil_cold_start_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US 43: psutil's FIRST cpu_percent read is always 0.0.

    A single-shot sampler would report 0% CPU and the engine would miss every
    CPU bottleneck. Sampling repeatedly across the window is what makes the
    real value observable, so the aggregate must reflect the later reads.
    """
    reads = _script(
        [
            _procs(("Fortnite.exe", 0.0), ("chrome.exe", 0.0)),  # cold start
            _procs(("Fortnite.exe", 82.0), ("chrome.exe", 4.0)),
            _procs(("Fortnite.exe", 78.0), ("chrome.exe", 6.0)),
        ]
    )
    _install(monkeypatch, procs=reads)
    per_cpu = _script([[100.0, 100.0], [7.0, 36.0], [14.0, 8.0]])

    def cpu_percent(*, interval, percpu):
        assert interval is None and percpu
        return per_cpu()

    monkeypatch.setattr("wgo.system.processes.psutil.cpu_percent", cpu_percent)

    sample = take_live_sample(duration_s=1.0, interval_s=0.5)

    assert sample.samples_taken >= 2
    assert sample.peak_cpu_thread_pct == 36.0
    assert sample.top_consumer is not None
    assert sample.top_consumer.name == "Fortnite.exe"


# --------------------------------------------------------------------------
# Throttling flags — sticky across the window
# --------------------------------------------------------------------------


def test_any_prochot_true_when_set_in_any_single_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install(
        monkeypatch,
        sensors=_script(
            [
                _sensors(prochot=False),
                _sensors(prochot=True),
                _sensors(prochot=False),
            ]
        ),
    )

    sample = take_live_sample(duration_s=1.0, interval_s=0.5)

    assert sample.samples_taken == 3
    assert sample.any_prochot is True
    assert sample.any_bdprochot is False


def test_any_bdprochot_true_when_set_in_any_single_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install(
        monkeypatch,
        sensors=_script([_sensors(bdprochot=False), _sensors(bdprochot=True)]),
    )

    sample = take_live_sample(duration_s=0.5, interval_s=0.5)

    assert sample.any_bdprochot is True
    assert sample.any_prochot is False


def test_flags_false_when_never_set(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, sensors=_script([_sensors()]))

    sample = take_live_sample(duration_s=1.0, interval_s=0.5)

    assert sample.any_prochot is False
    assert sample.any_bdprochot is False


def test_missing_individual_flag_stays_unknown_in_report(monkeypatch: pytest.MonkeyPatch) -> None:
    from wgo.diagnosis.reporter import format_live_sample, unobserved_inputs

    _install(monkeypatch, sensors=_script([SensorSnapshot(available=True, prochot=False)]))
    sample = take_live_sample(duration_s=0.5, interval_s=0.5)
    assert "PROCHOT no / BDPROCHOT unavailable" in format_live_sample(sample)
    assert any("BDPROCHOT" in item for item in unobserved_inputs(sample, "dgpu", game_running=True))


# --------------------------------------------------------------------------
# INV-SAMPLE-1 — 10 s default window, mocked clock, never oversleeps
# --------------------------------------------------------------------------


def test_default_window_is_ten_seconds_and_never_waits_for_real(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-SAMPLE-1: the default window is 10 s of *sampled* time.

    The fake clock must advance exactly 10 s while real wall-clock time
    stays near zero — proving the production loop is driven by the clock
    seam, not by a hard-coded real sleep.
    """
    clock = _install(monkeypatch)

    real_start = time.monotonic()
    sample = take_live_sample()
    real_elapsed = time.monotonic() - real_start

    assert clock.t == pytest.approx(10.0)
    assert sum(clock.sleeps) == pytest.approx(10.0)
    assert sample.samples_taken == 21  # reads at t = 0.0, 0.5, ... 10.0
    assert real_elapsed < 1.0


def test_never_sleeps_past_the_requested_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-SAMPLE-1's '+ <= 3 s processing' budget: the last interval is
    clamped to whatever is left, so a window is never overshot."""
    clock = _install(monkeypatch)

    take_live_sample(duration_s=1.2, interval_s=0.5)

    assert sum(clock.sleeps) == pytest.approx(1.2)
    assert clock.t <= 1.2


def test_zero_duration_still_takes_one_read(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _install(monkeypatch)

    sample = take_live_sample(duration_s=0.0, interval_s=0.5)

    assert sample.samples_taken == 1
    assert clock.sleeps == []
    assert not sample.logical_cpu_available


def test_slow_probe_is_not_restarted_when_it_cannot_fit_in_the_window(monkeypatch):
    clock = _install(monkeypatch)

    def unavailable():
        clock.t += 2.0
        return SensorSnapshot.unavailable()

    monkeypatch.setattr("wgo.diagnosis.sampler.read_sensors", unavailable)
    sample = take_live_sample(duration_s=6, interval_s=0.5)
    assert sample.samples_taken == 2
    assert clock.t == pytest.approx(6.0)


def test_negative_duration_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch)

    with pytest.raises(ValueError, match="duration_s"):
        take_live_sample(duration_s=-1.0)


def test_non_positive_interval_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """A zero/negative interval would spin forever — reject it loudly rather
    than hang the diagnosis."""
    _install(monkeypatch)

    with pytest.raises(ValueError, match="interval_s"):
        take_live_sample(duration_s=1.0, interval_s=0.0)


# --------------------------------------------------------------------------
# INV-FAIL-NVML / INV-FAIL-HWINFO — a missing source degrades, never crashes
# --------------------------------------------------------------------------


def test_nvml_unavailable_flags_source_but_others_still_aggregate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-FAIL-NVML: no GPU telemetry, but HWiNFO and psutil still land."""
    _install(
        monkeypatch,
        gpu=_script([GpuState.unavailable()]),
        sensors=_script([_sensors(prochot=True)]),
        procs=_script([_procs(("chrome.exe", 44.0))]),
    )

    sample = take_live_sample(duration_s=1.0, interval_s=0.5)

    assert sample.nvml_available is False
    assert sample.hwinfo_available is True
    assert sample.psutil_available is True
    assert sample.any_prochot is True
    assert sample.peak_cpu_thread_pct == 21.0
    assert sample.gpu_util_avg == -1.0
    assert sample.gpu_power_avg_w == -1.0


def test_hwinfo_unavailable_flags_source_but_others_still_aggregate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-FAIL-HWINFO: no thermals, but GPU and psutil still land."""
    _install(
        monkeypatch,
        gpu=_script([_gpu(88.0)]),
        sensors=_script([SensorSnapshot.unavailable()]),
        procs=_script([_procs(("chrome.exe", 44.0))]),
    )

    sample = take_live_sample(duration_s=1.0, interval_s=0.5)

    assert sample.hwinfo_available is False
    assert sample.nvml_available is True
    assert sample.psutil_available is True
    assert sample.gpu_util_max == 88.0
    assert sample.any_prochot is False
    assert sample.any_bdprochot is False


def test_partially_available_nvml_still_aggregates_the_good_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A driver hiccup mid-window must not poison min/avg/max with -1
    sentinels — only real reads are aggregated."""
    _install(
        monkeypatch,
        gpu=_script([_gpu(40.0), GpuState.unavailable(), _gpu(80.0)]),
    )

    sample = take_live_sample(duration_s=1.0, interval_s=0.5)

    assert sample.nvml_available is True
    assert sample.gpu_util_min == 40.0
    assert sample.gpu_util_max == 80.0
    assert sample.gpu_util_avg == 60.0


def test_nvml_raising_degrades_instead_of_crashing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install(
        monkeypatch,
        gpu=_raiser(RuntimeError("driver exploded")),
        procs=_script([_procs(("chrome.exe", 33.0))]),
    )

    sample = take_live_sample(duration_s=0.5, interval_s=0.5)

    assert sample.nvml_available is False
    assert sample.psutil_available is True
    assert sample.peak_cpu_thread_pct == 21.0


def test_hwinfo_raising_degrades_instead_of_crashing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install(
        monkeypatch,
        gpu=_script([_gpu(70.0)]),
        sensors=_raiser(OSError("socket died")),
    )

    sample = take_live_sample(duration_s=0.5, interval_s=0.5)

    assert sample.hwinfo_available is False
    assert sample.nvml_available is True
    assert sample.gpu_util_max == 70.0


def test_process_list_failure_preserves_logical_cpu_readings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install(
        monkeypatch,
        gpu=_script([_gpu(70.0)]),
        procs=_raiser(RuntimeError("psutil exploded")),
    )

    sample = take_live_sample(duration_s=0.5, interval_s=0.5)

    assert sample.psutil_available is False
    assert sample.top_consumer is None
    assert sample.peak_cpu_thread_pct == 21.0
    assert sample.nvml_available is True


def test_every_source_down_still_returns_a_sample(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Worst case: nothing is readable. The sampler must still return a
    well-formed LiveSample so the engine can run the degraded pass."""
    _install(
        monkeypatch,
        gpu=_raiser(RuntimeError("no gpu")),
        sensors=_raiser(OSError("no hwinfo")),
        procs=_raiser(RuntimeError("no psutil")),
        logical_cpus=_raiser(OSError("no CPU counters")),
    )

    sample = take_live_sample(duration_s=1.0, interval_s=0.5)

    assert isinstance(sample, LiveSample)
    assert sample.samples_taken == 3
    assert sample.nvml_available is False
    assert sample.hwinfo_available is False
    assert sample.psutil_available is False
    assert sample.gpu_util_min == -1.0
    assert sample.gpu_util_avg == -1.0
    assert sample.gpu_util_max == -1.0
    assert sample.gpu_power_avg_w == -1.0
    assert sample.peak_cpu_thread_pct == -1.0
    assert sample.top_consumer is None
    assert sample.any_prochot is False
    assert sample.any_bdprochot is False


def test_empty_process_list_is_available_but_has_no_top_consumer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """psutil answering with nothing is a successful read, not an outage."""
    _install(monkeypatch, procs=_script([[]]))

    sample = take_live_sample(duration_s=0.5, interval_s=0.5)

    assert sample.psutil_available is True
    assert sample.top_consumer is None
    assert sample.peak_cpu_thread_pct == 21.0


def test_idle_time_never_takes_a_spot_in_the_top_cpu_processes(monkeypatch) -> None:
    from wgo.system.processes import top_consumers

    rows = [
        ProcessInfo(pid=0, name="System Idle Process", cpu_percent=972.0, rss_mb=0.0),
        ProcessInfo(pid=15, name="helper.exe", cpu_percent=20.0, rss_mb=2.0),
    ]
    assert [p.pid for p in top_consumers(1, processes=rows)] == [15]


def test_sampler_uses_the_crash_safe_nvml_entry_point() -> None:
    """Regression guard for INV-FAIL-NVML: the sampler must bind the
    caller-safe `get_gpu_state_or_unavailable`, not the raw `get_gpu_state`
    (which deliberately lets AttributeError surface)."""
    from wgo.diagnosis import sampler
    from wgo.gpu import nvml

    assert sampler.get_gpu_state_or_unavailable is nvml.get_gpu_state_or_unavailable
