from __future__ import annotations

from dataclasses import replace

import pytest

from wgo import config
from wgo.cli import main
from wgo.diagnosis import reporter, sampler
from wgo.gpu.nvml import GpuState
from wgo.optimization import apply
from wgo.profiles import GameProfile, save_profiles
from wgo.sensors.hwinfo import SensorSnapshot
from wgo.system.power import BatteryState, PowerPlan


@pytest.fixture
def running_game(tmp_path, monkeypatch):
    home = tmp_path / ".wgo"
    monkeypatch.setattr(config, "WGO_HOME", home)
    monkeypatch.setattr(config, "PROFILES_PATH", home / "profiles.json")
    monkeypatch.setattr(config, "LOG_DIR", home / "logs")
    monkeypatch.setattr(config, "SNAPSHOT_PATH", home / "last_apply_snapshot.json")
    profile = GameProfile(name="Sample Game", exe_path=str(tmp_path / "game.exe"))
    save_profiles([profile])
    monkeypatch.setattr(
        "wgo.detection.matching_executables", lambda names: [(42, profile.exe_path)]
    )
    monkeypatch.setattr(reporter, "get_process_gpu", lambda pid: "igpu")
    gpu = replace(GpuState.unavailable(), name="RTX 3070", utilization_pct=30, available=True)
    for reader in (reporter, sampler):
        monkeypatch.setattr(reader, "get_gpu_state_or_unavailable", lambda: gpu)
        monkeypatch.setattr(reader, "read_sensors", SensorSnapshot.unavailable)
        monkeypatch.setattr(reader, "top_consumers", lambda n: [])
    clock = [0.0]
    monkeypatch.setattr(sampler, "_now", lambda: clock[0])
    monkeypatch.setattr(sampler, "_sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    monkeypatch.setattr(sampler, "busiest_logical_cpu_pct", lambda: 25.0)
    monkeypatch.setattr(reporter, "get_battery_state", lambda: BatteryState(True, 100))
    monkeypatch.setattr(reporter, "get_power_plan", lambda: PowerPlan("custom", "Custom"))
    monkeypatch.setattr(apply, "get_windows_gpu_preference", lambda path: None)
    monkeypatch.setattr(apply, "RTSS_PROFILES_DIR", str(tmp_path / "RTSS"))
    return profile


def test_cli_preview_uses_running_game_findings_without_elevation_or_writes(
    running_game, monkeypatch, capsys
):
    def fail(*args):
        pytest.fail("preview attempted elevation or a system change")

    monkeypatch.setattr(apply, "ensure_elevated", fail)
    monkeypatch.setattr(apply, "is_elevated", lambda: False)
    monkeypatch.setattr(apply, "set_windows_gpu_preference", fail)
    stored = config.PROFILES_PATH.read_bytes()
    assert main(["apply", running_game.name, "--dry-run"]) == 0
    output = capsys.readouterr().out
    assert running_game.exe_path in output
    assert "high-performance" in output
    assert "dry-run" in output
    assert config.PROFILES_PATH.read_bytes() == stored
    assert not config.SNAPSHOT_PATH.exists()
    assert not list(config.LOG_DIR.iterdir())


def test_cli_preview_chooses_an_installed_performance_plan_for_balanced_ac(
    running_game, monkeypatch, capsys
):
    from subprocess import CompletedProcess

    balanced = PowerPlan("381b4222-f694-41f0-9685-ff5bb260df2e", "Balanced")
    high_guid = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"

    def powercfg(args, **kwargs):
        assert args == ["powercfg", "/list"]
        return CompletedProcess(
            args, 0, stdout=f"Power Scheme GUID: {high_guid} (High performance)"
        )

    monkeypatch.setattr("wgo.system.power.subprocess.run", powercfg)
    monkeypatch.setattr(reporter, "get_power_plan", lambda: balanced)
    monkeypatch.setattr(apply, "get_power_plan", lambda: balanced)
    monkeypatch.setattr(reporter, "get_process_gpu", lambda pid: "dgpu")
    assert main(["apply", running_game.name, "--dry-run"]) == 0
    output = capsys.readouterr().out
    assert "Power plan: Balanced -> High Performance" in output
    assert high_guid in output
    assert not config.SNAPSHOT_PATH.exists()


@pytest.mark.parametrize("target_fps", [None, 165])
def test_cli_preview_resolves_cap_from_user_or_saved_target(
    running_game, monkeypatch, capsys, target_fps
):
    save_profiles([replace(running_game, target_fps=target_fps)])
    gpu = replace(GpuState.unavailable(), utilization_pct=99, available=True)
    for reader in (reporter, sampler):
        monkeypatch.setattr(reader, "get_gpu_state_or_unavailable", lambda: gpu)
    monkeypatch.setattr(reporter, "get_process_gpu", lambda pid: "dgpu")
    prompts = []

    def answer(prompt):
        prompts.append(prompt)
        return "144"

    monkeypatch.setattr("builtins.input", answer)
    assert main(["apply", running_game.name, "--symptom", "wasted-power", "--dry-run"]) == 0
    assert f"{target_fps or 144} fps" in capsys.readouterr().out
    assert len(prompts) == (1 if target_fps is None else 0)
    assert not config.SNAPSHOT_PATH.exists()


@pytest.mark.parametrize(
    "menu_choice, expected_args",
    [
        ("3", 'apply --symptom fps-low -- "Sample Game"'),
        ("4", "revert"),
    ],
)
def test_menu_relaunches_the_selected_operation_via_the_installed_module(
    running_game, monkeypatch, menu_choice, expected_args
):
    import ctypes
    import sys

    config.SNAPSHOT_PATH.write_text('{"game":"other","changes":[]}', encoding="utf-8")
    answers = iter([menu_choice, running_game.name])
    monkeypatch.setattr("builtins.input", lambda *args: next(answers))
    commands = []
    monkeypatch.setattr(ctypes.windll.shell32, "IsUserAnAdmin", lambda: 0)

    def launch(parent, verb, executable, params, cwd, show):
        commands.append((verb, executable, params))
        return 42

    monkeypatch.setattr(ctypes.windll.shell32, "ShellExecuteW", launch)
    with pytest.raises(SystemExit) as result:
        main([])
    assert result.value.code == 0
    assert commands == [("runas", sys.executable, "-I -m wgo " + expected_args)]


def test_preview_explains_when_no_installed_performance_plan_is_available(
    running_game, monkeypatch, capsys
):
    monkeypatch.setattr(reporter, "get_power_plan", lambda: PowerPlan("balanced", "Balanced"))
    monkeypatch.setattr(apply, "list_power_plans", lambda: [PowerPlan("balanced", "Balanced")])
    monkeypatch.setattr(reporter, "get_process_gpu", lambda pid: "unknown")
    assert main(["apply", running_game.name, "--dry-run"]) == 0
    output = capsys.readouterr().out
    assert "No installed High Performance or Ultimate Performance" in output
    assert "No safe fixes" in output
    assert not config.SNAPSHOT_PATH.exists()


def test_menu_applies_only_the_confirmed_diagnosed_game_preference(
    running_game, monkeypatch, capsys
):
    import json

    written = []

    def set_preference(path, preference):
        snapshot = json.loads(config.SNAPSHOT_PATH.read_text(encoding="utf-8"))
        assert snapshot["game"] == running_game.name
        assert [change["target"] for change in snapshot["changes"]] == [path]
        written.append((path, preference))

    monkeypatch.setattr(apply, "is_elevated", lambda: True)
    monkeypatch.setattr(apply, "set_windows_gpu_preference", set_preference)
    answers = iter(["3", running_game.name, "yes", "9"])
    monkeypatch.setattr("builtins.input", lambda *args: next(answers))
    assert main([]) == 0
    assert written == [(running_game.exe_path, "high-performance")]
    assert "Undo with `wgo revert`" in capsys.readouterr().out


def test_closed_input_declines_changes_and_preserves_existing_snapshot(
    running_game, monkeypatch, capsys
):
    def eof(prompt):
        raise EOFError

    monkeypatch.setattr(apply, "is_elevated", lambda: True)
    monkeypatch.setattr("builtins.input", eof)
    monkeypatch.setattr(apply, "set_windows_gpu_preference", lambda *args: pytest.fail("write"))
    config.SNAPSHOT_PATH.write_bytes(b"earlier snapshot")
    assert main(["apply", running_game.name]) == 1
    assert "declined" in capsys.readouterr().err
    assert config.SNAPSHOT_PATH.read_bytes() == b"earlier snapshot"


def test_live_stutter_report_keeps_transient_background_work(running_game, monkeypatch):
    from wgo.system.processes import ProcessInfo

    busy = [ProcessInfo(42, "game.exe", 310, 10), ProcessInfo(900, "updater.exe", 190, 10)]
    readings = iter([[], busy, busy, []])
    monkeypatch.setattr(sampler, "top_consumers", lambda n: next(readings, []))
    monkeypatch.setattr(reporter, "get_process_gpu", lambda pid: "dgpu")
    assert main(["diagnose", running_game.name, "--symptom", "stutter"]) == 0
    report = next(config.LOG_DIR.glob("*.txt")).read_text(encoding="utf-8")
    assert report.count("[BACKGROUND_HOG]") == 1
    assert "updater.exe used 190.0% process CPU" in report
