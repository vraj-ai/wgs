"""Slice 4 RED tests: diagnosis engine.

Pure function over data — feed it a synthetic SensorSnapshot, get back a
list of Bottleneck findings. No real hardware touched.

Slice 15 extends this with WRONG_GPU / VSYNC findings and symptom ranking.
All Slice 15 inputs are synthetic `LiveSample` values — the sampler itself is
never invoked, so no hardware and no 10 s wait.
"""

from __future__ import annotations

import pytest

from wgo.diagnosis.engine import BottleneckKind, diagnose
from wgo.profiles import GameProfile


def _profile(name="Fortnite") -> GameProfile:
    return GameProfile(name=name, exe_path="C:/games/fn.exe")


def test_clean_system_yields_no_findings() -> None:
    from types import SimpleNamespace

    system_state = SimpleNamespace(
        on_battery=False,
        power_plan_name="High Performance",
        top_cpu_consumer=None,
        top_consumers=[],
    )
    from wgo.gpu.nvml import GpuState
    from wgo.sensors.hwinfo import SensorSnapshot

    gpu = GpuState(
        name="RTX 3070",
        utilization_pct=95.0,
        temperature_c=70.0,
        power_w=100.0,
        power_limit_w=125.0,
        clock_mhz=1500.0,
        memory_clock_mhz=6000.0,
        vram_used_mb=4000.0,
        vram_total_mb=8192.0,
        available=True,
    )
    sensors = SensorSnapshot(
        available=True,
        cpu_temp_c=65.0,
        cpu_package_power_w=45.0,
        core_clocks_mhz=[4500.0],
        prochot=False,
        bdprochot=False,
        thermal_status_2=False,
        gpu_temp_c=70.0,
        gpu_power_w=100.0,
        vrm_temp_c=60.0,
        motherboard_temp_c=50.0,
    )

    findings = diagnose(_profile(), system_state, gpu, sensors, top_thread_pct=40.0)
    assert findings == []


def test_cpu_bottleneck_flagged_when_gpu_low_and_cpu_high() -> None:
    from types import SimpleNamespace

    system_state = SimpleNamespace(
        on_battery=False,
        power_plan_name="High Performance",
        top_cpu_consumer=None,
        top_consumers=[],
    )
    from wgo.gpu.nvml import GpuState
    from wgo.sensors.hwinfo import SensorSnapshot

    gpu = GpuState(
        name="RTX 3070",
        utilization_pct=50.0,
        temperature_c=60.0,
        power_w=60.0,
        power_limit_w=125.0,
        clock_mhz=1500.0,
        memory_clock_mhz=6000.0,
        vram_used_mb=2000.0,
        vram_total_mb=8192.0,
        available=True,
    )
    sensors = SensorSnapshot(
        available=True,
        cpu_temp_c=70.0,
        cpu_package_power_w=45.0,
        core_clocks_mhz=[4500.0],
        prochot=False,
        bdprochot=False,
        thermal_status_2=False,
        gpu_temp_c=60.0,
        gpu_power_w=60.0,
        vrm_temp_c=65.0,
        motherboard_temp_c=55.0,
    )

    findings = diagnose(_profile(), system_state, gpu, sensors, top_thread_pct=95.0)
    cpu = [f for f in findings if f.kind == BottleneckKind.CPU]
    assert len(cpu) == 1
    assert "cpu" in cpu[0].explanation.lower()
    assert any("power" in r.lower() or "plan" in r.lower() for r in cpu[0].recommended_changes)


def test_thermal_throttling_flagged_when_prochot_active() -> None:
    from types import SimpleNamespace

    system_state = SimpleNamespace(
        on_battery=False,
        power_plan_name="High Performance",
        top_cpu_consumer=None,
        top_consumers=[],
    )
    from wgo.gpu.nvml import GpuState
    from wgo.sensors.hwinfo import SensorSnapshot

    gpu = GpuState(
        name="RTX 3070",
        utilization_pct=50.0,
        temperature_c=60.0,
        power_w=60.0,
        power_limit_w=125.0,
        clock_mhz=1500.0,
        memory_clock_mhz=6000.0,
        vram_used_mb=2000.0,
        vram_total_mb=8192.0,
        available=True,
    )
    sensors = SensorSnapshot(
        available=True,
        cpu_temp_c=95.0,
        cpu_package_power_w=45.0,
        core_clocks_mhz=[4500.0],
        prochot=True,
        bdprochot=False,
        thermal_status_2=False,
        gpu_temp_c=60.0,
        gpu_power_w=60.0,
        vrm_temp_c=65.0,
        motherboard_temp_c=55.0,
    )

    findings = diagnose(_profile(), system_state, gpu, sensors, top_thread_pct=70.0)
    thermal = [f for f in findings if f.kind == BottleneckKind.THERMAL]
    assert len(thermal) == 1
    assert "PROCHOT" in thermal[0].explanation or "thermal" in thermal[0].explanation.lower()


