"""Slice 2 RED test: wgo profile prints battery, power plan, and top processes.

This test drives the implementation of `run_profile()`. It uses fake adapters
injected via monkeypatch so no real hardware is touched.
"""

from __future__ import annotations

import pytest

from wgo.cli import main


@pytest.mark.parametrize("command", ["profile", "diagnose"])
def test_one_shot_commands_measure_cpu_over_a_shared_interval(
    command, tmp_path, monkeypatch, capsys
):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from wgo import config, profile
    from wgo.diagnosis import reporter
    from wgo.profiles import GameProfile, save_profiles
    from wgo.system import processes

    elapsed = 0.0
    baseline = None

    def sleep(seconds):
        nonlocal elapsed
        elapsed += seconds

    def read_cpu():
        nonlocal baseline
        value = 73.0 if baseline is not None and elapsed - baseline >= 0.1 else 0.0
        baseline = elapsed
        return value

    proc = SimpleNamespace(
        pid=41,
        info={"name": "busy.exe"},
        cpu_percent=read_cpu,
        memory_info=lambda: SimpleNamespace(rss=10_000),
        oneshot=nullcontext,
    )
    monkeypatch.setattr(processes.time, "sleep", sleep)
    monkeypatch.setattr(processes.psutil, "process_iter", lambda attrs: [proc])
    handle = SimpleNamespace(Close=lambda: None)
    monkeypatch.setattr(processes.win32api, "OpenProcess", lambda *args: handle)
    for route in (profile, reporter):
        monkeypatch.setattr(route, "get_battery_state", _fake_battery)
        monkeypatch.setattr(route, "get_power_plan", _fake_power_plan)
        monkeypatch.setattr(route, "get_gpu_state_or_unavailable", _fake_gpu_state)
        monkeypatch.setattr(route, "read_sensors", _fake_sensor_snapshot)

    if command == "profile":
        assert main(["profile"]) == 0
        assert "73.0% CPU" in capsys.readouterr().out
    else:
        monkeypatch.setattr(config, "WGO_HOME", tmp_path)
        monkeypatch.setattr(config, "PROFILES_PATH", tmp_path / "profiles.json")
        monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
        save_profiles([GameProfile("Stopped", str(tmp_path / "stopped.exe"))])
        assert main(["diagnose", "Stopped", "--symptom", "stutter"]) == 0
        assert "busy.exe used 73.0% process CPU" in capsys.readouterr().out


def _fake_battery():
    from wgo.system.power import BatteryState

    return BatteryState(power_plugged=True, percent=87.0)


def _fake_power_plan():
    from wgo.system.power import PowerPlan

    return PowerPlan(
        guid="381b4222-f694-41f0-9685-ff5bb260df2e",
        name="Balanced",
    )


def _fake_top_consumers(*, measure_cpu=False):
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
    monkeypatch.setattr("wgo.profile.list_processes", _fake_top_consumers)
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
    monkeypatch.setattr("wgo.profile.list_processes", _fake_top_consumers)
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
    monkeypatch.setattr("wgo.profile.list_processes", _fake_top_consumers)

    def _raising_get_gpu_state():
        raise AttributeError("nvmlDeviceGetMemoryInfo missing on this pynvml")

    monkeypatch.setattr("wgo.gpu.nvml.get_gpu_state", _raising_get_gpu_state)
    monkeypatch.setattr("wgo.profile.read_sensors", _fake_sensor_snapshot)

    exit_code = main(["profile"])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "unavailable" in out.lower()
