"""Slice 2 RED test: wgo profile prints battery, power plan, and top processes.

This test drives the implementation of `run_profile()`. It uses fake adapters
injected via monkeypatch so no real hardware is touched.
"""

from __future__ import annotations

import pytest

from wgo.cli import main


def _fake_battery():
    from wgo.system.power import BatteryState

    return BatteryState(power_plugged=True, percent=87.0)


def _fake_power_plan():
    from wgo.system.power import PowerPlan

    return PowerPlan(
        guid="381b4222-f694-41f0-9685-ff5bb260df2e",
        name="Balanced",
    )


def _fake_top_consumers(n: int = 5):
    from wgo.system.processes import ProcessInfo

    return [
        ProcessInfo(pid=1000, name="EpicGamesLauncher.exe", cpu_percent=23.4, rss_mb=512.0),
        ProcessInfo(pid=2000, name="Discord.exe", cpu_percent=5.1, rss_mb=320.0),
    ]


def _fake_gpu_state():
    from wgo.gpu.nvml import GpuState

    return GpuState(
        name="NVIDIA GeForce RTX 3070 Laptop GPU",
        utilization_pct=42.0,
        temperature_c=65.0,
        power_w=85.0,
        power_limit_w=125.0,
        clock_mhz=1500.0,
        memory_clock_mhz=6000.0,
        vram_used_mb=2048.0,
        vram_total_mb=8192.0,
        available=True,
    )


def _fake_sensor_snapshot():
    from wgo.sensors.hwinfo import SensorSnapshot

    return SensorSnapshot(
        available=True,
        cpu_temp_c=72.0,
        cpu_package_power_w=45.0,
        core_clocks_mhz=[4500.0],
        prochot=False,
        bdprochot=False,
        thermal_status_2=False,
        gpu_temp_c=65.0,
        gpu_power_w=85.0,
        vrm_temp_c=70.0,
        motherboard_temp_c=55.0,
    )


def test_profile_prints_battery_power_plan_and_top_processes(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """wgo profile output must include battery, power plan, and top consumers."""
    monkeypatch.setattr("wgo.profile.get_battery_state", _fake_battery)
    monkeypatch.setattr("wgo.profile.get_power_plan", _fake_power_plan)
    monkeypatch.setattr("wgo.profile.top_consumers", _fake_top_consumers)
    monkeypatch.setattr("wgo.profile.top_memory_consumers", _fake_top_consumers)
    monkeypatch.setattr("wgo.profile.get_gpu_state_or_unavailable", _fake_gpu_state)
    monkeypatch.setattr("wgo.profile.read_sensors", _fake_sensor_snapshot)

    exit_code = main(["profile"])
    assert exit_code == 0
    out = capsys.readouterr().out

    # Battery
    assert "AC power" in out
    assert "87" in out
    # Power plan
    assert "Balanced" in out
    assert "381b4222" in out
    # Top consumers
    assert "EpicGamesLauncher.exe" in out
    assert "Discord.exe" in out
    # GPU
    assert "3070" in out
    assert "42" in out
    # Thermals
    assert "PROCHOT" in out
    assert "72" in out
    # Each section has a "why this matters" hint
    assert "why" in out.lower() or "—" in out


def test_profile_handles_no_battery_gracefully(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Desktops or broken batteries must not crash — degrade to 'unavailable'."""
    monkeypatch.setattr("wgo.profile.get_battery_state", lambda: None)
    monkeypatch.setattr("wgo.profile.get_power_plan", _fake_power_plan)
    monkeypatch.setattr("wgo.profile.top_consumers", _fake_top_consumers)
    monkeypatch.setattr("wgo.profile.top_memory_consumers", _fake_top_consumers)
    monkeypatch.setattr("wgo.profile.get_gpu_state_or_unavailable", _fake_gpu_state)
    monkeypatch.setattr("wgo.profile.read_sensors", _fake_sensor_snapshot)

    exit_code = main(["profile"])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "unavailable" in out.lower() or "no battery" in out.lower()


def test_profile_degrades_when_gpu_adapter_raises(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Slice 12 red-team fix: a partial pynvml API (AttributeError) in the
    GPU adapter must NOT crash `wgo profile` — `get_gpu_state_or_unavailable()`
    catches it and degrades to 'unavailable' (INV-FAIL-NVML: never crashes).
    """
    monkeypatch.setattr("wgo.profile.get_battery_state", _fake_battery)
    monkeypatch.setattr("wgo.profile.get_power_plan", _fake_power_plan)
    monkeypatch.setattr("wgo.profile.top_consumers", _fake_top_consumers)
    monkeypatch.setattr("wgo.profile.top_memory_consumers", _fake_top_consumers)

    def _raising_get_gpu_state():
        raise AttributeError("nvmlDeviceGetMemoryInfo missing on this pynvml")

    monkeypatch.setattr("wgo.gpu.nvml.get_gpu_state", _raising_get_gpu_state)
    monkeypatch.setattr("wgo.profile.read_sensors", _fake_sensor_snapshot)

    exit_code = main(["profile"])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "unavailable" in out.lower()