def test_power_throttling_flagged_when_on_battery() -> None:
    from types import SimpleNamespace

    system_state = SimpleNamespace(
        on_battery=True,
        power_plan_name="Balanced",
        top_cpu_consumer=None,
        top_consumers=[],
    )
    from wgo.gpu.nvml import GpuState
    from wgo.sensors.hwinfo import SensorSnapshot

    gpu = GpuState(
        name="RTX 3070",
        utilization_pct=40.0,
        temperature_c=60.0,
        power_w=40.0,
        power_limit_w=125.0,
        clock_mhz=1500.0,
        memory_clock_mhz=6000.0,
        vram_used_mb=2000.0,
        vram_total_mb=8192.0,
        available=True,
    )
    sensors = SensorSnapshot(
        available=True,
        cpu_temp_c=70.0,
        cpu_package_power_w=25.0,
        core_clocks_mhz=[2500.0],
        prochot=False,
        bdprochot=False,
        thermal_status_2=False,
        gpu_temp_c=60.0,
        gpu_power_w=40.0,
        vrm_temp_c=65.0,
        motherboard_temp_c=55.0,
    )

    findings = diagnose(_profile(), system_state, gpu, sensors, top_thread_pct=70.0)
    power = [f for f in findings if f.kind == BottleneckKind.POWER]
    assert len(power) == 1
    assert "battery" in power[0].explanation.lower()


def test_background_hog_flagged_when_non_game_process_high_cpu() -> None:
    from types import SimpleNamespace

    system_state = SimpleNamespace(
        on_battery=False,
        power_plan_name="High Performance",
        top_cpu_consumer="EpicGamesLauncher.exe",
        top_consumers=[
            SimpleNamespace(pid=1000, name="EpicGamesLauncher.exe", cpu_percent=30.0, rss_mb=512.0),
        ],
    )
    from wgo.gpu.nvml import GpuState
    from wgo.sensors.hwinfo import SensorSnapshot

    gpu = GpuState(
        name="RTX 3070",
        utilization_pct=70.0,
        temperature_c=65.0,
        power_w=80.0,
        power_limit_w=125.0,
        clock_mhz=1500.0,
        memory_clock_mhz=6000.0,
        vram_used_mb=3000.0,
        vram_total_mb=8192.0,
        available=True,
    )
    sensors = SensorSnapshot(
        available=True,
        cpu_temp_c=70.0,
        cpu_package_power_w=45.0,
        core_clocks_mhz=[4500.0],
        prochot=False,
        bdprochot=False,
        thermal_status_2=False,
        gpu_temp_c=65.0,
        gpu_power_w=80.0,
        vrm_temp_c=65.0,
        motherboard_temp_c=55.0,
    )

    findings = diagnose(_profile(), system_state, gpu, sensors, top_thread_pct=60.0)
    hogs = [f for f in findings if f.kind == BottleneckKind.BACKGROUND_HOG]
    assert len(hogs) == 1
    assert "EpicGamesLauncher" in hogs[0].explanation


# ---------------------------------------------------------------------------
# Slice 15 — WRONG_GPU + VSYNC + symptom ranking
# ---------------------------------------------------------------------------


