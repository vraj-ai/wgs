"""Slice 4 RED tests: diagnosis engine.

Pure function over data — feed it a synthetic SensorSnapshot, get back a
list of Bottleneck findings. No real hardware touched.
"""

from __future__ import annotations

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