def _system_state(**overrides):
    from types import SimpleNamespace

    defaults = {
        "on_battery": False,
        "power_plan_name": "High Performance",
        "top_cpu_consumer": None,
        "top_consumers": [],
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _gpu(**overrides):
    from wgo.gpu.nvml import GpuState

    defaults = {
        "name": "RTX 3070",
        "utilization_pct": 95.0,
        "temperature_c": 70.0,
        "power_w": 100.0,
        "power_limit_w": 125.0,
        "clock_mhz": 1500.0,
        "memory_clock_mhz": 6000.0,
        "vram_used_mb": 4000.0,
        "vram_total_mb": 8192.0,
        "available": True,
    }
    defaults.update(overrides)
    return GpuState(**defaults)


def _sensors(**overrides):
    from wgo.sensors.hwinfo import SensorSnapshot

    defaults = {
        "available": True,
        "cpu_temp_c": 65.0,
        "cpu_package_power_w": 45.0,
        "core_clocks_mhz": [4500.0],
        "prochot": False,
        "bdprochot": False,
        "thermal_status_2": False,
        "gpu_temp_c": 70.0,
        "gpu_power_w": 100.0,
        "vrm_temp_c": 60.0,
        "motherboard_temp_c": 50.0,
    }
    defaults.update(overrides)
    return SensorSnapshot(**defaults)


def _sample(**overrides):
    """A synthetic LiveSample. Defaults: every source available, GPU pegged."""
    from wgo.diagnosis.sampler import LiveSample

    defaults = {
        "gpu_util_min": 94.0,
        "gpu_util_avg": 97.0,
        "gpu_util_max": 99.0,
        "gpu_power_avg_w": 100.0,
        "peak_cpu_thread_pct": 40.0,
        "any_prochot": False,
        "any_bdprochot": False,
        "top_consumer": None,
        "samples_taken": 20,
        "nvml_available": True,
        "hwinfo_available": True,
        "psutil_available": True,
    }
    defaults.update(overrides)
    return LiveSample(**defaults)


def _unavailable_sample(**overrides):
    """A LiveSample where every source failed — all numerics are the -1.0 sentinel."""
    return _sample(
        gpu_util_min=-1.0,
        gpu_util_avg=-1.0,
        gpu_util_max=-1.0,
        gpu_power_avg_w=-1.0,
        peak_cpu_thread_pct=-1.0,
        nvml_available=False,
        hwinfo_available=False,
        psutil_available=False,
        **overrides,
    )


def test_prochot_during_sample_is_explained_even_after_the_cpu_cools() -> None:
    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(),
        _sensors(cpu_temp_c=50.5),
        live_sample=_sample(any_prochot=True),
    )
    thermal = [f for f in findings if f.kind == BottleneckKind.THERMAL]
    assert len(thermal) == 1
    assert thermal[0].severity == "critical"
    assert "PROCHOT" in thermal[0].explanation
    assert "during the live sample" in thermal[0].explanation
    assert "is ACTIVE" not in thermal[0].explanation
    assert "50.5" not in thermal[0].explanation


def test_each_sampled_thermal_flag_survives_a_failed_final_hwinfo_read() -> None:
    from wgo.sensors.hwinfo import SensorSnapshot

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(),
        SensorSnapshot.unavailable(),
        live_sample=_sample(any_prochot=True, any_bdprochot=True),
    )
    thermal = [f.explanation for f in findings if f.kind == BottleneckKind.THERMAL]
    assert [explanation.split()[0] for explanation in thermal] == ["PROCHOT", "BDPROCHOT"]
    assert all("during the live sample" in explanation for explanation in thermal)
    assert all("°C" not in explanation for explanation in thermal)


@pytest.mark.parametrize("hwinfo_available, sampled_prochot", [(False, True), (True, False)])
def test_current_bdprochot_survives_and_counts_once(
    hwinfo_available: bool,
    sampled_prochot: bool,
) -> None:
    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(),
        _sensors(bdprochot=True, vrm_temp_c=93.0),
        live_sample=_sample(
            hwinfo_available=hwinfo_available,
            any_bdprochot=True,
            any_prochot=sampled_prochot,
        ),
    )
    thermal = [f.explanation for f in findings if f.kind == BottleneckKind.THERMAL]
    assert len(thermal) == 1
    assert "BDPROCHOT is ACTIVE" in thermal[0]
    assert "93.0°C" in thermal[0]


def test_only_other_busy_processes_are_reported_as_background_hogs() -> None:
    profile = GameProfile(name="Fortnite", exe_path=r"C:\Games\FortniteClient.exe")
    state = _system_state(
        top_consumers=[
            _system_state(pid=0, name="System Idle Process", cpu_percent=900),
            _system_state(pid=123, name="FORTNITECLIENT.EXE", cpu_percent=280),
            _system_state(pid=42, name="<unknown>", cpu_percent=110),
            _system_state(pid=555, name="MsMpEng.exe", cpu_percent=65),
        ]
    )
    findings = diagnose(profile, state, _gpu(), _sensors(), game_pid=42)
    hogs = [f for f in findings if f.kind == BottleneckKind.BACKGROUND_HOG]
    assert len(hogs) == 1
    assert "MsMpEng.exe" in hogs[0].explanation
    advice = " ".join(hogs[0].recommended_changes).casefold()
    assert "task manager" in advice
    assert all(action not in advice for action in ["close", "priority", "startup", "disable"])


def test_symptom_enum_exposes_the_four_documented_symptoms() -> None:
    """Slice 16 drives the CLI picker off these — the values are the CLI spellings."""
    from wgo.diagnosis.engine import Symptom

    assert {s.value for s in Symptom} == {
        "fps-low",
        "stutter",
        "wasted-power",
        "gpu-underused",
    }


def test_wrong_gpu_flagged_critical_when_process_runs_on_igpu() -> None:
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(utilization_pct=5.0),
        _sensors(),
        live_sample=_sample(gpu_util_avg=5.0, gpu_util_min=3.0, gpu_util_max=8.0),
        symptom=Symptom.GPU_UNDERUSED,
        process_gpu="igpu",
    )
    wrong = [f for f in findings if f.kind == BottleneckKind.WRONG_GPU]
    assert len(wrong) == 1
    assert wrong[0].severity == "critical"
    assert "integrated" in wrong[0].explanation.lower()


def test_wrong_gpu_recommends_the_safe_fix_gpu_preference_change() -> None:
    """ADR 0006: per-app GPU preference is in the safe-fix set, so recommend it."""
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(utilization_pct=5.0),
        _sensors(),
        live_sample=_sample(gpu_util_avg=5.0),
        symptom=Symptom.GPU_UNDERUSED,
        process_gpu="igpu",
    )
    wrong = [f for f in findings if f.kind == BottleneckKind.WRONG_GPU][0]
    recommendations = " ".join(wrong.recommended_changes).lower()
    assert "gpu preference" in recommendations
    assert "high-performance" in recommendations


def test_apply_recommendations_preserve_the_exact_powershell_game_argument() -> None:
    profile = _profile("-King's Quest")
    findings = diagnose(
        profile,
        _system_state(power_plan_name="Balanced"),
        _gpu(),
        _sensors(),
        live_sample=_sample(),
        process_gpu="igpu",
    )
    commands = [
        suggestion
        for finding in findings
        for suggestion in finding.recommended_changes
        if "wgo apply" in suggestion
    ]
    assert len(commands) == 3
    assert all("wgo apply -- '-King''s Quest'" in suggestion for suggestion in commands)


def test_quoted_game_title_preserves_native_windows_argv() -> None:
    from subprocess import list2cmdline

    from wgo.cli_text import game_command

    name = 'Quest "Reborn"'
    command = game_command("apply", name)
    prefix = "Start-Process wgo -NoNewWindow -Wait -ArgumentList "
    assert command.startswith(prefix)
    arguments = command.removeprefix(prefix).strip("'")
    assert arguments == list2cmdline(["apply", "--", name])


def test_wrong_gpu_not_flagged_when_process_runs_on_dgpu() -> None:
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(),
        _sensors(),
        live_sample=_sample(),
        symptom=Symptom.GPU_UNDERUSED,
        process_gpu="dgpu",
    )
    assert [f for f in findings if f.kind == BottleneckKind.WRONG_GPU] == []


def test_wrong_gpu_not_flagged_when_process_gpu_is_unknown() -> None:
    """`unknown` means we failed to OBSERVE, not that the iGPU is in use.

    `get_process_gpu` returns "unknown" on AccessDenied, which is the common
    case for an un-elevated diagnosis (INV-SEC-1). Flagging critical there
    would fire a false alarm on most real runs.
    """
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(utilization_pct=5.0),
        _sensors(),
        live_sample=_sample(gpu_util_avg=5.0),
        symptom=Symptom.GPU_UNDERUSED,
        process_gpu="unknown",
    )
    assert [f for f in findings if f.kind == BottleneckKind.WRONG_GPU] == []
    assert [f for f in findings if f.severity == "critical"] == []


def test_vsync_flagged_for_uncapped_game_under_wasted_power() -> None:
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(),
        _sensors(),
        live_sample=_sample(),
        symptom=Symptom.WASTED_POWER,
        process_gpu="dgpu",
    )
    vsync = [f for f in findings if f.kind == BottleneckKind.VSYNC]
    assert len(vsync) == 1
    assert "check your in-game fps" in vsync[0].explanation.lower()
    recommendations = " ".join(vsync[0].recommended_changes).lower()
    assert "rtss" in recommendations
    assert "refresh" in recommendations


def test_vsync_not_flagged_when_a_frame_cap_is_already_configured() -> None:
    from wgo.diagnosis.engine import Symptom

    capped = GameProfile(name="Fortnite", exe_path="C:/games/fn.exe", frame_cap=144)
    findings = diagnose(
        capped,
        _system_state(),
        _gpu(),
        _sensors(),
        live_sample=_sample(),
        symptom=Symptom.WASTED_POWER,
        process_gpu="dgpu",
    )
    assert [f for f in findings if f.kind == BottleneckKind.VSYNC] == []


def test_vsync_not_flagged_when_gpu_is_not_pegged() -> None:
    """An uncapped game that isn't saturating the GPU is not wasting power."""
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(utilization_pct=45.0),
        _sensors(),
        live_sample=_sample(gpu_util_min=40.0, gpu_util_avg=45.0, gpu_util_max=50.0),
        symptom=Symptom.WASTED_POWER,
        process_gpu="dgpu",
    )
    assert [f for f in findings if f.kind == BottleneckKind.VSYNC] == []


def test_vsync_not_flagged_without_a_live_sample() -> None:
    """No live telemetry ⇒ no fps/util signature ⇒ no VSYNC claim (and no regression)."""
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(),
        _sensors(),
        symptom=Symptom.WASTED_POWER,
    )
    assert [f for f in findings if f.kind == BottleneckKind.VSYNC] == []


def test_vsync_not_flagged_when_nvml_was_unavailable_for_the_whole_window() -> None:
    """The -1.0 sentinel must never be read as a utilization number."""
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(),
        _sensors(),
        live_sample=_unavailable_sample(),
        symptom=Symptom.WASTED_POWER,
        process_gpu="dgpu",
    )
    assert [f for f in findings if f.kind == BottleneckKind.VSYNC] == []


def test_cpu_finding_uses_the_sample_peak_thread_over_the_single_shot_read() -> None:
    """`peak_cpu_thread_pct` maps onto `top_thread_pct` and beats the cold-start read."""
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(utilization_pct=50.0),
        _sensors(),
        top_thread_pct=0.0,  # psutil cold-start zero
        live_sample=_sample(
            gpu_util_min=45.0,
            gpu_util_avg=50.0,
            gpu_util_max=55.0,
            peak_cpu_thread_pct=97.0,
        ),
        symptom=Symptom.GPU_UNDERUSED,
        process_gpu="dgpu",
    )
    cpu = [f for f in findings if f.kind == BottleneckKind.CPU]
    assert len(cpu) == 1
    assert "97" in cpu[0].explanation


def test_cpu_finding_falls_back_to_top_thread_pct_when_psutil_was_unavailable() -> None:
    """psutil down ⇒ peak_cpu_thread_pct is -1.0; the caller's value must still count."""
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(utilization_pct=50.0),
        _sensors(),
        top_thread_pct=95.0,
        live_sample=_sample(
            gpu_util_min=45.0,
            gpu_util_avg=50.0,
            gpu_util_max=55.0,
            peak_cpu_thread_pct=-1.0,
            psutil_available=False,
        ),
        symptom=Symptom.GPU_UNDERUSED,
        process_gpu="dgpu",
    )
    assert [f for f in findings if f.kind == BottleneckKind.CPU] != []


def test_cpu_finding_not_invented_from_the_gpu_sentinel_when_nvml_unavailable() -> None:
    """With NVML down the engine must fall back to `gpu.utilization_pct`, not -1.0.

    A naive `gpu_util_avg < 70` test would read the -1.0 sentinel as "GPU idle"
    and invent a CPU bottleneck for a GPU that is actually pegged at 95%.
    """
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(),
        _gpu(utilization_pct=95.0),
        _sensors(),
        top_thread_pct=95.0,
        live_sample=_unavailable_sample(),
        symptom=Symptom.GPU_UNDERUSED,
        process_gpu="dgpu",
    )
    assert [f for f in findings if f.kind == BottleneckKind.CPU] == []


def test_wasted_power_symptom_ranks_the_cap_finding_first() -> None:
    from wgo.diagnosis.engine import Symptom

    findings = diagnose(
        _profile(),
        _system_state(on_battery=True, power_plan_name="Balanced"),
        _gpu(),
        _sensors(prochot=True, cpu_temp_c=95.0),
        live_sample=_sample(),
        symptom=Symptom.WASTED_POWER,
        process_gpu="igpu",
    )
    kinds = [f.kind for f in findings]
    assert BottleneckKind.VSYNC in kinds
    assert kinds[0] == BottleneckKind.VSYNC


def test_gpu_underused_symptom_ranks_wrong_gpu_then_cpu_first() -> None:
    from wgo.diagnosis.engine import Symptom

    state = _system_state(
        power_plan_name="Balanced",
        top_consumers=[_system_state(pid=1000, name="Chrome.exe", cpu_percent=35.0)],
    )
    findings = diagnose(
        _profile(),
        state,
        _gpu(utilization_pct=20.0),
        _sensors(),
        live_sample=_sample(
            gpu_util_min=15.0,
            gpu_util_avg=20.0,
            gpu_util_max=25.0,
            peak_cpu_thread_pct=98.0,
        ),
        symptom=Symptom.GPU_UNDERUSED,
        process_gpu="igpu",
    )
    kinds = [f.kind for f in findings]
    assert kinds[0] == BottleneckKind.WRONG_GPU
    assert kinds[1] == BottleneckKind.CPU
    # the rest are still reported, just lower
    assert BottleneckKind.BACKGROUND_HOG in kinds
    assert BottleneckKind.POWER in kinds


def test_ranking_is_stable_within_one_relevance_tier() -> None:
    """Hogs stay in detection order — ranking reorders tiers, not peers.

    The fixture is deliberately adversarial: the expected order Zoom → Steam →
    Ant matches none of the comparators a buggy sort might accidentally use.
    Alphabetically it is Ant/Steam/Zoom; by CPU share Ant(35) → Zoom(30) →
    Steam(25); by explanation length Ant(7) → Zoom(8) → Steam(9); and reversed
    detection order is Ant → Steam → Zoom. Only a genuinely stable sort on the
    relevance key alone reproduces the input order.
    """
    from wgo.diagnosis.engine import Symptom

    state = _system_state(
        top_consumers=[
            _system_state(pid=1, name="Zoom.exe", cpu_percent=30.0),
            _system_state(pid=2, name="Steam.exe", cpu_percent=25.0),
            _system_state(pid=3, name="Ant.exe", cpu_percent=35.0),
        ],
    )
    findings = diagnose(
        _profile(),
        state,
        _gpu(),
        _sensors(),
        live_sample=_sample(),
        symptom=Symptom.STUTTER,
        process_gpu="dgpu",
    )
    hogs = [f for f in findings if f.kind == BottleneckKind.BACKGROUND_HOG]
    assert len(hogs) == 3
    assert "Zoom.exe" in hogs[0].explanation
    assert "Steam.exe" in hogs[1].explanation
    assert "Ant.exe" in hogs[2].explanation


def test_findings_keep_detection_order_when_no_symptom_is_given() -> None:
    """Backward compatibility: no symptom ⇒ the pre-Slice-15 ordering, untouched."""
    state = _system_state(
        on_battery=True,
        power_plan_name="Balanced",
        top_consumers=[_system_state(pid=1, name="Chrome.exe", cpu_percent=35.0)],
    )
    findings = diagnose(
        _profile(),
        state,
        _gpu(utilization_pct=50.0),
        _sensors(prochot=True, cpu_temp_c=95.0),
        top_thread_pct=95.0,
    )
    kinds = [f.kind for f in findings]
    assert kinds == [
        BottleneckKind.THERMAL,
        BottleneckKind.POWER,
        BottleneckKind.CPU,
        BottleneckKind.BACKGROUND_HOG,
    ]


def test_existing_findings_survive_the_new_arguments() -> None:
    """No regression: thermal/power/CPU/hog still fire with Slice 15 args supplied."""
    from wgo.diagnosis.engine import Symptom

    state = _system_state(
        on_battery=True,
        power_plan_name="Balanced",
        top_consumers=[_system_state(pid=1, name="Chrome.exe", cpu_percent=35.0)],
    )
    findings = diagnose(
        _profile(),
        state,
        _gpu(utilization_pct=50.0),
        _sensors(prochot=True, cpu_temp_c=95.0),
        live_sample=_sample(
            gpu_util_min=45.0,
            gpu_util_avg=50.0,
            gpu_util_max=55.0,
            peak_cpu_thread_pct=95.0,
            any_prochot=True,
        ),
        symptom=Symptom.FPS_LOW,
        process_gpu="dgpu",
    )
    kinds = {f.kind for f in findings}
    assert BottleneckKind.THERMAL in kinds
    assert BottleneckKind.POWER in kinds
    assert BottleneckKind.CPU in kinds
    assert BottleneckKind.BACKGROUND_HOG in kinds


def test_unavailable_gpu_preserves_independent_findings() -> None:
    from wgo.gpu.nvml import GpuState

    state = _system_state(
        on_battery=True,
        top_consumers=[_system_state(name="Other.exe", cpu_percent=30.0)],
    )
    findings = diagnose(
        _profile(),
        state,
        GpuState.unavailable(),
        _sensors(bdprochot=True),
        top_thread_pct=99.0,
        live_sample=_unavailable_sample(),
        process_gpu="igpu",
    )
    assert {f.kind for f in findings if f.severity != "info"} == {
        BottleneckKind.POWER,
        BottleneckKind.BACKGROUND_HOG,
        BottleneckKind.THERMAL,
    }
    assert any("GPU telemetry unavailable" in f.explanation for f in findings)


def test_observed_gpu_window_survives_a_failed_final_nvml_read() -> None:
    from wgo.gpu.nvml import GpuState

    findings = diagnose(
        _profile(),
        _system_state(),
        GpuState.unavailable(),
        _sensors(),
        live_sample=_sample(gpu_util_avg=45.0, peak_cpu_thread_pct=98.0),
        process_gpu="igpu",
    )
    assert {(f.kind, f.severity) for f in findings} == {
        (BottleneckKind.CPU, "warning"),
        (BottleneckKind.WRONG_GPU, "critical"),
    }
    assert all("unavailable" not in f.explanation for f in findings)


def test_unavailable_gpu_reports_unavailability_without_gpu_findings() -> None:
    from wgo.diagnosis.engine import Symptom
    from wgo.gpu.nvml import GpuState

    findings = diagnose(
        _profile(),
        _system_state(),
        GpuState.unavailable(),
        _sensors(),
        live_sample=_unavailable_sample(),
        symptom=Symptom.GPU_UNDERUSED,
        process_gpu="igpu",
    )
    assert len(findings) == 1
    assert findings[0].severity == "info"


def test_bottleneck_stays_frozen() -> None:
    import dataclasses

    import pytest

    from wgo.diagnosis.engine import Bottleneck

    finding = Bottleneck(kind=BottleneckKind.CPU, severity="info", explanation="x")
    with pytest.raises(dataclasses.FrozenInstanceError):
        finding.severity = "critical"  # type: ignore[misc]


def test_diagnose_does_not_mutate_its_inputs() -> None:
    """`diagnose` stays a pure function over data.

    The snapshot must be a *deep copy*. Holding an alias and comparing the
    object to itself is a tautology that passes even if `diagnose` rewrites
    every field of its arguments.
    """
    import copy

    from wgo.diagnosis.engine import Symptom

    state = _system_state(
        top_consumers=[_system_state(pid=1, name="Chrome.exe", cpu_percent=35.0)],
    )
    sample = _sample()
    profile = _profile()
    before_profile = copy.deepcopy(profile)
    before_sample = copy.deepcopy(sample)
    before_consumers = copy.deepcopy(state.top_consumers)
    before_plan = state.power_plan_name

    diagnose(
        profile,
        state,
        _gpu(),
        _sensors(),
        live_sample=sample,
        symptom=Symptom.WASTED_POWER,
        process_gpu="igpu",
    )

    assert profile == before_profile
    assert sample == before_sample
    assert state.top_consumers == before_consumers
    assert state.power_plan_name == before_plan
